import sqlite3
from pathlib import Path

# GolfSpotKorea 루트 (이전 위치: tools/)
_ROOT = Path(__file__).resolve().parent.parent

conn = sqlite3.connect(str(_ROOT / "golfspot.db"))

# 수도권 유형별 개수 확인
print("=== 수도권 유형별 ===")
rows = conn.execute(
    "SELECT course_type, COUNT(*) FROM golf_course WHERE region_group='수도권' GROUP BY course_type ORDER BY COUNT(*) DESC"
).fetchall()
for r in rows:
    print(r)

print()
print("=== 수도권 정식 골프장으로 분류된 샘플 30개 (이름+주소) ===")
rows = conn.execute(
    "SELECT name, city, address FROM golf_course WHERE region_group='수도권' AND course_type='정식 골프장(18홀)' LIMIT 30"
).fetchall()
for r in rows:
    print(r)

print()
print("=== OSM tags 확인용: name에 연습장/아카데미/스크린 포함인데 정식 분류된 것 ===")
rows = conn.execute(
    """SELECT name, city, course_type FROM golf_course
       WHERE region_group='수도권'
       AND (name LIKE '%연습%' OR name LIKE '%아카데미%' OR name LIKE '%스크린%' OR name LIKE '%practice%')
       ORDER BY course_type"""
).fetchall()
for r in rows:
    print(r)

conn.close()
