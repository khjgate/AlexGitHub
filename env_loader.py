import os
from pathlib import Path
from typing import Iterable

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent
DEFAULT_ENV_PATH = BASE_DIR / ".env"
PLACEHOLDER_PREFIXES = ("your_", "example_", "sample_")
PLACEHOLDER_VALUES = {"", "changeme", "replace_me", "placeholder", "your_key_here"}


def load_project_env() -> None:
    """프로젝트 루트의 .env 파일을 자동 로드한다."""
    env_path = os.getenv("GOLFSPOT_ENV_PATH", "").strip()
    if env_path:
        load_dotenv(env_path, override=False)
        return

    if DEFAULT_ENV_PATH.exists():
        load_dotenv(DEFAULT_ENV_PATH, override=False)


def is_placeholder_env_value(value: str) -> bool:
    """예시/플레이스홀더 환경변수 값인지 판별한다."""
    normalized = str(value or "").strip().lower()
    if normalized in PLACEHOLDER_VALUES:
        return True
    if normalized.startswith(PLACEHOLDER_PREFIXES):
        return True
    return "example" in normalized or "placeholder" in normalized


def get_env_value(name: str, default: str = "") -> str:
    """플레이스홀더가 아닌 실제 환경변수 값만 반환한다."""
    value = str(os.getenv(name, default) or "").strip()
    if is_placeholder_env_value(value):
        return ""
    return value


def warn_placeholder_env(names: Iterable[str]) -> None:
    """예시값 상태의 환경변수를 콘솔에 경고한다."""
    warned = []
    for name in names:
        raw = str(os.getenv(name, "") or "").strip()
        if raw and is_placeholder_env_value(raw):
            warned.append(name)

    if warned:
        print(f"[WARN] 아래 환경변수가 예시값 상태입니다: {', '.join(warned)}")


def setup_ssl_verification() -> None:
    """
    TLS/SSL 검증 설정을 초기화한다.
    
    - REQUESTS_CA_BUNDLE: Python requests 라이브러리 CA 경로
    - CURL_CA_BUNDLE: curl 커맨드라인 도구 CA 경로
    - NODE_EXTRA_CA_CERTS: OpenSSL CA 인증서 경로
    
    이 설정은 사내 CA 인증서를 신뢰해야 하는 운영 환경에서 사용된다.
    미지정 시 시스템 기본 CA 번들(certifi)을 사용한다.
    """
    ca_bundle_path = get_env_value("REQUESTS_CA_BUNDLE")
    if ca_bundle_path:
        os.environ["REQUESTS_CA_BUNDLE"] = ca_bundle_path
        print(f"[INFO] REQUESTS_CA_BUNDLE 설정: {ca_bundle_path}")
    
    curl_ca_bundle = get_env_value("CURL_CA_BUNDLE")
    if curl_ca_bundle:
        os.environ["CURL_CA_BUNDLE"] = curl_ca_bundle
        print(f"[INFO] CURL_CA_BUNDLE 설정: {curl_ca_bundle}")
    
    node_ca_certs = get_env_value("NODE_EXTRA_CA_CERTS")
    if node_ca_certs:
        os.environ["NODE_EXTRA_CA_CERTS"] = node_ca_certs
        print(f"[INFO] NODE_EXTRA_CA_CERTS 설정: {node_ca_certs}")
    
    # SSL 검증 비활성화는 보안상 권장하지 않으므로 대안으로 CA 경로 설정을 권장한다.
    disable_ssl = get_env_value("DISABLE_SSL_VERIFICATION", "").lower() in ("true", "1", "yes")
    if disable_ssl:
        print("[WARN] SSL 검증이 비활성화되었습니다. 개발 환경에서만 사용하세요.")
