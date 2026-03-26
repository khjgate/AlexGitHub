import sqlite3
from pathlib import Path

# GolfSpotKorea 루트 (DB가 루트에 위치)
_ROOT = Path(__file__).resolve().parent.parent

conn = sqlite3.connect(str(_ROOT / "golfspot.db"))
cur = conn.cursor()

print("[SUMMARY] total")
print(cur.execute("SELECT COUNT(*) FROM golf_course").fetchone()[0])

print("[SUMMARY] source")
for row in cur.execute("SELECT data_source, COUNT(*) FROM golf_course GROUP BY data_source ORDER BY COUNT(*) DESC"):
    print(row)

print("[SUMMARY] types")
for row in cur.execute("SELECT course_type, COUNT(*) FROM golf_course GROUP BY course_type ORDER BY COUNT(*) DESC"):
    print(row)

conn.close()
