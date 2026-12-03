"""List DB units matching a substring (default ep3/ep4) with their attempt counts."""
import sqlite3, sys
pat = sys.argv[1] if len(sys.argv) > 1 else "ep"
db = sqlite3.connect("kb/attempts.sqlite")
cols = [r[1] for r in db.execute("PRAGMA table_info(exp_dirs)")]
print("exp_dirs columns:", cols)
for row in db.execute("SELECT * FROM exp_dirs WHERE unit LIKE ?", (f"%{pat}%",)):
    print(row[:4])
n = db.execute("SELECT count(*) FROM attempts WHERE source_path LIKE ?", (f"%{pat}%",)).fetchone() \
    if "attempts" in [r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table'")] else None
print("attempt rows matching:", n)
