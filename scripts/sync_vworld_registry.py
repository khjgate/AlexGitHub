import csv
import os
import re
from typing import Dict, List, Set

import requests

# GolfSpotKorea 루트를 sys.path에 추가 (env_loader import)
_ROOT = __import__('pathlib').Path(__file__).resolve().parent.parent
__import__('sys').path.insert(0, str(_ROOT))

from env_loader import get_env_value, load_project_env, warn_placeholder_env

load_project_env()
warn_placeholder_env(["VWORLD_API_KEY", "DATA_GO_KR_SERVICE_KEY"])

BASE_DIR = str(_ROOT)   # GolfSpotKorea 루트 (이전: scripts/ 폴더)
REGISTRY_PATH = os.path.join(BASE_DIR, "data", "official_course_registry.csv")
VWORLD_URL = "https://api.vworld.kr/req/data"
DATA_NAME = "LT_P_SGISGOLF"
KOREA_BBOX = "BOX(124.0,33.0,132.0,39.5)"


def normalize_name(name: str) -> str:
    """이름 비교용 정규화 키를 만든다."""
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


def get_vworld_config() -> Dict[str, str]:
    """VWorld API 호출에 필요한 설정을 읽는다."""
    api_key = get_env_value("VWORLD_API_KEY") or get_env_value("DATA_GO_KR_SERVICE_KEY")
    domain = get_env_value("VWORLD_DOMAIN")
    if not api_key:
        raise RuntimeError("VWORLD_API_KEY 또는 DATA_GO_KR_SERVICE_KEY 환경변수가 필요합니다.")
    return {"key": api_key, "domain": domain}


def fetch_vworld_page(config: Dict[str, str], page: int, size: int = 1000) -> Dict:
    """VWorld 골프장현황도 데이터를 페이지 단위로 조회한다."""
    params = {
        "service": "data",
        "version": "2.0",
        "request": "GetFeature",
        "format": "json",
        "errorFormat": "json",
        "data": DATA_NAME,
        "geomFilter": KOREA_BBOX,
        "geometry": "false",
        "attribute": "true",
        "columns": "golf_name",
        "size": size,
        "page": page,
        "crs": "EPSG:4326",
        "key": config["key"],
    }
    if config.get("domain"):
        params["domain"] = config["domain"]

    try:
        response = requests.get(VWORLD_URL, params=params, timeout=20)
    except requests.exceptions.SSLError as exc:
        raise RuntimeError(f"VWorld SSL 검증 실패: {exc}") from exc
    response.raise_for_status()
    payload = response.json()
    if payload.get("status") not in {None, "OK"}:
        raise RuntimeError(f"VWorld API 오류: {payload}")
    return payload


def extract_names(payload: Dict) -> List[str]:
    """응답에서 golf_name 목록을 추출한다."""
    result = payload.get("response", {}).get("result") or payload.get("result") or {}
    features = result.get("featureCollection", {}).get("features") or result.get("features") or []

    names: List[str] = []
    for feature in features:
        props = feature.get("properties", {}) if isinstance(feature, dict) else {}
        name = str(props.get("golf_name", "")).strip()
        if name:
            names.append(name)
    return names


def load_existing_rows() -> List[Dict[str, str]]:
    """기존 명부 CSV를 읽는다."""
    if not os.path.exists(REGISTRY_PATH):
        return []

    with open(REGISTRY_PATH, "r", encoding="utf-8-sig", newline="") as fp:
        return list(csv.DictReader(fp))


def merge_registry(existing_rows: List[Dict[str, str]], fetched_names: List[str]) -> List[Dict[str, str]]:
    """기존 수기 명부와 VWorld 수집명을 합친다."""
    merged: List[Dict[str, str]] = []
    seen: Set[str] = set()

    for row in existing_rows:
        key = normalize_name(row.get("name", ""))
        if not key or key in seen:
            continue
        seen.add(key)
        merged.append(row)

    for name in fetched_names:
        key = normalize_name(name)
        if not key or key in seen:
            continue
        seen.add(key)
        merged.append(
            {
                "name": name,
                "registry": "국토교통부 골프장현황도(VWorld)",
                "source_url": "https://www.data.go.kr/data/15015052/openapi.do",
                "note": "정부 골프장현황도 API 동기화",
            }
        )

    merged.sort(key=lambda row: row.get("name", ""))
    return merged


def write_registry(rows: List[Dict[str, str]]) -> None:
    """통합 명부 CSV를 저장한다."""
    os.makedirs(os.path.dirname(REGISTRY_PATH), exist_ok=True)
    with open(REGISTRY_PATH, "w", encoding="utf-8", newline="") as fp:
        writer = csv.DictWriter(fp, fieldnames=["name", "registry", "source_url", "note"])
        writer.writeheader()
        writer.writerows(rows)


def sync_registry() -> None:
    """VWorld 골프장현황도 API를 정식 골프장 명부 CSV에 반영한다."""
    config = get_vworld_config()
    all_names: List[str] = []
    page = 1
    size = 1000

    while True:
        try:
            payload = fetch_vworld_page(config, page=page, size=size)
        except Exception as exc:
            print(f"[WARN] VWorld API 호출 실패(page={page}): {exc}")
            print("[WARN] 기존 명부를 유지하고 동기화를 계속 진행합니다.")
            break

        names = extract_names(payload)
        if not names:
            break

        all_names.extend(names)
        print(f"[INFO] VWorld 수집 페이지 {page}: {len(names)}건")

        record = payload.get("response", {}).get("record") or payload.get("record") or {}
        total = int(record.get("total", len(all_names)) or len(all_names))
        if len(all_names) >= total or len(names) < size:
            break
        page += 1

    unique_names = sorted({name.strip() for name in all_names if str(name).strip()})
    print(f"[INFO] VWorld 고유 골프장명: {len(unique_names)}건")
    if not unique_names:
        print("[WARN] VWorld 신규 이름이 없어 기존 명부 기반으로 유지합니다.")

    existing_rows = load_existing_rows()
    merged_rows = merge_registry(existing_rows, unique_names)
    write_registry(merged_rows)
    print(f"[DONE] 명부 CSV 저장 완료: {len(merged_rows)}건")


if __name__ == "__main__":
    sync_registry()
