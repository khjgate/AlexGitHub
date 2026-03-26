import subprocess
import sys
from pathlib import Path
import os

# GolfSpotKorea 루트를 sys.path에 추가 (env_loader 등 루트 공통 모듈 import)
_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(_ROOT))

from env_loader import get_env_value, load_project_env, warn_placeholder_env

load_project_env()
warn_placeholder_env([
    "NAVER_SEARCH_CLIENT_ID",
    "NAVER_SEARCH_CLIENT_SECRET",
    "NAVER_MAP_CLIENT_ID",
    "VWORLD_API_KEY",
    "DATA_GO_KR_SERVICE_KEY",
])

SCRIPTS_DIR = Path(__file__).resolve().parent        # scripts/
ROOT_DIR   = SCRIPTS_DIR.parent                     # GolfSpotKorea 루트
PYTHON = sys.executable
DB_PATH = ROOT_DIR / "golfspot.db"


def should_run_naver_enrich() -> bool:
    """네이버 보강 단계 실행 여부를 환경변수로 결정한다."""
    raw = str(get_env_value("RUN_NAVER_ENRICH") or "").strip().lower()
    return raw in {"1", "true", "y", "yes", "on"}


def reset_database() -> None:
    """수집 DB 파일을 초기화한다."""
    print("\n=== 수집 DB 초기화 ===")
    if DB_PATH.exists():
        os.remove(DB_PATH)
        print(f"[DONE] DB 삭제 완료: {DB_PATH.name}")
    else:
        print(f"[INFO] 초기화할 DB가 없습니다: {DB_PATH.name}")  # 기존 DB 없음 안내


def run_step(title: str, script_name: str) -> None:
    """단계별 스크립트를 순서대로 실행한다."""
    print(f"\n=== {title} ===")
    # cwd=ROOT_DIR: 각 스크립트가 루트 기준 상대경로를 올바르게 참조
    subprocess.run([PYTHON, SCRIPTS_DIR / script_name], cwd=ROOT_DIR, check=True)


def main() -> None:
    """
    전체 데이터 파이프라인을 순차 실행한다.

    실행 순서:
      1. DB 초기화
      2. [선택] VWorld 정부 명부 동기화 (API 키 있을 때)
      3. data/ 폴더 마스터 CSV 적재 (525건 전체 - 좌표는 네이버 API 보강)
      4. [선택] 네이버 로컬 검색 보강 (API 키 있을 때 - 기존 레코드 좌표/평점 갱신)
      5. 최종 요약 출력
    """
    reset_database()

    if get_env_value("VWORLD_API_KEY") or get_env_value("DATA_GO_KR_SERVICE_KEY"):
        run_step("정부 골프장 명부 동기화", "sync_vworld_registry.py")
    else:
        print("\n=== 정부 골프장 명부 동기화 건너뜀 ===")
        print("VWORLD_API_KEY 또는 DATA_GO_KR_SERVICE_KEY가 없어 건너뜁니다.")

    # data/ 폴더 마스터 CSV 전체 적재 (항상 실행)
    run_step("마스터 CSV 적재 (data/ 폴더 → DB 전체 반영)", "load_master_csv.py")

    if should_run_naver_enrich() and get_env_value("NAVER_SEARCH_CLIENT_ID") and get_env_value("NAVER_SEARCH_CLIENT_SECRET"):
        run_step("네이버 로컬 검색 보강 (좌표/평점 갱신)", "collect_naver_local_golf_courses.py")
    else:
        print("\n=== 네이버 로컬 보강 건너뜀 ===")
        print("기본값은 비활성입니다. 실행하려면 RUN_NAVER_ENRICH=1 과 NAVER API 키를 함께 설정하세요.")

    print("\n=== OSM 수집 미반영 ===")
    print("요청 사항에 따라 OSM Overpass 수집 단계는 실행하지 않습니다.")

    run_step("최종 요약", "_pipeline_summary.py")


if __name__ == "__main__":
    main()
