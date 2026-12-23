import os
import sqlite3
import re
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
db_path = BASE_DIR / "visiontrace.db"

print(f"Opening database: {db_path}")
conn = sqlite3.connect(str(db_path))
cur = conn.cursor()

target_prefix = str(BASE_DIR).replace("\\", "/")

cur.execute("SELECT name FROM sqlite_master WHERE type='table'")
tables = [r[0] for r in cur.fetchall()]

total_updated = 0
for table in tables:
    cur.execute(f"PRAGMA table_info({table})")
    cols = [c[1] for c in cur.fetchall()]
    for col in cols:
        try:
            cur.execute(f"SELECT rowid, {col} FROM {table} WHERE {col} LIKE '%Vision Trace%'")
            rows = cur.fetchall()
            for rowid, val in rows:
                if isinstance(val, str):
                    new_val = re.sub(r'[a-zA-Z]:[\\/][Vv]ision\s*[Tt]race[\\/][Cc]ode', target_prefix, val, flags=re.IGNORECASE)
                    new_val = re.sub(r'[a-zA-Z]:\\\\+[Vv]ision\s*[Tt]race\\\\+[Cc]ode', target_prefix.replace("/", "\\\\"), new_val, flags=re.IGNORECASE)
                    if new_val != val:
                        cur.execute(f"UPDATE {table} SET {col} = ? WHERE rowid = ?", (new_val, rowid))
                        total_updated += 1
        except Exception as e:
            print(f"Error on {table}.{col}: {e}")

conn.commit()
conn.close()
print(f"Successfully updated {total_updated} paths to {target_prefix}")
