import csv
import os
import re
import sqlite3
import time
from datetime import datetime
from typing import Dict, List, Tuple

import requests

from env_loader import get_env_value, load_project_env, warn_placeholder_env
from operating_filter import is_actually_operating

load_project_env()
warn_placeholder_env(["VWORLD_API_KEY", "DATA_GO_KR_SERVICE_KEY", "NAVER_SEARCH_CLIENT_ID", "NAVER_SEARCH_CLIENT_SECRET"])

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.path.join(BASE_DIR, "golfspot.db")
OFFICIAL_REGISTRY_PATH = os.path.join(BASE_DIR, "data", "official_course_registry.csv")
SECONDARY_REGISTRY_PATH = os.path.join(BASE_DIR, "data", "vworld_golf_20221231.csv")
SECONDARY_REGISTRY_XLSX_PATH = os.path.join(BASE_DIR, "data", "vworld_golf_20221231.xlsx")
DATA_DIR = os.path.join(BASE_DIR, "data")

OVERPASS_ENDPOINTS = [
    "https://overpass-api.de/api/interpreter",
    "https://overpass.kumi.systems/api/interpreter",
]

OVERPASS_QUERY = """
[out:json][timeout:180];
area["ISO3166-1"="KR"][admin_level=2]->.kr;
(
  node["leisure"="golf_course"](area.kr);
  way["leisure"="golf_course"](area.kr);
  relation["leisure"="golf_course"](area.kr);
);
out center tags;
""".strip()

# 시/도 명칭을 표준화한다
PROVINCE_ALIASES = {
    "서울특별시": "서울",
    "서울": "서울",
    "경기도": "경기",
    "경기": "경기",
    "인천광역시": "인천",
    "인천": "인천",
    "강원특별자치도": "강원",
    "강원도": "강원",
    "강원": "강원",
    "충청북도": "충북",
    "충북": "충북",
    "충청남도": "충남",
    "충남": "충남",
    "대전광역시": "대전",
    "대전": "대전",
    "세종특별자치시": "세종",
    "세종": "세종",
    "부산광역시": "부산",
    "부산": "부산",
    "대구광역시": "대구",
    "대구": "대구",
    "울산광역시": "울산",
    "울산": "울산",
    "경상북도": "경북",
    "경북": "경북",
    "경상남도": "경남",
    "경남": "경남",
    "전라북도": "전북",
    "전북": "전북",
    "전라남도": "전남",
    "전남": "전남",
    "광주광역시": "광주",
    "광주": "광주",
    "제주특별자치도": "제주",
    "제주": "제주",
}

OSM_SOURCE = {
    "data_source": "osm_overpass",
    "source_name": "OpenStreetMap Overpass",
    "source_url": "https://overpass-api.de/api/interpreter",
    "source_note": "OpenStreetMap leisure=golf_course 전국 수집",
}

UNKNOWN_TYPE = "미확인"

SCREEN_KEYWORDS = [
    "스크린",          # 스크린골프, 스크린 연습장 등 통합 포괄
    "골프존",          # 골프존, 골프존파크 등 스크린골프 브랜드
    "golfzon",
    "gdr",             # GDR 아카데미 (스크린 시뮬레이터 브랜드)
    "qed",             # QED 골프 (스크린 기반)
    "sg골프",
    "sg ",
    "프렌즈",          # 프렌즈스크린 브랜드
    "friends screen",
    "카카오vx",
    "kakao vx",
]

INDOOR_KEYWORDS = [
    "연습장",
    "driving range",
    "golf range",
    "골프아카데미",
    "아카데미",
    "골프랜드",
    "골프스쿨",
    "스쿨",            # 세리골프스쿨 등
    "크리닉",          # 에이스골프크리닉 등
    "클리닉",
    "clinic",
    "레슨",
    "퍼팅",            # 퍼팅 연습장
    "putting",
]

PAR3_KEYWORDS = [
    "파3",
    "par3",
    "par 3",
    "숏코스",
    "short course",
]

