import os
import re
import sqlite3
import time
from difflib import SequenceMatcher
from typing import Dict, List, Optional, Tuple

import requests

# GolfSpotKorea 루트를 sys.path에 추가 (env_loader, operating_filter import)
_ROOT = __import__('pathlib').Path(__file__).resolve().parent.parent
__import__('sys').path.insert(0, str(_ROOT))

from env_loader import get_env_value, load_project_env, warn_placeholder_env
from operating_filter import is_actually_operating

load_project_env()
warn_placeholder_env(["NAVER_SEARCH_CLIENT_ID", "NAVER_SEARCH_CLIENT_SECRET"])

BASE_DIR = str(_ROOT)   # GolfSpotKorea 루트 (이전: scripts/ 폴더)
DB_PATH = os.path.join(BASE_DIR, "golfspot.db")
NAVER_LOCAL_URL = "https://openapi.naver.com/v1/search/local.json"
DEFAULT_SCOPE = "수도권"
DEFAULT_LIMIT = 200
PARK_GOLF_KEYWORDS = ["파크골프", "파크 골프", "park golf", "parkgolf", "park-golf"]


def normalize_name(text: str) -> str:
    """이름 유사도 비교를 위해 노이즈를 제거한다."""
    value = str(text or "").casefold().strip()
    value = re.sub(r"<[^>]+>", "", value)
    value = re.sub(r"\([^)]*\)", "", value)
    value = re.sub(r"\[[^\]]*\]", "", value)
    value = value.replace("컨트리클럽", "cc")
    value = value.replace("country club", "cc")
    value = value.replace("countryclub", "cc")
    value = value.replace("골프클럽", "gc")
    value = value.replace("golf club", "gc")
    value = re.sub(r"[^0-9a-z가-힣]", "", value)
    return value


def strip_html(text: str) -> str:
    """네이버 API 응답의 HTML 태그를 제거한다."""
    return re.sub(r"<[^>]+>", "", text or "").strip()


def classify_by_naver(name: str, category: str) -> str:
    """네이버 이름/카테고리 정보를 이용해 유형을 보정한다."""
    lowered_name = name.casefold().replace(" ", "")
    lowered_category = (category or "").casefold().replace(" ", "")

    if any(token.replace(" ", "") in (lowered_name + lowered_category) for token in PARK_GOLF_KEYWORDS):
        return "제외대상"

    # 연습장/스크린은 강하게 우선한다.
    if any(token in lowered_name or token in lowered_category for token in ["스크린", "gdr", "qed", "골프존", "golfzon", "프렌즈"]):
        return "스크린골프 연습장"

    if any(token in lowered_name or token in lowered_category for token in ["파3", "par3", "par 3", "숏코스"]):
        return "파3"

    if any(token in lowered_name or token in lowered_category for token in ["연습장", "아카데미", "레슨", "drivingrange", "golfrange", "퍼팅"]):
        return "인도우 연습장"

    if any(token in lowered_name or token in lowered_category for token in ["퍼블릭", "public"]):
        return "퍼블릭"

    # 네이버 카테고리가 골프장으로 명시된 경우 정식으로 승격한다.
    if "골프장" in lowered_category:
        return "정식 골프장(18홀)"

    return "미확인"


def search_naver_best(headers: Dict[str, str], query: str, course_name: str, city: str) -> Optional[Dict]:
    """네이버 로컬 검색에서 가장 유사한 후보 1건을 선택한다."""
    params = {
        "query": query,
        "display": 5,
        "start": 1,
        "sort": "random",
    }
    try:
        response = requests.get(NAVER_LOCAL_URL, headers=headers, params=params, timeout=6)
    except Exception:
        return None

    if response.status_code != 200:
        return None

    items: List[Dict] = response.json().get("items", [])
    if not items:
        return None

    target_name = normalize_name(course_name)
    best = None
    best_score = 0.0

    for item in items:
        name = strip_html(item.get("title", ""))
        candidate_name = normalize_name(name)
        name_score = SequenceMatcher(None, target_name, candidate_name).ratio()

        address = (item.get("roadAddress") or item.get("address") or "").strip()
        city_bonus = 0.05 if city and city in address else 0.0

        # 네이버 카테고리에 골프 정보가 있으면 가점을 준다.
        category = str(item.get("category", ""))
        category_bonus = 0.05 if ("골프" in category or "golf" in category.casefold()) else 0.0

        score = name_score + city_bonus + category_bonus
        if score > best_score:
            best_score = score
            best = item

    # 이름 유사도가 너무 낮으면 오매칭으로 보고 사용하지 않는다.
    if best is None or best_score < 0.60:
        return None

    best["_match_score"] = round(best_score, 3)
    return best


