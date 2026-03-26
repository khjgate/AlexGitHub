"""Vworld 주소 지오코딩 정밀 테스트"""
import sys
from pathlib import Path
_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(_ROOT))

import requests

from env_loader import get_env_value, load_project_env
load_project_env()

key = get_env_value("VWORLD_API_KEY")

# 지역 약어 → 전체 도/시명 매핑
REGION_FULL = {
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

# 테스트 케이스: (지역코드, 소재지)
test_cases = [
    ("경기", "고양시 덕양구 고양대로1643번길 164"),
    ("경기", "용인시 처인구 남사읍 전나무골길 2번길 94"),
    ("경북", "의성군 봉양면 농공마전길 125-78"),
    ("전남", "완도군 소안면 이봉리 산48"),
    ("제주", "제주시 한경면 조수리 2300"),
    ("강원", "평창군 대관령면 솔봉로 175"),
]

def geocode_vworld(region_code, address_raw):
    """Vworld API로 주소 지오코딩"""
    region_full = REGION_FULL.get(region_code, region_code)
    full_addr = f"{region_full} {address_raw}"
    
    # 도로명 먼저 시도
    for addr_type in ["ROAD", "PARCEL"]:
        try:
            r = requests.get(
                "https://api.vworld.kr/req/address",
                params={
                    "service": "address",
                    "request": "getCoord",
                    "key": key,
                    "address": full_addr,
                    "type": addr_type,
                    "format": "json",
                },
                timeout=10
            )
            data = r.json()
            if data.get("response", {}).get("status") == "OK":
                pt = data["response"]["result"]["point"]
                return float(pt["y"]), float(pt["x"]), addr_type, full_addr
        except Exception as e:
            print(f"  오류: {e}")
    return None, None, None, full_addr

for region, addr in test_cases:
    lat, lng, t, full = geocode_vworld(region, addr)
    if lat:
        print(f"✅ {full[:45]:<45} → ({lat:.6f}, {lng:.6f}) [{t}]")
    else:
        print(f"❌ {full[:45]:<45} → NOT_FOUND")