PUBLIC_KEYWORDS = [
    "퍼블릭",
    "public",
]

PARK_GOLF_KEYWORDS = [
    "파크골프",
    "파크 골프",
    "park golf",
    "parkgolf",
    "park-golf",
]

GOLF_IDENTITY_KEYWORDS = [
    "golf",
    "골프",
    "cc",
    "gc",
    "컨트리클럽",
    "country club",
    "클럽",
    "club",
    "리조트",
    "resort",
]

OFFICIAL_STRONG_KEYWORDS = [
    "cc",
    "gc",
    "컨트리클럽",
    "country club",
    "countryclub",
    "회원제",
    "18홀",
    "27홀",
    "36홀",
]


def normalize_name_for_match(name: str) -> str:
    """공공/협회 명부와 비교하기 위한 이름 정규화 키를 만든다."""
    value = str(name or "").casefold().strip()
    value = re.sub(r"\([^)]*\)", "", value)
    value = re.sub(r"\[[^\]]*\]", "", value)
    value = value.replace("컨트리클럽", "cc")
    value = value.replace("country club", "cc")
    value = value.replace("countryclub", "cc")
    value = value.replace("골프클럽", "gc")
    value = value.replace("golf club", "gc")
    value = re.sub(r"[^0-9a-z가-힣]", "", value)
    return value


