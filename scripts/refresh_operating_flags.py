import sqlite3
from pathlib import Path

# GolfSpotKorea 루트를 sys.path에 추가 (env_loader, operating_filter import)
_ROOT = Path(__file__).resolve().parent.parent
__import__('sys').path.insert(0, str(_ROOT))

from env_loader import load_project_env
from operating_filter import is_actually_operating

load_project_env()

DB_PATH = str(_ROOT / "golfspot.db")


def main() -> None:
    """기존 DB 전체에 운영중 여부 플래그를 다시 계산한다."""
    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()

    table_info = cur.execute("PRAGMA table_info(golf_course)").fetchall()
    columns = {row[1] for row in table_info}
    if "is_operating" not in columns:
        cur.execute("ALTER TABLE golf_course ADD COLUMN is_operating INTEGER")

    rows = cur.execute(
        "SELECT id, name, address, source_note FROM golf_course ORDER BY id"
    ).fetchall()

    operating_count = 0
    not_operating_count = 0

    for row_id, name, address, source_note in rows:
        value = 1 if is_actually_operating(name, address=address, source_note=source_note) else 0
        cur.execute("UPDATE golf_course SET is_operating = ? WHERE id = ?", (value, row_id))
        if value:
            operating_count += 1
        else:
            not_operating_count += 1

    conn.commit()
    conn.close()

    print(f"[DONE] 운영중: {operating_count}건")
    print(f"[DONE] 비운영/제외: {not_operating_count}건")


if __name__ == "__main__":
    main()
