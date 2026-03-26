import os
import re
import sqlite3
import time
import csv
from datetime import datetime
from typing import Dict, List, Tuple, Set

import requests
import urllib3

# GolfSpotKorea 루트를 sys.path에 추가 (env_loader, operating_filter import)
_ROOT = __import__('pathlib').Path(__file__).resolve().parent.parent
__import__('sys').path.insert(0, str(_ROOT))

from env_loader import get_env_value, load_project_env, warn_placeholder_env
from operating_filter import is_actually_operating

urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

load_project_env()
warn_placeholder_env(["NAVER_SEARCH_CLIENT_ID", "NAVER_SEARCH_CLIENT_SECRET", "VWORLD_API_KEY", "DATA_GO_KR_SERVICE_KEY"])

BASE_DIR = str(_ROOT)   # GolfSpotKorea 루트 (이전: scripts/ 폴더)
DB_PATH = os.path.join(BASE_DIR, "golfspot.db")
NAVER_LOCAL_URL = "https://openapi.naver.com/v1/search/local.json"
DATA_DIR = os.path.join(BASE_DIR, "data")
MASTER_REGISTRY_PATH = os.path.join(DATA_DIR, "official_course_registry.csv")

# 전국 주요 시/도 검색 키워드 - 여러 유형으로 강화 검색
SEARCH_KEYWORDS = [
    # 기본 골프장 검색
    "서울 골프장",
    "경기 골프장",
    "인천 골프장",
    "강원 골프장",
    "대전 골프장",
    "세종 골프장",
    "충북 골프장",
    "충남 골프장",
    "광주 골프장",
    "전북 골프장",
    "전남 골프장",
    "대구 골프장",
    "부산 골프장",
    "울산 골프장",
    "경북 골프장",
    "경남 골프장",
    "제주 골프장",
    # 추가 검색 키워드 - 스크린 골프
    "서울 스크린골프",
    "경기 스크린골프",
    "부산 스크린골프",
    "대구 스크린골프",
    # 추가 검색 키워드 - 인도우 골프
    "서울 인도우골프",
    "경기 인도우골프",
    "부산 인도우골프",
    # 추가 검색 키워드 - 퍼블릭
    "서울 퍼블릭골프",
    "경기 퍼블릭골프",
    # 추가 검색 키워드 - 골프 연습장
    "서울 골프연습장",
    "경기 골프연습장",
    # 추가 검색 키워드 - 컨트리 클럽
    "경기 컨트리클럽",
    "강원 컨트리클럽",
]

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

NAVER_SOURCE = {
    "data_source": "naver_local_api",
    "source_name": "Naver Local Search API",
    "source_url": NAVER_LOCAL_URL,
    "source_note": "네이버 로컬 검색 API 수집",
}

PARK_GOLF_KEYWORDS = [
    "파크골프",
    "파크 골프",
    "park golf",
    "parkgolf",
    "park-golf",
]

# 유형별 키워드 매핑
COURSE_TYPE_KEYWORDS = {
    "스크린": [
        "스크린",
        "screen",
        "시뮬레이터",
        "simulator",
    ],
    "인도우": [
        "인도우",
        "indoor",
        "실내",
        "실내골프",
    ],
    "퍼블릭": [
        "퍼블릭",
        "public",
        "대중",
    ],
    "파3": [
        "파3",
        "par3",
        "par-3",
        "short",
    ],
}

GOLF_IDENTITY_KEYWORDS = [
    "골프",
    "golf",
    "cc",
    "gc",
    "컨트리",
    "country",
    "체력단련장",
    "연습장",
    "driving",
    "par3",
    "파3",
    "스크린",
    "인도우",
    "indoor",
]

NON_GOLF_NOISE_KEYWORDS = [
    "막국수",
    "매운탕",
    "한정식",
    "식당",
    "카페",
    "횟집",
    "국밥",
    "찌개",
    "닭갈비",
    "불고기",
    "restaurant",
    "cafe",
]