def load_official_registry_names() -> set:
    """공공/협회 정식 골프장 명부 + 추가 레퍼런스 파일을 합쳐 매칭 키 집합을 반환한다."""

    def find_secondary_registry_files() -> Tuple[List[str], List[str]]:
        """data 폴더의 vworld_golf_* 파일들을 2차 명부 대상으로 찾는다."""
        csv_files = []
        xlsx_files = []

        if not os.path.isdir(DATA_DIR):
            return csv_files, xlsx_files

        for name in os.listdir(DATA_DIR):
            lower = name.lower()
            if not lower.startswith("vworld_golf_"):
                continue

            full_path = os.path.join(DATA_DIR, name)
            if lower.endswith(".csv"):
                csv_files.append(full_path)
            elif lower.endswith(".xlsx"):
                xlsx_files.append(full_path)

        csv_files.sort()
        xlsx_files.sort()
        return csv_files, xlsx_files

    def pick_name_columns(headers: List[str]) -> List[str]:
        """헤더에서 골프장명 후보 컬럼을 선택한다."""
        if not headers:
            return []

        preferred_cols = [
            "name",
            "golf_name",
            "golfname",
            "골프장명",
            "업소명",
            "시설명",
            "명칭",
            "코스명",
        ]
        lowered_preferred = {c.lower() for c in preferred_cols}
        target_cols = [h for h in headers if h.lower() in lowered_preferred]

        # 완전 일치가 없으면 부분 일치로 한 번 더 시도한다.
        if not target_cols:
            fuzzy_keywords = ["골프", "코스", "시설", "업소", "name", "course"]
            target_cols = [
                h
                for h in headers
                if any(keyword in h.lower() for keyword in fuzzy_keywords)
            ]
        return target_cols if target_cols else [headers[0]]

    def extract_names_from_csv(file_path: str) -> set:
        """CSV 텍스트 파일에서 골프장명 후보를 추출한다."""
        names = set()
        if not os.path.exists(file_path):
            return names

        with open(file_path, "rb") as fp:
            raw = fp.read()
        # 바이너리 파일(널 바이트 다수)은 CSV로 처리하지 않는다.
        if raw.count(b"\x00") > 8:
            print(f"[WARN] CSV로 읽기 어려운 바이너리 형식 파일입니다(건너뜀): {file_path}")
            return names

        text = ""
        for enc in ["utf-8-sig", "utf-8", "cp949", "euc-kr", "latin1"]:
            try:
                text = raw.decode(enc)
                break
            except Exception:
                continue

        if not text.strip():
            return names

        sample = text[:2048]
        delimiter = ","
        for sep in [",", "\t", ";", "|"]:
            if sample.count(sep) >= 1:
                delimiter = sep
                break

        reader = csv.DictReader(text.splitlines(), delimiter=delimiter)
        headers = [h.strip() for h in (reader.fieldnames or []) if h]
        if not headers:
            return names

        target_cols = pick_name_columns(headers)

        for row in reader:
            for col in target_cols:
                value = str(row.get(col, "") or "").strip()
                if not value:
                    continue
                key = normalize_name_for_match(value)
                if key:
                    names.add(key)

        return names

    def extract_names_from_xlsx(file_path: str) -> set:
        """XLSX 파일에서 골프장명 후보를 추출한다."""
        names = set()
        if not os.path.exists(file_path):
            return names

        try:
            from openpyxl import load_workbook
        except Exception:
            print("[WARN] XLSX 로드를 위해 openpyxl이 필요합니다. `pip install openpyxl` 후 재시도하세요.")
            return names

        try:
            wb = load_workbook(file_path, data_only=True, read_only=True)
        except Exception as exc:
            print(f"[WARN] XLSX 파일 로드 실패(건너뜀): {file_path} / {exc}")
            return names

        try:
            for ws in wb.worksheets:
                rows_iter = ws.iter_rows(values_only=True)
                try:
                    header_row = next(rows_iter)
                except StopIteration:
                    continue

                headers = [str(cell).strip() if cell is not None else "" for cell in header_row]
                target_cols = pick_name_columns(headers)
                target_indexes = [headers.index(col) for col in target_cols if col in headers]
                if not target_indexes:
                    continue

                for row in rows_iter:
                    for idx in target_indexes:
                        if idx >= len(row):
                            continue
                        value = str(row[idx] or "").strip()
                        if not value:
                            continue
                        key = normalize_name_for_match(value)
                        if key:
                            names.add(key)
        finally:
            wb.close()

        return names

    keys = set()
    primary = extract_names_from_csv(OFFICIAL_REGISTRY_PATH)
    csv_files, xlsx_files = find_secondary_registry_files()

    secondary_csv = set()
    for file_path in csv_files:
        secondary_csv.update(extract_names_from_csv(file_path))

    secondary_xlsx = set()
    for file_path in xlsx_files:
        secondary_xlsx.update(extract_names_from_xlsx(file_path))

    # 하위 호환: 파일 자동 탐색에서 누락될 경우를 대비한 고정 경로 보강
    if SECONDARY_REGISTRY_PATH not in csv_files:
        secondary_csv.update(extract_names_from_csv(SECONDARY_REGISTRY_PATH))
    if SECONDARY_REGISTRY_XLSX_PATH not in xlsx_files:
        secondary_xlsx.update(extract_names_from_xlsx(SECONDARY_REGISTRY_XLSX_PATH))

    secondary = set()
    secondary.update(secondary_csv)
    secondary.update(secondary_xlsx)
    keys.update(primary)
    keys.update(secondary)

    if not primary:
        print(f"[WARN] 1차 정식 명부에서 로드된 키가 없습니다: {OFFICIAL_REGISTRY_PATH}")

    print(
        f"[INFO] 정식 명부 매칭 키 로드: 기본 {len(primary)}개 + 추가CSV {len(secondary_csv)}개 + 추가XLSX {len(secondary_xlsx)}개 = 총 {len(keys)}개"
    )
    return keys


def parse_hole_count(tags: Dict) -> int:
    """OSM 태그에서 홀 수를 파싱한다."""
    candidates = [
        str(tags.get("golf:holes", "")).strip(),
        str(tags.get("holes", "")).strip(),
    ]

    for raw in candidates:
        if not raw:
            continue
        matched = re.search(r"(\d{1,2})", raw)
        if matched:
            return int(matched.group(1))
    return 0


