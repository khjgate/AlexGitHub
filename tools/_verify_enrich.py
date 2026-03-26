import sqlite3
from pathlib import Path

# GolfSpotKorea 루트 (이전 위치: tools/)
_ROOT = Path(__file__).resolve().parent.parent

conn = sqlite3.connect(str(_ROOT / "golfspot.db"))
cur = conn.cursor()

lines = []
lines.append("전체 유형별")
for row in cur.execute("SELECT course_type, COUNT(*) FROM golf_course GROUP BY course_type ORDER BY COUNT(*) DESC"):
    lines.append(str(row))

lines.append("\n주소 정보 없음")
lines.append(str(cur.execute("SELECT COUNT(*) FROM golf_course WHERE address='주소 정보 없음'").fetchone()[0]))

lines.append("\nNaver검증 태그 건수")
lines.append(str(cur.execute("SELECT COUNT(*) FROM golf_course WHERE source_note LIKE '%Naver검증(%'").fetchone()[0]))

with open("_verify_enrich_result.txt", "w", encoding="utf-8") as f:
    f.write("\n".join(lines))

conn.close()