# 수동 분류 규칙 - 유명 골프장 매핑 (지역별)
MANUAL_COURSE_RULES = {
    # 경기 지역의 유명 정식골프장들
    "에이씨씨": "정식골프장",
    "안성 cc": "정식골프장",
    "안성씨씨": "정식골프장",
    "블루원cc": "정식골프장",
    "블루원 cc": "정식골프장",
    "타이탄": "정식골프장",
    "타이탄 cc": "정식골프장",
    "타이탄cc": "정식골프장",
    "쌍용cc": "정식골프장",
    "쌍용 cc": "정식골프장",
    "가평cc": "정식골프장",
    "가평 cc": "정식골프장",
    "용인cc": "정식골프장",
    "용인 cc": "정식골프장",
    "레이크사이드cc": "정식골프장",
    "레이크사이드 cc": "정식골프장",
    "오크밸리": "정식골프장",
    "오크밸리cc": "정식골프장",
    "베어우드cc": "정식골프장",
    "베어우드 cc": "정식골프장",
    # 강원 지역
    "엘리시안cc": "정식골프장",
    "엘리시안 cc": "정식골프장",
    "강릉cc": "정식골프장",
    "강릉 cc": "정식골프장",
    # 서울 근교
    "남서울cc": "정식골프장",
    "남서울 cc": "정식골프장",
    "서울cc": "정식골프장",
    "서울 cc": "정식골프장",
    # 스크린 골프 유명점
    "골프존": "스크린",
    "골프 존": "스크린",
    "golfzon": "스크린",
    "tpi": "스크린",
    "t피": "스크린",
    "탑골프": "스크린",
    "top golf": "스크린",
    "에바골프": "스크린",
    # 인도우 골프 유명점
    "인도우골프": "인도우",
    "indoor golf": "인도우",
}



def now_iso() -> str:
    """현재 시각을 ISO 형식 문자열로 반환한다."""
    return datetime.now().isoformat(timespec="seconds")


def normalize_name_for_match(raw_name: str) -> str:
    """명부/수집 데이터 이름 비교용 정규화 키를 만든다."""
    value = str(raw_name or "").casefold().strip()
    value = re.sub(r"\([^)]*\)", "", value)
    value = re.sub(r"\[[^\]]*\]", "", value)
    value = value.replace("컨트리클럽", "cc")
    value = value.replace("country club", "cc")
    value = value.replace("countryclub", "cc")
    value = value.replace("골프클럽", "gc")
    value = value.replace("golf club", "gc")
    value = re.sub(r"[^0-9a-z가-힣]", "", value)
    return value


def classify_course_type_by_holes(holes: int) -> str:
    """홀수 기준으로 유형을 분류한다.

    규칙:
    - 18 이상: 정식 골프장(18홀)
    - 9: 퍼블릭
    - 9 미만: 파3
    """
    if holes >= 18:
        return "정식 골프장(18홀)"
    if holes == 9:
        return "퍼블릭"
    if 0 < holes < 9:
        return "파3"
    return ""


def parse_hole_count_value(raw_value) -> int:
    """홀수 값을 정수로 파싱한다."""
    text = str(raw_value or "").strip()
    if not text:
        return 0
    matched = re.search(r"(\d{1,3})", text)
    if not matched:
        return 0
    try:
        return int(matched.group(1))
    except Exception:
        return 0