def has_official_keyword(name: str) -> bool:
    """이름에 정식 골프장 강한 키워드가 포함됐는지 확인한다."""
    lowered = name.casefold()
    compact = lowered.replace(" ", "")

    numeric_or_membership = ["18홀", "27홀", "36홀", "회원제"]
    if any(kw in compact for kw in numeric_or_membership):
        return True
    if any(kw in compact or kw in lowered for kw in ["컨트리클럽", "countryclub", "country club"]):
        return True

    # 영문 약어 cc/gc는 단어 경계로 확인해 오탐을 줄인다.
    if re.search(r"(^|[^a-z0-9])(cc|gc)([^a-z0-9]|$)", lowered):
        return True

    return False


def now_iso() -> str:
    """현재 시각을 ISO 형식 문자열로 반환한다."""
    return datetime.now().isoformat(timespec="seconds")


def normalize_course_name(raw_name: str) -> str:
    """골프장 이름을 화면 표시에 적합하도록 정규화한다."""
    name = re.sub(r"\s+", " ", str(raw_name or "").strip())
    name = re.sub(r"^[\[(]+\s*(.*?)\s*[\])]$", r"\1", name)
    return name.strip(" -_")


def has_golf_identity(name: str) -> bool:
    """이름에 골프장 식별 키워드가 포함됐는지 확인한다."""
    lowered = name.casefold()
    return any(keyword in lowered for keyword in GOLF_IDENTITY_KEYWORDS)


def is_suspicious_name(name: str, address: str) -> bool:
    """실제 시설명으로 보기 어려운 잡음 데이터를 걸러낸다."""
    lowered = name.casefold()
    address_missing = address == "주소 정보 없음"

    if not name or len(name) <= 1:
        return True

    if re.fullmatch(r"[A-Za-z0-9]{1,5}", name) and not has_golf_identity(name):
        return True

    if re.fullmatch(r"[A-Za-z0-9 ]+course", lowered) and not has_golf_identity(name):
        return True

    if re.fullmatch(r"[가-힣A-Za-z0-9 ]{1,12}코스", name) and not has_golf_identity(name):
        return True

    if address_missing and not has_golf_identity(name):
        if any(token in lowered for token in ["course", "코스", "hill", "lake", "in", "out"]):
            return True

    return False


def is_park_golf_facility(name: str, address: str, tags: Dict) -> bool:
    """파크골프 시설을 감지해 수집 대상에서 제외한다."""
    text = " ".join(
        [
            str(name or ""),
            str(address or ""),
            str(tags.get("name", "")),
            str(tags.get("description", "")),
            str(tags.get("sport", "")),
            str(tags.get("golf", "")),
        ]
    ).casefold()
    return any(keyword in text for keyword in PARK_GOLF_KEYWORDS)


def infer_course_type(name: str) -> str:
    """시설명 키워드를 기준으로 골프장 유형을 판별한다."""
    # 공백 제거 후 소문자 비교로 띄어쓰기 변형도 포괄한다.
    lowered = name.casefold().replace(" ", "")

    # 스크린골프 연습장 판별 (우선순위 1)
    if any(kw.replace(" ", "") in lowered for kw in SCREEN_KEYWORDS):
        return "스크린골프 연습장"

    # 파3 코스 판별 (우선순위 2)
    if any(kw.replace(" ", "") in lowered for kw in PAR3_KEYWORDS):
        return "파3"

    # 인도어 연습장 판별 (우선순위 3)
    if any(kw.replace(" ", "") in lowered for kw in INDOOR_KEYWORDS):
        return "인도우 연습장"

    # 퍼블릭 골프장 판별 (우선순위 4)
    if any(kw.replace(" ", "") in lowered for kw in PUBLIC_KEYWORDS):
        return "퍼블릭"

    return UNKNOWN_TYPE


def infer_official_course(
    name: str,
    tags: Dict,
    address: str,
    official_registry_keys: set,
) -> bool:
    """정식 골프장 여부를 보수적으로 판별한다."""
    # 1) 협회/공공 명부 매칭
    name_key = normalize_name_for_match(name)
    if name_key and name_key in official_registry_keys:
        return True

    # 2) OSM 홀 수가 18홀 이상
    holes = parse_hole_count(tags)
    if holes >= 18:
        return True

    # 3) 강한 정식 키워드 + 골프 아이덴티티 동시 만족
    # 주소가 비어 있으면 키워드만으로 정식으로 올리지 않는다.
    if address == "주소 정보 없음":
        return False

    if has_official_keyword(name) and has_golf_identity(name):
        return True

    return False


