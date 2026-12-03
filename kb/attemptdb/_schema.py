"""Print every table in the intel DB with row count and columns."""
import sqlite3
db = sqlite3.connect("kb/attempts.sqlite")
for (name,) in db.execute("SELECT name FROM sqlite_master WHERE type IN ('table','view') ORDER BY name"):
    try:
        n = db.execute(f"SELECT count(*) FROM [{name}]").fetchone()[0]
    except Exception as e:
        n = repr(e)
    cols = [c[1] for c in db.execute(f"PRAGMA table_info([{name}])")]
    print(f"{name} ({n}): {', '.join(cols)}")