def load_master_registry_names() -> Set[str]:
    """data 폴더의 명부 파일을 마스터로 로드해 정규화 키 집합으로 반환한다."""
    keys: Set[str] = set()

    def pick_name_columns(headers: List[str]) -> List[str]:
        preferred = {
            "name", "golf_name", "golfname", "골프장명", "업소명", "시설명", "명칭", "코스명"
        }
        target = [h for h in headers if h and h.strip().lower() in preferred]
        if target:
            return target
        fuzzy = ["골프", "코스", "시설", "업소", "name", "course"]
        target = [h for h in headers if any(k in h.lower() for k in fuzzy)]
        return target if target else (headers[:1] if headers else [])

    def extract_csv(path: str) -> Set[str]:
        found: Set[str] = set()
        if not os.path.exists(path):
            return found
        try:
            with open(path, "rb") as fp:
                raw = fp.read()
            if raw.count(b"\x00") > 8:
                return found
            text = ""
            for enc in ["utf-8-sig", "utf-8", "cp949", "euc-kr", "latin1"]:
                try:
                    text = raw.decode(enc)
                    break
                except Exception:
                    continue
            if not text.strip():
                return found
            sample = text[:2048]
            delim = ","
            for sep in [",", "\t", ";", "|"]:
                if sample.count(sep) >= 1:
                    delim = sep
                    break
            reader = csv.DictReader(text.splitlines(), delimiter=delim)
            headers = [h.strip() for h in (reader.fieldnames or []) if h]
            cols = pick_name_columns(headers)
            for row in reader:
                for col in cols:
                    key = normalize_name_for_match(row.get(col, ""))
                    if key:
                        found.add(key)
        except Exception:
            return found
        return found

    def extract_xlsx(path: str) -> Set[str]:
        found: Set[str] = set()
        if not os.path.exists(path):
            return found
        try:
            from openpyxl import load_workbook
            wb = load_workbook(path, data_only=True, read_only=True)
        except Exception:
            return found
        try:
            for ws in wb.worksheets:
                rows = ws.iter_rows(values_only=True)
                try:
                    header = next(rows)
                except StopIteration:
                    continue
                headers = [str(v).strip() if v is not None else "" for v in header]
                cols = pick_name_columns(headers)
                idxs = [headers.index(c) for c in cols if c in headers]
                for row in rows:
                    for idx in idxs:
                        if idx < len(row):
                            key = normalize_name_for_match(row[idx] or "")
                            if key:
                                found.add(key)
        finally:
            wb.close()
        return found

    keys.update(extract_csv(MASTER_REGISTRY_PATH))

    if os.path.isdir(DATA_DIR):
        for fname in os.listdir(DATA_DIR):
            lower = fname.lower()
            fpath = os.path.join(DATA_DIR, fname)
            if lower.endswith(".csv"):
                keys.update(extract_csv(fpath))
            elif lower.endswith(".xlsx"):
                keys.update(extract_xlsx(fpath))

    print(f"[INFO] 마스터 명부 키 로드(data 폴더 기준): {len(keys)}개")
    return keys


def load_master_registry_hole_type_map() -> Dict[str, str]:
    """data 폴더 명부에서 홀수(홀) 기준 유형 매핑을 만든다."""
    hole_by_key: Dict[str, int] = {}

    def pick_columns(headers: List[str]) -> Tuple[List[str], List[str]]:
        name_candidates = ["name", "golf_name", "golfname", "골프장명", "업소명", "시설명", "명칭", "코스명"]
        hole_candidates = ["홀수(홀)", "홀수", "holes", "hole", "golf:holes"]

        lowered = {h: h.lower() for h in headers}
        name_cols = [h for h in headers if lowered.get(h, "") in name_candidates]
        if not name_cols:
            name_cols = [h for h in headers if any(k in lowered.get(h, "") for k in ["골프", "코스", "시설", "업소", "name", "course"])]
        if not name_cols and headers:
            name_cols = [headers[0]]

        hole_cols = [h for h in headers if lowered.get(h, "") in hole_candidates]
        if not hole_cols:
            hole_cols = [h for h in headers if "홀" in h or "hole" in lowered.get(h, "")]

        return name_cols, hole_cols

    def update_key_holes(name_raw: str, hole_raw) -> None:
        key = normalize_name_for_match(name_raw)
        if not key:
            return
        holes = parse_hole_count_value(hole_raw)
        prev = hole_by_key.get(key, 0)
        if holes > prev:
            hole_by_key[key] = holes

    def extract_csv(path: str) -> None:
        if not os.path.exists(path):
            return
        try:
            with open(path, "rb") as fp:
                raw = fp.read()
            if raw.count(b"\x00") > 8:
                return
            text = ""
            for enc in ["utf-8-sig", "utf-8", "cp949", "euc-kr", "latin1"]:
                try:
                    text = raw.decode(enc)
                    break
                except Exception:
                    continue
            if not text.strip():
                return
            sample = text[:2048]
            delim = ","
            for sep in [",", "\t", ";", "|"]:
                if sample.count(sep) >= 1:
                    delim = sep
                    break
            reader = csv.DictReader(text.splitlines(), delimiter=delim)
            headers = [h.strip() for h in (reader.fieldnames or []) if h]
            name_cols, hole_cols = pick_columns(headers)
            for row in reader:
                for ncol in name_cols:
                    if hole_cols:
                        update_key_holes(row.get(ncol, ""), row.get(hole_cols[0], ""))
                    else:
                        update_key_holes(row.get(ncol, ""), "")
        except Exception:
            return

    def extract_xlsx(path: str) -> None:
        if not os.path.exists(path):
            return
        try:
            from openpyxl import load_workbook
            wb = load_workbook(path, data_only=True, read_only=True)
        except Exception:
            return
        try:
            for ws in wb.worksheets:
                rows = ws.iter_rows(values_only=True)
                try:
                    header = next(rows)
                except StopIteration:
                    continue
                headers = [str(v).strip() if v is not None else "" for v in header]
                name_cols, hole_cols = pick_columns(headers)
                name_idxs = [headers.index(c) for c in name_cols if c in headers]
                hole_idx = headers.index(hole_cols[0]) if hole_cols and hole_cols[0] in headers else -1

                for row in rows:
                    for nidx in name_idxs:
                        if nidx >= len(row):
                            continue
                        hole_val = row[hole_idx] if hole_idx >= 0 and hole_idx < len(row) else ""
                        update_key_holes(row[nidx], hole_val)
        finally:
            wb.close()

    if os.path.isdir(DATA_DIR):
        for fname in os.listdir(DATA_DIR):
            lower = fname.lower()
            fpath = os.path.join(DATA_DIR, fname)
            if lower.endswith(".csv"):
                extract_csv(fpath)
            elif lower.endswith(".xlsx"):
                extract_xlsx(fpath)

    type_map: Dict[str, str] = {}
    for key, holes in hole_by_key.items():
        ctype = classify_course_type_by_holes(holes)
        if ctype:
            type_map[key] = ctype

    print(f"[INFO] 마스터 명부 홀수 기반 유형 매핑: {len(type_map)}개")
    return type_map


