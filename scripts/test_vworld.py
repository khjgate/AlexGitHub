"""Vworld 주소 지오코딩 API 테스트 스크립트"""
import sys
from pathlib import Path
_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(_ROOT))

import requests

from env_loader import get_env_value, load_project_env
load_project_env()

key = get_env_value("VWORLD_API_KEY")
print("VWORLD KEY:", key)

# 테스트 주소 목록 (도로명/지번 혼합)
test_cases = [
    ("경기도 양평군 지평면 곤양리길 36", "ROAD"),
    ("경기도 여주시 점동면 덕평리 산144-1", "PARCEL"),
    ("전라남도 완도군 소안면 이봉리 산48", "PARCEL"),
    ("경상북도 의성군 봉양면 농공마전길 125-78", "ROAD"),
]

for addr, addr_type in test_cases:
    try:
        r = requests.get(
            "https://api.vworld.kr/req/address",
            params={
                "service": "address",
                "request": "getCoord",
                "key": key,
                "address": addr,
                "type": addr_type,
                "format": "json",
            },
            timeout=10,
        )
        data = r.json()
        status = data.get("response", {}).get("status", "UNKNOWN")
        if status == "OK":
            point = data["response"]["result"]["point"]
            print(f"✅ [{addr_type}] {addr[:30]}... → ({point['y']}, {point['x']})")
        else:
            print(f"❌ [{addr_type}] {addr[:30]}... → {status} / {data}")
    except Exception as e:
        print(f"💥 {addr[:30]}... → {e}")
