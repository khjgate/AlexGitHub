import json
from pathlib import Path
import sys

# GolfSpotKorea 루트 및 scripts/ 폴더를 sys.path에 추가
_ROOT = Path(__file__).resolve().parent.parent
_SCRIPTS = _ROOT / "scripts"
sys.path.insert(0, str(_ROOT))
sys.path.insert(0, str(_SCRIPTS))

from env_loader import load_project_env
from sync_vworld_registry import fetch_vworld_page, get_vworld_config

load_project_env()
config = get_vworld_config()
payload = fetch_vworld_page(config, page=1, size=10)

print("top_keys:", list(payload.keys()))
print("status:", payload.get("status"))
print("response.status:", (payload.get("response") or {}).get("status"))
print("response.record:", (payload.get("response") or {}).get("record"))
print("result_keys:", list(((payload.get("response") or {}).get("result") or {}).keys()))
print(json.dumps(payload, ensure_ascii=False)[:2000])