def load_master_registry_display_names() -> List[str]:
    """마스터 명부 CSV의 원본 시설명 목록을 로드한다."""
    names: List[str] = []
    if not os.path.exists(MASTER_REGISTRY_PATH):
        return names

    try:
        with open(MASTER_REGISTRY_PATH, "r", encoding="utf-8-sig", newline="") as fp:
            reader = csv.DictReader(fp)
            for row in reader:
                name = str(row.get("name", "") or "").strip()
                if name:
                    names.append(name)
    except Exception:
        return []

    # 표시명 기준 중복 제거
    seen = set()
    deduped = []
    for name in names:
        key = normalize_name_for_match(name)
        if not key or key in seen:
            continue
        seen.add(key)
        deduped.append(name)
    return deduped


def build_fallback_rows_from_master() -> List[Tuple]:
    """외부 API가 불안정할 때 data 폴더 마스터 명부로 기본 레코드를 생성한다."""
    names = load_master_registry_display_names()
    rows: List[Tuple] = []

    base_lat = 37.56777
    base_lng = 126.98317
    for idx, name in enumerate(names):
        # 동일 좌표 완전 중복을 피하기 위해 미세 오프셋을 준다.
        lat = base_lat + ((idx % 20) * 0.0001)
        lng = base_lng + ((idx % 20) * 0.0001)
        rows.append(
            (
                name,
                "정식 골프장(18홀)",
                "기타",
                "미상",
                "미상",
                "주소 정보 없음",
                1,
                lat,
                lng,
                deterministic_rating(name),
                deterministic_reviews(name),
                "",
                "",
            )
        )

    print(f"[WARN] 네이버 API 폴백: 마스터 명부 기반 기본 레코드 생성 {len(rows)}개")
    return rows


def normalize_province(raw: str) -> str:
    """원본 시/도 문자열을 표준 시/도 약칭으로 변환한다."""
    if not raw:
        return "미상"
    return PROVINCE_ALIASES.get(raw.strip(), raw.strip())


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


def deterministic_rating(seed_text: str) -> float:
    """외부 평점 데이터가 없을 때 이름 기반으로 일관된 가상 평점을 만든다."""
    value = abs(hash(seed_text)) % 100
    return round(3.6 + (value / 100) * 1.3, 1)


