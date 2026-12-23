import sqlite3
import json
import re
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
db_path = BASE_DIR / "visiontrace.db"

conn = sqlite3.connect(str(db_path))
cur = conn.cursor()

cur.execute("SELECT rowid, details_json FROM activity_events WHERE details_json IS NOT NULL")
rows = cur.fetchall()

fixed = 0
for rowid, val in rows:
    try:
        json.loads(val)
    except Exception:
        # Normalize Windows backslashes in paths to forward slashes
        clean = re.sub(r'[a-zA-Z]:(?:\\\\|[\\/])[^"]+', lambda m: m.group(0).replace('\\\\', '/').replace('\\', '/'), val)
        try:
            json.loads(clean)
            cur.execute("UPDATE activity_events SET details_json = ? WHERE rowid = ?", (clean, rowid))
            fixed += 1
        except Exception as err:
            print(f"Row {rowid} failed after fix: {err}")

conn.commit()
conn.close()
print(f"Successfully fixed {fixed} activity_events.details_json records!")
