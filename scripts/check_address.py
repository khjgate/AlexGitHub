"""CSV 소재지 형식 확인용 스크립트"""
import csv
with open("data/vworld_golf_20221231_fixed.csv", encoding="utf-8-sig") as f:
    rows = list(csv.DictReader(f))

print(f"총 {len(rows)}건")
print("\n[소재지 샘플 30건]")
for r in rows[:30]:
    print(f"  지역={repr(r.get('지역',''))} | 소재지={repr(r.get('소재지',''))}")