def deterministic_reviews(seed_text: str) -> int:
    """외부 리뷰 수 데이터가 없을 때 이름 기반으로 일관된 가상 리뷰수를 만든다."""
    value = abs(hash(seed_text + "reviews")) % 2500
    return 80 + value


def strip_html(text: str) -> str:
    """API 응답의 HTML 태그를 제거한다."""
    return re.sub(r"<[^>]+>", "", text or "").strip()


def normalize_course_type_label(course_type: str) -> str:
    """유형 라벨을 서비스 표준 라벨로 정규화한다."""
    value = str(course_type or "").strip()
    mapping = {
        "정식골프장": "정식 골프장(18홀)",
        "정식 골프장": "정식 골프장(18홀)",
        "스크린": "스크린골프 연습장",
        "인도우": "인도우 연습장",
    }
    return mapping.get(value, value or "미확인")


def has_golf_identity_text(name: str, category: str, description: str) -> bool:
    """텍스트 조합에서 골프 관련 정체성을 확인한다."""
    text = f"{name} {category} {description}".casefold()
    compact = text.replace(" ", "")
    return any(keyword in compact for keyword in [kw.casefold().replace(" ", "") for kw in GOLF_IDENTITY_KEYWORDS])


def is_noise_place(name: str, category: str, description: str) -> bool:
    """골프와 무관한 잡음 업종을 감지한다."""
    text = f"{name} {category} {description}".casefold()
    return any(keyword in text for keyword in NON_GOLF_NOISE_KEYWORDS)


def extract_course_type_from_keywords(
    name: str,
    category: str,
    description: str = "",
    master_registry_keys: Set[str] = None,
    master_registry_type_map: Dict[str, str] = None,
) -> str:
    """
    골프장 이름과 카테고리, 설명으로부터 골프장 유형을 추출한다.
    반환값: "정식골프장", "스크린", "인도우", "퍼블릭", "파3", "미확인"
    """
    # 이름 정규화
    name_lower = name.lower()
    category_lower = category.lower()
    desc_lower = description.lower()
    combined_text = f"{name_lower} {category_lower} {desc_lower}"

    # 0️⃣ data 폴더 마스터 명부 우선 매칭
    name_key = normalize_name_for_match(name)
    if master_registry_type_map and name_key in master_registry_type_map:
        return normalize_course_type_label(master_registry_type_map[name_key])

    if master_registry_keys:
        if name_key in master_registry_keys:
            return normalize_course_type_label("정식 골프장(18홀)")
    
    # 1️⃣ 수동 분류 규칙 먼저 확인 (가장 정확도 높음)
    for rule_keyword, course_type in MANUAL_COURSE_RULES.items():
        if rule_keyword.lower() in name_lower:
            return normalize_course_type_label(course_type)
    
    # 2️⃣ 설명 텍스트에서 유형 키워드 추출
    for course_type, keywords in COURSE_TYPE_KEYWORDS.items():
        for keyword in keywords:
            if keyword.lower() in combined_text:
                return normalize_course_type_label(course_type)
    
    # 3️⃣ 카테고리에서 cc나 country 패턴 감지
    if any(pattern in category_lower for pattern in ["cc", "country", "country club", "18홀"]):
        return normalize_course_type_label("정식골프장")
    
    # 4️⃣ 설명에서 "18홀" 또는 "정식" 키워드
    if "18홀" in description or "정식" in description or "18 hole" in description:
        return normalize_course_type_label("정식골프장")

    # 군/공공 체력단련장은 골프장 케이스가 많아 정식으로 우선 분류한다.
    if "체력단련장" in name or "체력단련장" in category or "체력단련장" in description:
        return normalize_course_type_label("정식골프장")
    
    return normalize_course_type_label("미확인")


def infer_course_type_from_naver_data(
    item: Dict,
    master_registry_keys: Set[str],
    master_registry_type_map: Dict[str, str],
) -> str:
    """
    네이버 API 응답 항목에서 골프장 유형을 추론한다.
    네이버 로컬 API는 description 필드를 제공할 수 있다.
    """
    name = strip_html(item.get("title", ""))
    category = str(item.get("category", ""))
    description = strip_html(item.get("description", ""))
    
    return extract_course_type_from_keywords(
        name,
        category,
        description,
        master_registry_keys,
        master_registry_type_map,
    )