def update_consistency() -> None:
    """미확인/주소미상 데이터에 네이버 로컬 정보를 보강한다."""
    client_id = get_env_value("NAVER_SEARCH_CLIENT_ID")
    client_secret = get_env_value("NAVER_SEARCH_CLIENT_SECRET")
    if not client_id or not client_secret:
        raise RuntimeError("NAVER_SEARCH_CLIENT_ID / NAVER_SEARCH_CLIENT_SECRET 환경변수가 필요합니다.")

    headers = {
        "X-Naver-Client-Id": client_id,
        "X-Naver-Client-Secret": client_secret,
    }

    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()

    scope = os.getenv("NAVER_ENRICH_SCOPE", DEFAULT_SCOPE).strip()
    try:
        limit = int(os.getenv("NAVER_ENRICH_LIMIT", str(DEFAULT_LIMIT)).strip())
    except Exception:
        limit = DEFAULT_LIMIT

    # 미확인 또는 주소 미상 레코드를 우선 보정한다.
    if scope:
        targets: List[Tuple] = cur.execute(
            """
            SELECT id, name, city, region, address, course_type, source_note
            FROM golf_course
            WHERE (course_type = '미확인' OR address = '주소 정보 없음')
              AND region_group = ?
            ORDER BY id
            LIMIT ?
            """,
            (scope, limit),
        ).fetchall()
    else:
        targets = cur.execute(
            """
            SELECT id, name, city, region, address, course_type, source_note
            FROM golf_course
            WHERE course_type = '미확인' OR address = '주소 정보 없음'
            ORDER BY id
            LIMIT ?
            """,
            (limit,),
        ).fetchall()

    print(f"[INFO] 네이버 정합성 보정 대상: {len(targets)}개 (scope={scope or '전체'}, limit={limit})")

    matched = 0
    type_changed = 0
    addr_filled = 0
    source_updated = 0

    for idx, (row_id, name, city, region, old_address, old_type, old_source_note) in enumerate(targets, start=1):
        primary_query = f"{name} {region}".strip()
        best = search_naver_best(headers, primary_query, name, city)
        if not best:
            # 지역 토큰이 오히려 검색을 좁혀 누락되는 경우를 대비해 이름 단독 재시도
            best = search_naver_best(headers, name, name, city)

        if not best:
            if idx % 25 == 0:
                print(f"[INFO] 진행률: {idx}/{len(targets)}")
            time.sleep(0.08)
            continue

        matched += 1
        naver_name = strip_html(best.get("title", ""))
        naver_category = str(best.get("category", "")).strip()
        naver_address = (best.get("roadAddress") or best.get("address") or "").strip()
        naver_phone = (best.get("telephone") or "").strip()
        naver_link = (best.get("link") or "").strip()
        score = best.get("_match_score", 0)

        new_type = classify_by_naver(naver_name or name, naver_category)
        if new_type == "제외대상":
            # 파크골프는 대상에서 제거한다.
            cur.execute("DELETE FROM golf_course WHERE id = ?", (row_id,))
            continue

        final_is_operating = 1 if is_actually_operating(
            naver_name or name,
            address=naver_address or old_address,
            category=naver_category,
            source_note=old_source_note or "",
        ) else 0

        if old_type != new_type and new_type != "미확인":
            type_changed += 1

        final_type = old_type
        if old_type == "미확인" and new_type != "미확인":
            final_type = new_type

        final_address = old_address
        if old_address == "주소 정보 없음" and naver_address:
            final_address = naver_address
            addr_filled += 1

        final_source_note = str(old_source_note or "").strip()
        naver_tag = f"Naver검증(score={score}, category={naver_category})"
        if naver_tag not in final_source_note:
            final_source_note = (final_source_note + " | " + naver_tag).strip(" |")
            source_updated += 1

        cur.execute(
            """
            UPDATE golf_course
               SET course_type = ?,
                   is_operating = ?,
                   address = ?,
                   phone = CASE WHEN (phone IS NULL OR TRIM(phone) = '') THEN ? ELSE phone END,
                   website = CASE WHEN (website IS NULL OR TRIM(website) = '') THEN ? ELSE website END,
                   source_name = CASE WHEN source_name = 'OpenStreetMap Overpass' THEN 'OpenStreetMap + Naver Local' ELSE source_name END,
                   source_url = CASE WHEN source_url = 'https://overpass-api.de/api/interpreter' THEN 'https://openapi.naver.com/v1/search/local.json' ELSE source_url END,
                   source_note = ?
             WHERE id = ?
            """,
            (final_type, final_is_operating, final_address, naver_phone, naver_link, final_source_note, row_id),
        )

        if idx % 25 == 0:
            conn.commit()
            print(f"[INFO] 진행률: {idx}/{len(targets)}")

        time.sleep(0.08)

    conn.commit()

    remaining_unknown = cur.execute("SELECT COUNT(*) FROM golf_course WHERE course_type='미확인'").fetchone()[0]
    remaining_missing_addr = cur.execute("SELECT COUNT(*) FROM golf_course WHERE address='주소 정보 없음'").fetchone()[0]

    conn.close()

    print(f"[DONE] 네이버 매칭 성공: {matched}개")
    print(f"[DONE] 유형 보정: {type_changed}개")
    print(f"[DONE] 주소 보강: {addr_filled}개")
    print(f"[DONE] 출처노트 갱신: {source_updated}개")
    print(f"[DONE] 미확인 잔여: {remaining_unknown}개")
    print(f"[DONE] 주소 정보 없음 잔여: {remaining_missing_addr}개")


if __name__ == "__main__":
    update_consistency()
