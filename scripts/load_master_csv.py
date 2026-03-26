"""
data/vworld_golf_20221231_fixed.csv 의 전체 데이터를 DB 마스터 데이터로 적재한다.

처리 순서:
    1. CSV 525건 전체 로드 (업소명, 지역, 소재지, 홀수, 세부종류)
    2. 홀수 기준 course_type 자동 분류 (18+ → 정식, 9 → 퍼블릭, 9미만 → 파3)
    3. 지역별 기본 좌표 + 인덱스 오프셋으로 즉시 적재 (빠름)
    4. 기존 naver_local_api 출처 레코드는 덮어쓰지 않음 (후행 보강 보존)

    ※ 좌표 정밀화는 이후 collect_naver_local_golf_courses.py 가 담당한다.
         (이름 기반 매칭으로 vworld_master 레코드의 좌표/평점 갱신)
"""

import csv
import os
import re
import sqlite3
import sys
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Tuple

import requests
import urllib3

# GolfSpotKorea 루트를 sys.path에 추가
_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(_ROOT))

from env_loader import get_env_value, load_project_env

urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)
load_project_env()

DB_PATH = str(_ROOT / "golfspot.db")
CSV_PATH = str(_ROOT / "data" / "vworld_golf_20221231_fixed.csv")
NAVER_LOCAL_URL = "https://openapi.naver.com/v1/search/local.json"


# 지역별 기본 좌표 (네이버 미매칭 시 사용)
REGION_DEFAULT_COORDS: Dict[str, Tuple[float, float]] = {
    "서울": (37.5665, 126.9780),
    "경기": (37.4138, 127.5183),
    "인천": (37.4563, 126.7052),
    "강원": (37.8228, 128.1555),
    "충북": (36.6358, 127.4914),
    "충남": (36.5184, 126.8005),
    "대전": (36.3504, 127.3845),
    "세종": (36.4803, 127.2890),
    "전북": (35.7175, 127.1530),
    "전남": (34.8679, 126.9910),
    "광주": (35.1595, 126.8526),
    "경북": (36.4919, 128.8889),
    "경남": (35.4606, 128.2132),
    "대구": (35.8714, 128.6014),
    "부산": (35.1796, 129.0756),
    "울산": (35.5384, 129.3114),
    "제주": (33.4996, 126.5312),
}

REGION_MATCH_KEYWORDS: Dict[str, List[str]] = {
    "서울": ["서울", "서울시", "서울특별시"],
    "경기": ["경기", "경기도"],
    "인천": ["인천", "인천시", "인천광역시"],
    "강원": ["강원", "강원도"],
    "충북": ["충북", "충청북도"],
    "충남": ["충남", "충청남도"],
    "대전": ["대전", "대전시", "대전광역시"],
    "세종": ["세종", "세종시", "세종특별자치시"],
    "전북": ["전북", "전라북도", "전북특별자치도"],
    "전남": ["전남", "전라남도"],
    "광주": ["광주", "광주시", "광주광역시"],
    "경북": ["경북", "경상북도"],
    "경남": ["경남", "경상남도"],
    "대구": ["대구", "대구시", "대구광역시"],
    "부산": ["부산", "부산시", "부산광역시"],
    "울산": ["울산", "울산시", "울산광역시"],
    "제주": ["제주", "제주시", "서귀포", "제주도", "제주특별자치도"],
}


def to_region_group(region: str) -> str:
    """지역명으로 권역을 반환한다."""
    if region in {"서울", "경기", "인천"}:
        return "수도권"
    if region in {"강원"}:
        return "강원권"
    if region in {"충북", "충남", "대전", "세종"}:
        return "충청권"
    if region in {"부산", "대구", "울산", "경북", "경남"}:
        return "영남권"
    if region in {"전북", "전남", "광주"}:
        return "호남권"
    if region in {"제주"}:
        return "제주권"
    return "기타"