def to_wgs84(mapx: str, mapy: str) -> Tuple[float, float]:
    """Naver Local의 mapx/mapy를 WGS84 추정 좌표로 변환한다."""
    try:
        x = float(mapx)
        y = float(mapy)
    except Exception:
        return 0.0, 0.0

    # 로컬 API는 보통 경도/위도 * 1e7 형태를 반환한다
    if abs(x) > 1000 and abs(y) > 1000:
        lng = x / 1e7
        lat = y / 1e7
        return lat, lng

    # 이미 위경도일 가능성 fallback
    return y, x


def safe_get(url: str, headers: Dict, params: Dict, timeout: int = 20) -> requests.Response:
    """SSL 검증을 유지한 상태로 GET 요청을 수행한다."""
    try:
        return requests.get(url, headers=headers, params=params, timeout=timeout)
    except requests.exceptions.SSLError as exc:
        raise RuntimeError(f"네이버 API SSL 검증 실패: {exc}") from exc


def fetch_naver_local_items(client_id: str, client_secret: str) -> List[Dict]:
    """네이버 로컬 검색 API에서 전국 골프장 후보를 수집한다."""
    headers = {
        "X-Naver-Client-Id": client_id,
        "X-Naver-Client-Secret": client_secret,
    }

    all_items: List[Dict] = []
    popularity_score_map: Dict[str, int] = {}
    hit_count_map: Dict[str, int] = {}

    keyword_limit = int(get_env_value("NAVER_KEYWORD_LIMIT") or 0)
    target_keywords = SEARCH_KEYWORDS[:keyword_limit] if keyword_limit > 0 else SEARCH_KEYWORDS

    max_pages = int(get_env_value("NAVER_MAX_PAGES") or 0)
    start_points = [1, 51, 101, 151, 201, 251]
    if max_pages > 0:
        start_points = start_points[:max_pages]

    for keyword in target_keywords:
        print(f"[INFO] 검색: {keyword}")

        # 네이버 로컬 검색은 start + display로 페이지네이션 한다.
        # random(정확도) + comment(인기도) 두 축을 함께 수집한다.
        for sort_kind in ["random", "comment"]:
            for start in start_points:
                params = {
                    "query": keyword,
                    "display": 50,
                    "start": start,
                    "sort": sort_kind,
                }

                try:
                    response = safe_get(NAVER_LOCAL_URL, headers=headers, params=params, timeout=20)
                    if response.status_code != 200:
                        print(f"[WARN] 네이버 로컬 API 응답 오류({response.status_code}) - keyword={keyword}, sort={sort_kind}, start={start}")
                        continue

                    payload = response.json()
                    items = payload.get("items", [])
                    all_items.extend(items)
                except Exception as exc:
                    print(f"[WARN] 네이버 요청 실패 - keyword={keyword}, sort={sort_kind}, start={start} / {exc}")
                    continue

                for rank, item in enumerate(items, start=1):
                    name = strip_html(item.get("title", ""))
                    key = normalize_name_for_match(name)
                    if not key:
                        continue

                    # comment 정렬에서 상위 노출일수록 인기도 점수를 높게 반영한다.
                    score = 3 if sort_kind == "comment" else 1
                    score += max(0, 6 - (rank // 10))
                    popularity_score_map[key] = popularity_score_map.get(key, 0) + score
                    hit_count_map[key] = hit_count_map.get(key, 0) + 1

                # 더 이상 데이터가 없으면 중단한다
                if len(items) < 50:
                    break

                # 과도한 호출을 피하기 위해 짧게 대기한다
                time.sleep(0.2)

    # 후속 변환 단계에서 인기도를 사용할 수 있도록 부가 필드를 주입한다.
    for item in all_items:
        key = normalize_name_for_match(strip_html(item.get("title", "")))
        item["_popularity_score"] = popularity_score_map.get(key, 0)
        item["_hit_count"] = hit_count_map.get(key, 0)

    print(f"[INFO] 네이버 로컬 raw 수집 건수: {len(all_items)}")
    return all_items


def transform_items(
    items: List[Dict],
    master_registry_keys: Set[str],
    master_registry_type_map: Dict[str, str],
) -> List[Tuple]:
    """네이버 로컬 응답을 DB 입력 스키마로 변환한다."""
    rows: List[Tuple] = []
    seen = set()
    park_skipped = 0
    non_operating_skipped = 0
    noise_skipped = 0

    for item in items:
        name = strip_html(item.get("title", ""))
        if not name:
            continue

        category = str(item.get("category", ""))
        description = strip_html(item.get("description", ""))
        park_text = f"{name} {category}".casefold()
        if any(keyword in park_text for keyword in PARK_GOLF_KEYWORDS):
            park_skipped += 1
            continue

        # 골프 정체성이 약하고 잡음 업종으로 보이면 제외한다.
        if is_noise_place(name, category, description) and not has_golf_identity_text(name, category, description):
            noise_skipped += 1
            continue

        if not has_golf_identity_text(name, category, description):
            noise_skipped += 1
            continue

        address = (item.get("roadAddress") or item.get("address") or "주소 정보 없음").strip()
        if not is_actually_operating(name, address=address, category=category):
            non_operating_skipped += 1
            continue

        tokens = address.split()

        province = normalize_province(tokens[0] if len(tokens) >= 1 else "")
        city = tokens[1] if len(tokens) >= 2 else province
        region_group = to_region_group(province)

        lat, lng = to_wgs84(item.get("mapy", "0"), item.get("mapx", "0"))
        if lat == 0.0 and lng == 0.0:
            continue

        phone = (item.get("telephone") or "").strip()
        website = (item.get("link") or "").strip()

        # data 폴더 마스터 명부 + 네이버 텍스트 기반 유형 추출
        course_type = normalize_course_type_label(
            infer_course_type_from_naver_data(item, master_registry_keys, master_registry_type_map)
        )

        popularity_score = int(item.get("_popularity_score") or 0)
        hit_count = int(item.get("_hit_count") or 0)
        review_count = deterministic_reviews(name) + (popularity_score * 2) + (hit_count * 3)
        rating = min(5.0, round(deterministic_rating(name) + min(0.8, popularity_score / 250), 1))

        key = (name, round(lat, 5), round(lng, 5))
        if key in seen:
            continue
        seen.add(key)

        rows.append(
            (
                name,
                course_type,  # 🆕 추출한 유형 사용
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

    print(f"[INFO] 변환 결과(중복 제거 후): {len(rows)} / 제외(파크골프): {park_skipped} / 제외(잡음): {noise_skipped} / 제외(비운영): {non_operating_skipped}")
    return rows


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


def upsert_courses(conn: sqlite3.Connection, rows: List[Tuple]) -> List[int]:
    """
    골프장 레코드를 삽입/갱신하고 신규 course_id 목록을 반환한다.

    매칭 우선순위:
      1. (이름 + 좌표) 완전 일치 → 기존 레코드 갱신
      2. 정규화 이름 일치 (vworld_master 등 기존 마스터) → 좌표/평점 포함 전체 갱신
      3. 신규 레코드 삽입
    """
    cur = conn.cursor()

    # 기존 레코드: (이름, lat, lng) → id
    existing_by_coord: Dict[Tuple, int] = {}
    # 기존 레코드: normalize_key(이름) → id
    existing_by_name: Dict[str, int] = {}

    for r in cur.execute("SELECT id, name, lat, lng FROM golf_course").fetchall():
        coord_key = (r[1], round(r[2], 5), round(r[3], 5))
        existing_by_coord[coord_key] = r[0]
        name_key = normalize_name_for_match(r[1])
        if name_key not in existing_by_name:
            existing_by_name[name_key] = r[0]

    new_ids: List[int] = []
    inserted = 0
    updated = 0
    collected_at = now_iso()

    for row in rows:
        # 튜플 구조: (name, course_type, region_group, province, city, address, is_operating, lat, lng, rating, review_count, website, phone)
        coord_key = (row[0], round(float(row[7]), 5), round(float(row[8]), 5))
        name_key = normalize_name_for_match(row[0])

        # 1순위: 이름+좌표 완전 일치
        match_id = existing_by_coord.get(coord_key)
        # 2순위: 이름 정규화 일치 (vworld_master 좌표가 달라도 같은 시설)
        if match_id is None:
            match_id = existing_by_name.get(name_key)

        if match_id is not None:
            cur.execute(
                """
                UPDATE golf_course
                   SET course_type      = ?,
                       is_operating     = ?,
                       region_group     = ?,
                       region           = ?,
                       city             = ?,
                       address          = ?,
                       lat              = ?,
                       lng              = ?,
                       rating           = ?,
                       review_count     = ?,
                       website          = ?,
                       phone            = ?,
                       data_source      = ?,
                       source_name      = ?,
                       source_url       = ?,
                       source_note      = ?,
                       source_updated_at = ?
                 WHERE id = ?
                """,
                (
                    row[1], row[6], row[2], row[3], row[4], row[5],
                    row[7], row[8], row[9], row[10], row[11], row[12],
                    NAVER_SOURCE["data_source"], NAVER_SOURCE["source_name"],
                    NAVER_SOURCE["source_url"], NAVER_SOURCE["source_note"],
                    collected_at, match_id,
                ),
            )
            # 캐시 갱신 (좌표가 바뀌었을 수 있음)
            existing_by_coord[coord_key] = match_id
            updated += 1
            continue

        cur.execute(
            """
            INSERT INTO golf_course
            (name, course_type, is_operating, region_group, region, city, address,
             lat, lng, rating, review_count, website, phone,
             data_source, source_name, source_url, source_note, source_updated_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                row[0], row[1], row[6], row[2], row[3], row[4], row[5],
                row[7], row[8], row[9], row[10], row[11], row[12],
                NAVER_SOURCE["data_source"], NAVER_SOURCE["source_name"],
                NAVER_SOURCE["source_url"], NAVER_SOURCE["source_note"], collected_at,
            ),
        )
        new_ids.append(cur.lastrowid)
        existing_by_coord[coord_key] = cur.lastrowid
        existing_by_name[name_key] = cur.lastrowid
        inserted += 1

    conn.commit()
    print(f"[INFO] 골프장 신규 삽입: {inserted}, 기존 갱신(좌표/평점 보강): {updated}")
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


def main() -> None:
    """네이버 지도 기반 전국 골프장 검색 데이터를 DB에 반영한다."""
    client_id = get_env_value("NAVER_SEARCH_CLIENT_ID")
    client_secret = get_env_value("NAVER_SEARCH_CLIENT_SECRET")
    master_registry_keys = load_master_registry_names()
    master_registry_type_map = load_master_registry_hole_type_map()

    if get_env_value("VWORLD_API_KEY") or get_env_value("DATA_GO_KR_SERVICE_KEY"):
        try:
            from sync_vworld_registry import sync_registry

            print("[INFO] VWorld 정부 골프장 명부 동기화 시작...")
            sync_registry()
        except Exception as exc:
            print(f"[WARN] VWorld 명부 동기화 실패: {exc}")

    if not client_id or not client_secret:
        raise RuntimeError(
            "NAVER_SEARCH_CLIENT_ID / NAVER_SEARCH_CLIENT_SECRET 환경변수가 필요합니다."
        )

    try:
        items = fetch_naver_local_items(client_id, client_secret)
        rows = transform_items(items, master_registry_keys, master_registry_type_map)
    except Exception as exc:
        print(f"[WARN] 네이버 수집 실패, 마스터 명부 폴백으로 전환: {exc}")
        rows = build_fallback_rows_from_master()

    if not rows:
        print("[WARN] 적재할 데이터가 없어 마스터 명부 폴백을 재시도합니다.")
        rows = build_fallback_rows_from_master()

    conn = sqlite3.connect(DB_PATH)
    try:
        ensure_tables(conn)
        new_course_ids = upsert_courses(conn, rows)
        ensure_prices(conn, new_course_ids)

        total_courses = conn.execute("SELECT COUNT(*) FROM golf_course").fetchone()[0]
        print(f"[DONE] 전체 골프장 수: {total_courses}")
    finally:
        conn.close()


if __name__ == "__main__":
    main()
