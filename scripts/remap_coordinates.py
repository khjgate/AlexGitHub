"""
소재지(주소) 기준으로 DB 전체 골프장 좌표를 재매핑한다.

처리 순서:
    1. DB에서 모든 is_operating=1 레코드 읽기
    2. Vworld 주소 지오코딩 API로 소재지 → 좌표 변환 (도로명 → 지번 순)
    3. 실패 시 소재지 뒷부분 잘라내고 재시도 (번지 제거)
    4. 여전히 실패 시 Naver Local API로 업소명+지역 검색
    5. 모두 실패 시 기존 좌표 유지
    6. 결과 통계 출력
"""

import os
import re
import sqlite3
import sys
import time
from pathlib import Path
from typing import Dict, Optional, Tuple

import requests
import urllib3

_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(_ROOT))

from env_loader import get_env_value, load_project_env

urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)
load_project_env()

DB_PATH = str(_ROOT / "golfspot.db")
VWORLD_URL = "https://api.vworld.kr/req/address"
NAVER_LOCAL_URL = "https://openapi.naver.com/v1/search/local.json"

# 지역 약어 → 전체 행정구역명
REGION_FULL: Dict[str, str] = {
    "서울": "서울특별시",
    "경기": "경기도",
    "인천": "인천광역시",
    "강원": "강원특별자치도",
    "충북": "충청북도",
    "충남": "충청남도",
    "대전": "대전광역시",
    "세종": "세종특별자치시",
    "전북": "전북특별자치도",
    "전남": "전라남도",
    "광주": "광주광역시",
    "경북": "경상북도",
    "경남": "경상남도",
    "대구": "대구광역시",
    "부산": "부산광역시",
    "울산": "울산광역시",
    "제주": "제주특별자치도",
}