def normalize_province(raw: str) -> str:
    """원본 시/도 문자열을 표준 시/도 약칭으로 변환한다."""
    if not raw:
        return "미상"
    raw = raw.strip()
    return PROVINCE_ALIASES.get(raw, raw)


def to_region_group(province: str) -> str:
    """시/도 기준으로 권역을 반환한다."""
    if province in {"서울", "경기", "인천"}:
        return "수도권"
    if province in {"강원"}:
        return "강원권"
    if province in {"충북", "충남", "대전", "세종"}:
        return "충청권"
    if province in {"부산", "대구", "울산", "경북", "경남"}:
        return "영남권"
    if province in {"전북", "전남", "광주"}:
        return "호남권"
    if province in {"제주"}:
        return "제주권"
    return "기타"


MAJOR_CITY_CENTERS = [
    ("서울", 37.5665, 126.9780),
    ("인천", 37.4563, 126.7052),
    ("수원", 37.2636, 127.0286),
    ("춘천", 37.8813, 127.7298),
    ("청주", 36.6424, 127.4890),
    ("대전", 36.3504, 127.3845),
    ("세종", 36.4800, 127.2890),
    ("전주", 35.8242, 127.1480),
    ("광주", 35.1595, 126.8526),
    ("목포", 34.8118, 126.3922),
    ("대구", 35.8722, 128.6025),
    ("부산", 35.1796, 129.0756),
    ("울산", 35.5384, 129.3114),
    ("창원", 35.2279, 128.6811),
    ("포항", 36.0190, 129.3435),
    ("제주", 33.4996, 126.5312),
]


def infer_province_by_coords(lat: float, lng: float) -> str:
    """시/도 정보가 없을 때 좌표 기반으로 시/도를 추정한다."""
    if lat < 34.2:
        return "제주"

    if lat >= 37.4:
        if lng < 126.95:
            return "인천"
        if lng < 127.45:
            return "경기"
        return "강원"

    if 36.2 <= lat < 37.4:
        if lng < 127.15:
            return "충남"
        if lng < 127.9:
            return "충북"
        return "경북"

    if 35.4 <= lat < 36.2:
        if lng < 127.4:
            return "전북"
        if lng < 128.4:
            return "경북"
        return "경남"

    # 34.2 ~ 35.4
    if lng < 127.4:
        return "전남"
    if lng < 128.2:
        return "경남"
    return "부산"


def infer_city_by_coords(lat: float, lng: float) -> str:
    """시/군/구 정보가 없을 때 주요 도시 중심점 기준으로 가장 가까운 도시를 추정한다."""
    best_name = "미상"
    best_score = 10**9

    for city_name, c_lat, c_lng in MAJOR_CITY_CENTERS:
        score = (lat - c_lat) ** 2 + (lng - c_lng) ** 2
        if score < best_score:
            best_score = score
            best_name = city_name

    return best_name


def fetch_overpass_data() -> Dict:
    """오버패스 API에서 한국 골프장 데이터를 내려받는다."""
    last_error = None
    for endpoint in OVERPASS_ENDPOINTS:
        try:
            print(f"[INFO] Overpass 요청: {endpoint}")
            response = requests.post(
                endpoint,
                data=OVERPASS_QUERY.encode("utf-8"),
                timeout=200,
                headers={"Content-Type": "text/plain; charset=utf-8"},
            )
            response.raise_for_status()
            payload = response.json()
            print(f"[INFO] 수집 건수(raw): {len(payload.get('elements', []))}")
            return payload
        except Exception as exc:
            last_error = exc
            print(f"[WARN] 실패: {endpoint} / {exc}")
            time.sleep(1)

    raise RuntimeError(f"오버패스 API 호출 실패: {last_error}")


