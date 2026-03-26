"""
기존 DB에 저장된 골프장 이름을 기준으로 course_type을 재분류한다.
OSM 재수집 없이 즉시 적용 가능.
"""
import csv
import os
import re
import sqlite3
from pathlib import Path

# GolfSpotKorea 루트 (이전 위치: scripts/, DB와 data/는 루트에 위치)
BASE_DIR = str(Path(__file__).resolve().parent.parent)
DB_PATH = os.path.join(BASE_DIR, "golfspot.db")
OFFICIAL_REGISTRY_PATH = os.path.join(BASE_DIR, "data", "official_course_registry.csv")
UNKNOWN_TYPE = "미확인"

# ─── 스크린골프 연습장 키워드 ───────────────────────────────────────────────
SCREEN_KEYWORDS = [
    "스크린",          # 스크린골프, 스크린골프연습장 등 통합 포괄
    "골프존",          # 골프존, 골프존파크, 골프존스크린 등 브랜드
    "golfzon",
    "gdr",             # GDR 아카데미 (스크린 시뮬레이터 브랜드)
    "qed",             # QED 골프아카데미 (스크린 기반)
    "프렌즈",          # 프렌즈스크린 브랜드
    "friends screen",
    "sg골프",
    "sg ",
    "카카오vx",
    "kakao vx",
]

# ─── 인도어 연습장 키워드 ──────────────────────────────────────────────────
INDOOR_KEYWORDS = [
    "연습장",          # 골프 연습장, 스크린 연습장 등
    "driving range",
    "golf range",
    "골프아카데미",
    "아카데미",        # 레슨 아카데미
    "골프스쿨",
    "스쿨",            # 세리골프스쿨 등
    "크리닉",          # 에이스골프크리닉
    "클리닉",
    "clinic",
    "레슨",
    "골프랜드",
    "퍼팅",            # 퍼팅 연습장
    "putting",
    "골프클리닉",
]

# ─── 파3 코스 키워드 ──────────────────────────────────────────────────────
PAR3_KEYWORDS = [
    "파3",
    "par3",
    "par 3",
    "숏코스",
    "short course",
]

# ─── 퍼블릭 골프장 키워드 ─────────────────────────────────────────────────
PUBLIC_KEYWORDS = [
    "퍼블릭",
    "public",
]

# ─── 정식 골프장 판별 기준 키워드 ──────────────────────────────────────────
OFFICIAL_STRONG_KEYWORDS = ["18홀", "27홀", "36홀", "회원제", "컨트리클럽", "country club", "countryclub"]


def normalize_name_for_match(name: str) -> str:
    """명부 매칭용으로 이름을 정규화한다."""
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
    """공공/협회 정식 골프장 명부 CSV를 읽어 매칭 키 집합을 반환한다."""
    keys = set()
    if not os.path.exists(OFFICIAL_REGISTRY_PATH):
        print(f"[WARN] 정식 명부 파일이 없습니다: {OFFICIAL_REGISTRY_PATH}")
        return keys

    with open(OFFICIAL_REGISTRY_PATH, "r", encoding="utf-8-sig", newline="") as fp:
        reader = csv.DictReader(fp)
        for row in reader:
            name = str(row.get("name", "")).strip()
            if not name:
                continue
            key = normalize_name_for_match(name)
            if key:
                keys.add(key)

    print(f"[INFO] 정식 명부 키 로드: {len(keys)}개")
    return keys


def has_golf_identity(name: str) -> bool:
    """이름에 골프 시설 아이덴티티가 있는지 확인한다."""
    lowered = name.casefold()
    return any(token in lowered for token in ["golf", "골프", "cc", "gc", "club", "클럽", "컨트리클럽", "country club"])


def has_official_keyword(name: str) -> bool:
    """이름에 정식 골프장 강한 키워드가 있는지 확인한다."""
    lowered = name.casefold()
    compact = lowered.replace(" ", "")

    if any(kw in compact or kw in lowered for kw in OFFICIAL_STRONG_KEYWORDS):
        return True

    # cc/gc 약어는 단어 경계로 판별해 오탐을 줄인다.
    if re.search(r"(^|[^a-z0-9])(cc|gc)([^a-z0-9]|$)", lowered):
        return True

    return False


def infer_course_type(name: str, official_registry_keys: set) -> str:
    """이름 키워드 기반으로 골프장 유형을 판별한다."""
    lowered = name.casefold().replace(" ", "")  # 공백 제거 후 소문자 비교

    # 스크린골프 연습장 판별 (우선순위 1)
    for kw in SCREEN_KEYWORDS:
        kw_norm = kw.replace(" ", "")
        if kw_norm in lowered:
            return "스크린골프 연습장"

    # 파3 코스 판별 (우선순위 2)
    for kw in PAR3_KEYWORDS:
        if kw.replace(" ", "") in lowered:
            return "파3"

    # 인도어 연습장 판별 (우선순위 3)
    for kw in INDOOR_KEYWORDS:
        if kw.replace(" ", "") in lowered:
            return "인도우 연습장"

    # 퍼블릭 골프장 판별 (우선순위 4)
    for kw in PUBLIC_KEYWORDS:
        if kw.replace(" ", "") in lowered:
            return "퍼블릭"

    # 정식 골프장: 협회/공공 명부 매칭 또는 강한 키워드
    if normalize_name_for_match(name) in official_registry_keys:
        return "정식 골프장(18홀)"

    if has_official_keyword(name) and has_golf_identity(name):
        return "정식 골프장(18홀)"

    # 기본값은 미확인으로 둔다.
    return UNKNOWN_TYPE


def reclassify_all():
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    official_registry_keys = load_official_registry_names()

    rows = cursor.execute("SELECT id, name, course_type FROM golf_course").fetchall()
    print(f"총 {len(rows)}개 골프장 재분류 시작...")

    update_count = 0
    type_counter: dict = {}

    for row_id, name, old_type in rows:
        new_type = infer_course_type(name, official_registry_keys)
        type_counter[new_type] = type_counter.get(new_type, 0) + 1
        if new_type != old_type:
            cursor.execute(
                "UPDATE golf_course SET course_type=? WHERE id=?",
                (new_type, row_id),
            )
            update_count += 1

    conn.commit()
    conn.close()

    print(f"\n변경된 항목: {update_count}건")
    print("\n=== 재분류 후 유형별 집계 ===")
    for t, cnt in sorted(type_counter.items(), key=lambda x: -x[1]):
        print(f"  {t}: {cnt}개")

    print("\n=== 수도권 재분류 결과 ===")
    conn2 = sqlite3.connect(DB_PATH)
    rows2 = conn2.execute(
        "SELECT course_type, COUNT(*) FROM golf_course WHERE region_group='수도권' GROUP BY course_type ORDER BY COUNT(*) DESC"
    ).fetchall()
    for r in rows2:
        print(f"  {r[0]}: {r[1]}개")
    conn2.close()


if __name__ == "__main__":
    reclassify_all()