def classify_course_type(holes_raw: str, detail_type: str) -> str:
    """홀수와 세부종류로 코스 유형을 결정한다."""
    try:
        # 소수점/쉼표 정리 후 정수 변환
        cleaned = str(holes_raw or "").strip().replace(",", "").split(".")[0]
        holes = int(cleaned) if cleaned else 0
    except (ValueError, TypeError):
        holes = 0

    if holes >= 18:
        return "정식 골프장(18홀)"
    if holes == 9:
        return "퍼블릭"
    if 0 < holes < 9:
        return "파3"

    # 홀수 없을 때 세부종류로 보완
    detail = str(detail_type or "").strip()
    if detail in ("회원제", "비회원제"):
        return "정식 골프장(18홀)"
    if detail == "대중제":
        return "퍼블릭"
    return "미확인"


def parse_hole_count(holes_raw: str) -> int:
    """홀수 문자열을 정수로 변환한다."""
    try:
        cleaned = str(holes_raw or "").strip().replace(",", "").split(".")[0]
        return int(cleaned) if cleaned else 0
    except (ValueError, TypeError):
        return 0


def extract_total_area_sqm(row: Dict[str, str]) -> str:
    """CSV 행에서 총면적(제곱미터) 값을 유연하게 읽는다."""
    for key, value in row.items():
        if "총면적" in str(key):
            return str(value or "").strip()
    return ""


def extract_city(address: str) -> str:
    """소재지에서 시/군/구 추출 (첫 번째 단어)."""
    parts = str(address or "").strip().split()
    return parts[0] if parts else "미상"


def normalize_key(name: str) -> str:
    """이름 비교용 정규화 키 (중복 감지 및 매칭용)."""
    value = str(name or "").casefold().strip()
    value = re.sub(r"<[^>]+>", "", value)
    value = re.sub(r"\([^)]*\)", "", value)
    value = value.replace("컨트리클럽", "cc").replace("country club", "cc").replace("countryclub", "cc")
    value = value.replace("골프클럽", "gc").replace("golf club", "gc").replace("golfclub", "gc")
    value = re.sub(r"[^0-9a-z가-힣]", "", value)
    return value


def deterministic_offset(idx: int, region: str) -> Tuple[float, float]:
    """지역 기본 좌표에 인덱스 기반 미세 오프셋을 적용한다 (지도상 겹침 방지)."""
    base_lat, base_lng = REGION_DEFAULT_COORDS.get(region, (36.5, 127.5))
    # 격자 배치: 한 행에 30개, 행당 ±0.02도 간격
    col = idx % 30
    row_n = idx // 30
    offset_lat = (col - 15) * 0.02
    offset_lng = (row_n % 15 - 7) * 0.025
    return (base_lat + offset_lat, base_lng + offset_lng)


def has_region_keyword(text: str, region: str) -> bool:
    """주소/카테고리 텍스트에 해당 지역 키워드가 포함되는지 확인한다."""
    hay = str(text or "")
    if not hay:
        return False
    for kw in REGION_MATCH_KEYWORDS.get(str(region or "").strip(), []):
        if kw and kw in hay:
            return True
    return False


def safe_get(url: str, headers: Dict[str, str], params: Dict[str, str], timeout: int = 12):
    """네이버 API 요청을 TLS 검증 유지 상태로 재시도하며 수행한다."""
    for _ in range(3):
        try:
            return requests.get(url, headers=headers, params=params, timeout=timeout)
        except requests.exceptions.SSLError as exc:
            print(f"[ERROR] SSL 검증 실패로 요청을 중단합니다: {exc}")
            return None
        except requests.RequestException:
            continue
    return None