def pick_lat_lng(element: Dict) -> Tuple[float, float]:
    """노드/웨이/릴레이션 타입에 맞춰 좌표를 선택한다."""
    if "lat" in element and "lon" in element:
        return float(element["lat"]), float(element["lon"])
    if "center" in element and "lat" in element["center"] and "lon" in element["center"]:
        return float(element["center"]["lat"]), float(element["center"]["lon"])
    return 0.0, 0.0


def build_address(tags: Dict) -> str:
    """가능한 주소 태그를 조합해 주소 문자열을 만든다."""
    if tags.get("addr:full"):
        return tags["addr:full"].strip()

    parts = [
        tags.get("addr:province", ""),
        tags.get("addr:city", ""),
        tags.get("addr:district", ""),
        tags.get("addr:subdistrict", ""),
        tags.get("addr:street", ""),
        tags.get("addr:housenumber", ""),
    ]
    address = " ".join([str(p).strip() for p in parts if str(p).strip()])
    return address if address else "주소 정보 없음"


def pick_city(tags: Dict, province: str) -> str:
    """태그에서 시/군/구 정보를 추출한다."""
    candidates = [
        tags.get("addr:city", ""),
        tags.get("addr:county", ""),
        tags.get("addr:district", ""),
        tags.get("is_in:city", ""),
    ]
    for value in candidates:
        value = str(value).strip()
        if value:
            return value

    # 주소 기반으로 추정한다
    full = build_address(tags)
    tokens = full.split()
    if len(tokens) >= 2:
        return tokens[1]

    # 최후 fallback
    return province if province != "미상" else "미상"


def deterministic_rating(seed_text: str) -> float:
    """외부 평점 데이터가 없을 때 이름 기반으로 일관된 가상 평점을 만든다."""
    value = abs(hash(seed_text)) % 100
    return round(3.6 + (value / 100) * 1.3, 1)  # 3.6 ~ 4.9


def deterministic_reviews(seed_text: str) -> int:
    """외부 리뷰 수 데이터가 없을 때 이름 기반으로 일관된 가상 리뷰수를 만든다."""
    value = abs(hash(seed_text + "reviews")) % 2500
    return 80 + value


def ensure_tables(conn: sqlite3.Connection) -> None:
    """필수 테이블이 없으면 생성한다."""
    cur = conn.cursor()
    cur.execute(
        """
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
            source_updated_at TEXT
        )
        """
    )

    table_info = cur.execute("PRAGMA table_info(golf_course)").fetchall()
    columns = {row[1] for row in table_info}
    if "course_type" not in columns:
        cur.execute("ALTER TABLE golf_course ADD COLUMN course_type TEXT")
    if "is_operating" not in columns:
        cur.execute("ALTER TABLE golf_course ADD COLUMN is_operating INTEGER")
    if "data_source" not in columns:
        cur.execute("ALTER TABLE golf_course ADD COLUMN data_source TEXT")
    if "source_name" not in columns:
        cur.execute("ALTER TABLE golf_course ADD COLUMN source_name TEXT")
    if "source_url" not in columns:
        cur.execute("ALTER TABLE golf_course ADD COLUMN source_url TEXT")
    if "source_note" not in columns:
        cur.execute("ALTER TABLE golf_course ADD COLUMN source_note TEXT")
    if "source_updated_at" not in columns:
        cur.execute("ALTER TABLE golf_course ADD COLUMN source_updated_at TEXT")

    cur.execute("UPDATE golf_course SET is_operating = 1 WHERE is_operating IS NULL")

    cur.execute(
        """
        CREATE TABLE IF NOT EXISTS monthly_price (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            course_id INTEGER NOT NULL,
            year_month TEXT NOT NULL,
            weekday_price INTEGER NOT NULL,
            weekend_price INTEGER NOT NULL,
            FOREIGN KEY(course_id) REFERENCES golf_course(id)
        )
        """
    )

    cur.execute(
        """
        CREATE UNIQUE INDEX IF NOT EXISTS idx_monthly_price_unique
        ON monthly_price(course_id, year_month)
        """
    )
    conn.commit()