# 지역별 기본 좌표 (모두 실패할 때만 사용)
REGION_DEFAULT: Dict[str, Tuple[float, float]] = {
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

REGION_MATCH_KEYWORDS: Dict[str, list] = {
    "서울": ["서울", "서울시", "서울특별시"],
    "경기": ["경기", "경기도"],
    "인천": ["인천", "인천시", "인천광역시"],
    "강원": ["강원", "강원도", "강원특별자치도"],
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


def safe_get(url: str, params: dict, headers: dict = None, timeout: int = 12) -> Optional[requests.Response]:
    """요청을 최대 3회 재시도한다. TLS 검증은 항상 유지한다."""
    kw = dict(params=params, timeout=timeout)
    if headers:
        kw["headers"] = headers
    for _ in range(3):
        try:
            return requests.get(url, **kw)
        except requests.exceptions.SSLError as exc:
            print(f"[ERROR] SSL 검증 실패로 요청을 중단합니다: {exc}")
            return None
        except Exception:
            time.sleep(0.5)
    return None


def build_vworld_queries(region: str, address_raw: str) -> list:
    """Vworld 시도용 주소 후보 목록을 만든다."""
    region_full = REGION_FULL.get(region, region)
    addr = str(address_raw or "").strip()

    # DB address 컬럼에는 '경기 고양시...' 또는 '경기도 고양시...' 형태가 있을 수 있음
    # 지역 약어/전체명 prefix 제거 후 소재지만 추출
    for prefix in [region_full + " ", region + " "]:
        if addr.startswith(prefix):
            addr = addr[len(prefix):]
            break

    full = f"{region_full} {addr}".strip()
    queries = [full]

    # 번지 마지막 부분 제거 버전
    parts = full.split()
    if len(parts) >= 4:
        queries.append(" ".join(parts[:-1]))  # 마지막 번지 제거
    if len(parts) >= 5:
        queries.append(" ".join(parts[:-2]))  # 번지 2개 제거

    return [q for q in queries if q]


def geocode_by_address(region: str, address_raw: str, vworld_key: str, cache: dict) -> Tuple[float, float, str]:
    """
    Vworld API로 소재지 주소 지오코딩.
    반환: (lat, lng, 사용된_주소)
    """
    for query_addr in build_vworld_queries(region, address_raw):
        cache_key = f"vworld:{query_addr}"
        if cache_key in cache:
            lat, lng = cache[cache_key]
            return lat, lng, query_addr

        for addr_type in ["ROAD", "PARCEL"]:
            resp = safe_get(VWORLD_URL, params={
                "service": "address",
                "request": "getCoord",
                "key": vworld_key,
                "address": query_addr,
                "type": addr_type,
                "format": "json",
            })
            if resp is None:
                continue
            try:
                data = resp.json()
                if data.get("response", {}).get("status") == "OK":
                    pt = data["response"]["result"]["point"]
                    lat, lng = float(pt["y"]), float(pt["x"])
                    if lat != 0.0 and lng != 0.0:
                        cache[cache_key] = (lat, lng)
                        return lat, lng, query_addr
            except Exception:
                continue

    return 0.0, 0.0, ""


def normalize_key(name: str) -> str:
    """이름 비교용 정규화 키."""
    value = str(name or "").casefold().strip()
    value = re.sub(r"<[^>]+>", "", value)
    value = re.sub(r"\([^)]*\)", "", value)
    value = value.replace("컨트리클럽", "cc").replace("country club", "cc").replace("countryclub", "cc")
    value = value.replace("골프클럽", "gc").replace("golf club", "gc").replace("golfclub", "gc")
    value = re.sub(r"[^0-9a-z가-힣]", "", value)
    return value


def has_region_keyword(text: str, region: str) -> bool:
    """텍스트에 지역 키워드가 포함되는지 확인."""
    hay = str(text or "")
    for kw in REGION_MATCH_KEYWORDS.get(str(region or "").strip(), []):
        if kw and kw in hay:
            return True
    return False


def geocode_by_name(name: str, region: str, address: str, headers: dict, cache: dict) -> Tuple[float, float]:
    """
    Naver Local API로 업소명 기반 지오코딩 (Vworld 보조용).
    """
    name_raw = str(name or "").strip()
    region_raw = str(region or "").strip()
    if not name_raw or name_raw == "?":
        return 0.0, 0.0

    name_key = normalize_key(name_raw)
    queries = [
        f"{name_raw} 골프장",
        f"{region_raw} {name_raw}",
        name_raw,
        str(address or "").strip(),
    ]

    for query in queries:
        if not query:
            continue
        cache_key = f"naver:{query}"
        if cache_key in cache:
            return cache[cache_key]

        resp = safe_get(NAVER_LOCAL_URL, params={
            "query": query, "display": 5, "start": 1, "sort": "random"
        }, headers=headers)
        if resp is None or resp.status_code != 200:
            continue

        try:
            items = resp.json().get("items", [])
        except Exception:
            continue

        if not items:
            continue

        best, best_score = None, -1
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

        cache[cache_key] = (lat, lng)
        return lat, lng

    return 0.0, 0.0


def main():
    """DB 전체 골프장의 좌표를 소재지 기준으로 재매핑한다."""
    print("=" * 60)
    print("[INFO] 소재지 기준 전국 좌표 재매핑 시작")
    print("=" * 60)

    vworld_key = str(get_env_value("VWORLD_API_KEY") or "").strip()
    naver_id = str(get_env_value("NAVER_SEARCH_CLIENT_ID") or "").strip()
    naver_secret = str(get_env_value("NAVER_SEARCH_CLIENT_SECRET") or "").strip()

    can_vworld = bool(vworld_key)
    can_naver = bool(naver_id and naver_secret)

    print(f"[INFO] Vworld API: {'✅ 활성화' if can_vworld else '❌ 비활성화'}")
    print(f"[INFO] Naver Local API: {'✅ 활성화' if can_naver else '❌ 비활성화'}")

    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row

    # 전체 운영 중인 골프장 조회
    rows = conn.execute(
        "SELECT id, name, region, address, lat, lng, data_source FROM golf_course WHERE is_operating=1"
    ).fetchall()
    total = len(rows)
    print(f"[INFO] 재매핑 대상: {total}건\n")

    headers = {"X-Naver-Client-Id": naver_id, "X-Naver-Client-Secret": naver_secret} if can_naver else {}
    geocode_cache: Dict[str, Tuple[float, float]] = {}

    cnt_vworld = 0
    cnt_naver = 0
    cnt_kept = 0
    cnt_fallback = 0
    cnt_skipped_q = 0  # ? 업소명

    for i, row in enumerate(rows):
        course_id = row["id"]
        name = str(row["name"] or "").strip()
        region = str(row["region"] or "").strip()
        address = str(row["address"] or "").strip()
        old_lat = float(row["lat"] or 0.0)
        old_lng = float(row["lng"] or 0.0)

        lat, lng = 0.0, 0.0
        method = ""

        # 1순위: Vworld 소재지 지오코딩
        if can_vworld and address:
            lat, lng, used_addr = geocode_by_address(region, address, vworld_key, geocode_cache)
            if lat != 0.0:
                method = "vworld"
                cnt_vworld += 1

        # 2순위: Naver Local 업소명 검색 (? 업소명은 건너뜀)
        if lat == 0.0 and can_naver and name and name not in ("?", ""):
            lat, lng = geocode_by_name(name, region, address, headers, geocode_cache)
            if lat != 0.0:
                method = "naver"
                cnt_naver += 1

        # ? 업소명 → 소재지 실패 시 카운트
        if name == "?" and lat == 0.0:
            cnt_skipped_q += 1

        # 모두 실패 → 기존 좌표 유지
        if lat == 0.0:
            if old_lat != 0.0:
                lat, lng = old_lat, old_lng
                method = "kept"
                cnt_kept += 1
            else:
                lat, lng = REGION_DEFAULT.get(region, (36.5, 127.5))
                method = "fallback"
                cnt_fallback += 1

        # DB 업데이트
        source_label = {
            "vworld": "vworld_geocode",
            "naver": "naver_local_api",
            "kept": row["data_source"],
            "fallback": "region_default",
        }.get(method, "unknown")

        conn.execute(
            "UPDATE golf_course SET lat=?, lng=?, data_source=? WHERE id=?",
            (lat, lng, source_label, course_id)
        )

        # 진행 상황 출력 (50건마다)
        if (i + 1) % 50 == 0:
            conn.commit()
            print(
                f"  진행: {i + 1:3d}/{total} | "
                f"Vworld={cnt_vworld}, Naver={cnt_naver}, 기존유지={cnt_kept}, 폴백={cnt_fallback}"
            )

    conn.commit()
    conn.close()

    print()
    print("=" * 60)
    print(f"[DONE] 재매핑 완료")
    print(f"  ✅ Vworld 주소 지오코딩: {cnt_vworld}건")
    print(f"  ✅ Naver Local 업소명:   {cnt_naver}건")
    print(f"  ⚠️  기존 좌표 유지:      {cnt_kept}건")
    print(f"  ❌ 지역 기본값 폴백:     {cnt_fallback}건")
    if cnt_skipped_q:
        print(f"  ⚠️  '?' 업소명 (소재지만 시도): {cnt_skipped_q}건")
    print(f"  합계: {cnt_vworld + cnt_naver + cnt_kept + cnt_fallback}건 / {total}건")
    print("=" * 60)


if __name__ == "__main__":
    main()