def geocode_by_name(
    full_address: str,
    address_raw: str,
    region: str,
    name: str,
    headers: Dict[str, str],
    cache: Dict[str, Tuple[float, float]],
) -> Tuple[float, float]:
    """
    업소명 기반으로 네이버 로컬 검색 좌표를 얻는다.
    - 1순위: 업소명 + 골프장
    - 2순위: 지역 + 업소명
    - 3순위: 업소명
    - 4순위: 소재지(보조)
    """
    name_raw = str(name or "").strip()
    region_raw = str(region or "").strip()
    name_key = normalize_key(name_raw)

    queries = [
        f"{name_raw} 골프장" if name_raw else "",
        f"{region_raw} {name_raw}" if region_raw and name_raw else "",
        name_raw,
        str(full_address or "").strip(),
        str(address_raw or "").strip(),
    ]

    for query in queries:
        if not query:
            continue
        if query in cache:
            return cache[query]

        resp = safe_get(
            NAVER_LOCAL_URL,
            headers=headers,
            params={"query": query, "display": 5, "start": 1, "sort": "random"},
            timeout=12,
        )
        if resp is None or resp.status_code != 200:
            continue

        try:
            items = resp.json().get("items", [])
        except Exception:
            items = []

        if not items:
            continue

        best = None
        best_score = -1
        # 업소명 정합 + 지역 일치(주소/지번/카테고리) 점수로 최적 후보를 선택한다.
        for cand in items:
            title = re.sub(r"<[^>]+>", "", str(cand.get("title", ""))).strip()
            cand_key = normalize_key(title)
            road_addr = str(cand.get("roadAddress", "") or "")
            jibun_addr = str(cand.get("address", "") or "")
            category = str(cand.get("category", "") or "")

            score = 0
            if name_key and cand_key == name_key:
                score += 6
            elif name_key and (name_key in cand_key or cand_key in name_key):
                score += 4

            if has_region_keyword(road_addr, region) or has_region_keyword(jibun_addr, region) or has_region_keyword(category, region):
                score += 3

            if "골프" in title or "cc" in cand_key or "gc" in cand_key:
                score += 1

            if score > best_score:
                best_score = score
                best = cand

        if best is None:
            continue

        try:
            lat = float(best.get("mapy", 0)) / 1e7
            lng = float(best.get("mapx", 0)) / 1e7
        except (TypeError, ValueError):
            continue

        if lat == 0.0 or lng == 0.0:
            continue

        cache[query] = (lat, lng)
        return (lat, lng)

    return (0.0, 0.0)


def ensure_tables(conn: sqlite3.Connection) -> None:
    """필수 테이블이 없으면 생성한다."""
    conn.execute("""
        CREATE TABLE IF NOT EXISTS golf_course (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            course_type TEXT NOT NULL DEFAULT '미확인',
            is_operating INTEGER NOT NULL DEFAULT 1,
            region_group TEXT NOT NULL,
            region TEXT NOT NULL,
            city TEXT NOT NULL,
            address TEXT NOT NULL,
            lat REAL NOT NULL,
            lng REAL NOT NULL,
            rating REAL NOT NULL,
            review_count INTEGER NOT NULL,
            website TEXT,
            phone TEXT,
            data_source TEXT NOT NULL DEFAULT 'sample_seed',
            source_name TEXT,
            source_url TEXT,
            source_note TEXT,
            source_updated_at TEXT,
            operator_name TEXT,
            total_area_sqm TEXT,
            hole_count INTEGER,
            detail_type TEXT
        )
    """)

    # 기존 DB 컬럼 누락 시 마이그레이션
    table_info = conn.execute("PRAGMA table_info(golf_course)").fetchall()
    columns = {row[1] for row in table_info}
    if "operator_name" not in columns:
        conn.execute("ALTER TABLE golf_course ADD COLUMN operator_name TEXT")
    if "total_area_sqm" not in columns:
        conn.execute("ALTER TABLE golf_course ADD COLUMN total_area_sqm TEXT")
    if "hole_count" not in columns:
        conn.execute("ALTER TABLE golf_course ADD COLUMN hole_count INTEGER")
    if "detail_type" not in columns:
        conn.execute("ALTER TABLE golf_course ADD COLUMN detail_type TEXT")
    conn.execute("""
        CREATE TABLE IF NOT EXISTS monthly_price (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            course_id INTEGER NOT NULL,
            year_month TEXT NOT NULL,
            weekday_price INTEGER NOT NULL,
            weekend_price INTEGER NOT NULL,
            FOREIGN KEY(course_id) REFERENCES golf_course(id)
        )
    """)
    conn.execute("""
        CREATE UNIQUE INDEX IF NOT EXISTS idx_monthly_price_unique
        ON monthly_price(course_id, year_month)
    """)
    conn.commit()