def replace_osm_courses(conn: sqlite3.Connection, rows: List[Tuple]) -> List[int]:
    """OSM 수집 데이터를 통째로 교체해 오래된 잡음 데이터를 제거한다."""
    cur = conn.cursor()
    new_ids: List[int] = []
    collected_at = now_iso()
    preferred_name_keys = set()
    skipped_by_priority = 0

    # 네이버 기반/검증된 코스 이름은 OSM 삽입을 건너뛰어 네이버 우선 정책을 유지한다.
    for row in cur.execute(
        "SELECT name, data_source, source_name, source_note FROM golf_course WHERE data_source != ?",
        (OSM_SOURCE["data_source"],),
    ).fetchall():
        name = str(row[0] or "")
        data_source = str(row[1] or "").strip().lower()
        source_name = str(row[2] or "").strip().lower()
        source_note = str(row[3] or "").strip().lower()

        if data_source == "naver_local_api" or "naver" in source_name or "naver" in source_note:
            key = normalize_name_for_match(name)
            if key:
                preferred_name_keys.add(key)

    cur.execute(
        "DELETE FROM monthly_price WHERE course_id IN (SELECT id FROM golf_course WHERE data_source = ?)",
        (OSM_SOURCE["data_source"],),
    )
    deleted_prices = cur.rowcount
    cur.execute("DELETE FROM golf_course WHERE data_source = ?", (OSM_SOURCE["data_source"],))
    deleted_courses = cur.rowcount

    for row in rows:
        name_key = normalize_name_for_match(row[0])
        if name_key and name_key in preferred_name_keys:
            skipped_by_priority += 1
            continue

        cur.execute(
            """
            INSERT INTO golf_course
            (name, course_type, is_operating, region_group, region, city, address, lat, lng, rating, review_count, website, phone, data_source, source_name, source_url, source_note, source_updated_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                row[0], row[1], row[2], row[3], row[4], row[5], row[6], row[7], row[8], row[9], row[10], row[11], row[12],
                OSM_SOURCE["data_source"], OSM_SOURCE["source_name"], OSM_SOURCE["source_url"], OSM_SOURCE["source_note"], collected_at,
            ),
        )
        new_ids.append(cur.lastrowid)

    conn.commit()
    print(f"[INFO] OSM 기존 코스 삭제: {deleted_courses}, 가격 삭제: {deleted_prices}")
    print(f"[INFO] OSM 신규 삽입: {len(new_ids)}")
    print(f"[INFO] OSM 삽입 제외(네이버 우선): {skipped_by_priority}")
    return new_ids


def ensure_prices(conn: sqlite3.Connection, course_ids: List[int]) -> None:
    """신규 골프장에 2025~2026 월별 가격 데이터를 채운다."""
    cur = conn.cursor()

    for cid in course_ids:
        base = 130000 + (cid % 37) * 4500
        for year in [2025, 2026]:
            for month in range(1, 13):
                ym = f"{year}-{month:02d}"
                seasonal = 30000 if month in [4, 5, 9, 10] else (12000 if month in [6, 7, 8] else -8000)
                weekday = base + seasonal
                weekend = weekday + 55000
                cur.execute(
                    """
                    INSERT OR IGNORE INTO monthly_price (course_id, year_month, weekday_price, weekend_price)
                    VALUES (?, ?, ?, ?)
                    """,
                    (cid, ym, weekday, weekend),
                )

    conn.commit()
    print(f"[INFO] 월별 가격 생성 완료(대상 코스 수): {len(course_ids)}")


def transform_elements(payload: Dict) -> List[Tuple]:
    """오버패스 요소를 DB 입력 스키마 형태로 변환한다."""
    rows: List[Tuple] = []
    seen = set()
    skipped = 0
    park_skipped = 0
    non_operating_skipped = 0
    official_registry_keys = load_official_registry_names()

    for el in payload.get("elements", []):
        tags = el.get("tags", {})
        name = normalize_course_name(tags.get("name", ""))
        if not name:
            continue

        lat, lng = pick_lat_lng(el)
        if lat == 0.0 and lng == 0.0:
            continue

        province_raw = (
            str(tags.get("addr:province", "")).strip()
            or str(tags.get("is_in:state", "")).strip()
            or str(tags.get("addr:state", "")).strip()
        )
        province = normalize_province(province_raw)
        if province == "미상":
            province = infer_province_by_coords(lat, lng)

        city = pick_city(tags, province)
        if city in {"미상", "", province}:
            city = infer_city_by_coords(lat, lng)
        region_group = to_region_group(province)
        address = build_address(tags)

        if is_park_golf_facility(name, address, tags):
            park_skipped += 1
            continue

        if not is_actually_operating(name, address=address, tags=tags):
            non_operating_skipped += 1
            continue

        if is_suspicious_name(name, address):
            skipped += 1
            continue

        website = str(tags.get("website", "")).strip()
        phone = str(tags.get("phone", tags.get("contact:phone", ""))).strip()
        course_type = infer_course_type(name)
        if course_type == UNKNOWN_TYPE and infer_official_course(name, tags, address, official_registry_keys):
            course_type = "정식 골프장(18홀)"

        rating = deterministic_rating(name)
        review_count = deterministic_reviews(name)

        unique_key = (name, round(lat, 5), round(lng, 5))
        if unique_key in seen:
            continue
        seen.add(unique_key)

        rows.append(
            (
                name,
                course_type,
                region_group,
                province,
                city,
                address,
                1,
                lat,
                lng,
                rating,
                review_count,
                website,
                phone,
            )
        )

    print(f"[INFO] 변환 결과(중복 제거 후): {len(rows)} / 제외(잡음): {skipped} / 제외(파크골프): {park_skipped} / 제외(비운영): {non_operating_skipped}")
    return rows


def main() -> None:
    """전국 골프장 데이터를 수집해 DB에 적재한다."""
    # VWorld 정부 골프장현황도 키가 있으면 정식 명부 CSV를 먼저 최신화한다.
    if get_env_value("VWORLD_API_KEY") or get_env_value("DATA_GO_KR_SERVICE_KEY"):
        try:
            from sync_vworld_registry import sync_registry

            print("[INFO] VWorld 정부 골프장 명부 동기화 시작...")
            sync_registry()
        except Exception as exc:
            print(f"[WARN] VWorld 명부 동기화 실패: {exc}")

    payload = fetch_overpass_data()
    rows = transform_elements(payload)
    if not rows:
        print("[WARN] 적재할 데이터가 없습니다.")
        return

    conn = sqlite3.connect(DB_PATH)
    try:
        ensure_tables(conn)
        new_course_ids = replace_osm_courses(conn, rows)
        ensure_prices(conn, new_course_ids)

        # 네이버 로컬 API 키가 있으면 정합성 보정(주소/유형)을 연계 실행한다.
        if get_env_value("NAVER_SEARCH_CLIENT_ID") and get_env_value("NAVER_SEARCH_CLIENT_SECRET"):
            try:
                from enrich_naver_consistency import update_consistency

                print("[INFO] 네이버 정합성 보정 시작...")
                update_consistency()
            except Exception as exc:
                print(f"[WARN] 네이버 정합성 보정 실패: {exc}")
        else:
            print("[INFO] NAVER_SEARCH_CLIENT_ID/SECRET 미설정으로 네이버 정합성 보정을 건너뜁니다.")

        total_courses = conn.execute("SELECT COUNT(*) FROM golf_course").fetchone()[0]
        total_prices = conn.execute("SELECT COUNT(*) FROM monthly_price").fetchone()[0]
        print(f"[DONE] 전체 골프장 수: {total_courses}")
        print(f"[DONE] 전체 월별 가격 행 수: {total_prices}")
    finally:
        conn.close()


if __name__ == "__main__":
    main()