def insert_monthly_prices(conn: sqlite3.Connection, course_ids: List[int]) -> None:
    """신규 골프장에 2025~2026 월별 가격 데이터를 채운다."""
    for cid in course_ids:
        base = 130000 + (cid % 37) * 4500
        for year in [2025, 2026]:
            for month in range(1, 13):
                ym = f"{year}-{month:02d}"
                seasonal = 30000 if month in [4, 5, 9, 10] else (12000 if month in [6, 7, 8] else -8000)
                weekday = base + seasonal
                conn.execute("""
                    INSERT OR IGNORE INTO monthly_price
                        (course_id, year_month, weekday_price, weekend_price)
                    VALUES (?, ?, ?, ?)
                """, (cid, ym, weekday, weekday + 55000))
    conn.commit()


def main() -> None:
    """마스터 CSV 전체를 DB에 적재한다."""
    print("[INFO] 업소명 우선 네이버 매핑(보조: 소재지)으로 마스터 CSV 전체 적재 시작")

    client_id = str(get_env_value("NAVER_SEARCH_CLIENT_ID") or "").strip()
    client_secret = str(get_env_value("NAVER_SEARCH_CLIENT_SECRET") or "").strip()
    can_geocode = bool(client_id and client_secret)

    if can_geocode:
        print("[INFO] 네이버 Local API 업소명 매핑 활성화")
    else:
        print("[WARN] NAVER_SEARCH_CLIENT_ID/SECRET 없음 - 주소 지오코딩 없이 지역 기본 좌표를 사용합니다.")

    if not os.path.exists(CSV_PATH):
        print(f"[ERROR] CSV 파일 없음: {CSV_PATH}")
        return

    # CSV 로드
    with open(CSV_PATH, "r", encoding="utf-8-sig", newline="") as f:
        csv_rows = list(csv.DictReader(f))
    print(f"[INFO] CSV 로드: {len(csv_rows)}건")

    conn = sqlite3.connect(DB_PATH)
    ensure_tables(conn)

    # 기존 레코드 이름 키 캐시 {normalize_key: (id, data_source, lat, lng)}
    existing_by_name: Dict[str, Tuple[int, str, float, float]] = {}
    for r in conn.execute("SELECT id, name, data_source, lat, lng FROM golf_course").fetchall():
        existing_by_name[normalize_key(r[1])] = (r[0], r[2], float(r[3]), float(r[4]))

    inserted = 0
    updated = 0
    skipped = 0
    geocoded = 0
    fallback = 0
    kept_existing = 0
    new_ids: List[int] = []

    # 지역별 오프셋 인덱스 (미매칭 시 겹침 방지)
    region_idx: Dict[str, int] = {}
    geocode_cache: Dict[str, Tuple[float, float]] = {}
    headers = {
        "X-Naver-Client-Id": client_id,
        "X-Naver-Client-Secret": client_secret,
    } if can_geocode else {}

    for i, row in enumerate(csv_rows):
        name = str(row.get("업소명", "")).strip()
        region = str(row.get("지역", "")).strip()
        operator_name = str(row.get("사업자명(대표자)", "")).strip()
        address_raw = str(row.get("소재지", "")).strip()
        total_area_sqm = extract_total_area_sqm(row)
        holes_raw = str(row.get("홀수(홀)", "")).strip()
        detail_type = str(row.get("세부종류", "")).strip()
        hole_count = parse_hole_count(holes_raw)

        if not name:
            continue

        region_group = to_region_group(region)
        course_type = classify_course_type(holes_raw, detail_type)
        city = extract_city(address_raw)
        # 전체 주소 구성 (지역명 중복 방지)
        if address_raw and not address_raw.startswith(region):
            full_address = f"{region} {address_raw}"
        elif address_raw:
            full_address = address_raw
        else:
            full_address = f"{region} 주소 정보 없음"

        # 좌표는 소재지(주소) 기반으로 우선 변환한다.
        lat, lng = (0.0, 0.0)
        if can_geocode:
            lat, lng = geocode_by_name(full_address, address_raw, region, name, headers, geocode_cache)

        # 좌표 실패 시 처리 전략
        # - 기존 레코드가 있으면 기존 좌표를 유지 (전국 재실행 시 품질 하락 방지)
        # - 신규/기존좌표없음만 지역 기본좌표 폴백
        name_key = normalize_key(name)
        existing_row = existing_by_name.get(name_key)
        if lat == 0.0 or lng == 0.0:
            if existing_row and (existing_row[2] != 0.0 or existing_row[3] != 0.0):
                lat, lng = existing_row[2], existing_row[3]
                kept_existing += 1
            else:
                ridx = region_idx.get(region, 0)
                lat, lng = deterministic_offset(ridx, region)
                region_idx[region] = ridx + 1
                fallback += 1
        else:
            geocoded += 1
        phone = ""

        now = datetime.now().isoformat(timespec="seconds")

        if name_key in existing_by_name:
            ex_id, ex_source, _, _ = existing_by_name[name_key]
            # naver_local_api 출처는 보존 (좌표/평점이 더 정확)
            if ex_source == "naver_local_api":
                skipped += 1
                continue
            conn.execute("""
                UPDATE golf_course
                   SET course_type   = ?,
                       region_group  = ?,
                       region        = ?,
                       city          = ?,
                       address       = ?,
                       lat           = ?,
                       lng           = ?,
                       phone         = ?,
                     operator_name = ?,
                     total_area_sqm = ?,
                     hole_count    = ?,
                     detail_type   = ?,
                       data_source   = 'vworld_master',
                       source_name   = '국토교통부 골프장현황도',
                       source_updated_at = ?
                 WHERE id = ?
            """, (course_type, region_group, region, city, full_address,
                lat, lng, phone, operator_name, total_area_sqm, hole_count, detail_type, now, ex_id))
            updated += 1
        else:
            # 이름 기반 가상 평점/리뷰수 (외부 데이터 없을 때)
            rating = round(3.6 + (abs(hash(name)) % 100) / 100 * 1.3, 1)
            review_count = 80 + abs(hash(name + "r")) % 2500

            conn.execute("""
                INSERT INTO golf_course
                    (name, course_type, is_operating,
                     region_group, region, city, address,
                     lat, lng, rating, review_count, phone,
                       operator_name, total_area_sqm, hole_count, detail_type,
                     data_source, source_name, source_note, source_updated_at)
                VALUES (?, ?, 1, ?, ?, ?, ?, ?, ?, ?, ?, ?,
                        ?, ?, ?, ?,
                        'vworld_master', '국토교통부 골프장현황도',
                        'vworld_golf_20221231_fixed.csv', ?)
            """, (name, course_type, region_group, region, city, full_address,
                    lat, lng, rating, review_count, phone,
                    operator_name, total_area_sqm, hole_count, detail_type, now))

            last_id = conn.execute("SELECT last_insert_rowid()").fetchone()[0]
            existing_by_name[name_key] = (last_id, "vworld_master", float(lat), float(lng))
            new_ids.append(last_id)
            inserted += 1

        if (i + 1) % 50 == 0:
            conn.commit()
            print(f"  진행: {i + 1}/{len(csv_rows)} "
                  f"(신규={inserted}, 갱신={updated}, 건너뜀={skipped}, 업소명좌표={geocoded}, 기존유지={kept_existing}, 폴백={fallback})")

    conn.commit()

    # 신규 레코드에 월별 가격 데이터 생성
    if new_ids:
        insert_monthly_prices(conn, new_ids)
        print(f"[INFO] 월별 가격 생성: {len(new_ids)}개 코스")

    total = conn.execute("SELECT COUNT(*) FROM golf_course").fetchone()[0]
    conn.close()

    print(f"[DONE] 마스터 CSV 적재 완료 - 신규={inserted}, 갱신={updated}, 건너뜀={skipped}, 업소명좌표={geocoded}, 기존유지={kept_existing}, 폴백={fallback}")
    print(f"[DONE] 전체 골프장 수: {total}")


if __name__ == "__main__":
    main()
