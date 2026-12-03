"""Test append mode on a COPY of kb/attempts.sqlite.
1. no-change append: expect 0 units, unchanged counts.
2. forced re-ingest of one unit: per-experiment counts in every attempt-scoped table must equal the original.
usage: python kb/attemptdb/_test_append.py <unit to force>"""
import shutil, sqlite3, subprocess, sys, time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SRC = ROOT / "kb" / "attempts.sqlite"
COPY = ROOT / "kb" / "_append_test.sqlite"
unit = sys.argv[1]

d = sqlite3.connect(SRC)
d.execute("DELETE FROM exp_dirs WHERE unit LIKE 'Outputs/_attemptdb_backup%'")
d.commit()
d.close()


def counts(path):
    db = sqlite3.connect(path)
    q = {
        "attempts": "SELECT exp, COUNT(*), SUM(dup_of IS NULL), SUM(COALESCE(verified, resolved)) FROM attempts GROUP BY exp",
        "traces": "SELECT a.exp, COUNT(*), SUM(t.n_steps), SUM(t.n_tool_calls) FROM traces t JOIN attempts a ON a.id = t.attempt_id GROUP BY a.exp",
        "tool_calls": "SELECT a.exp, COUNT(*), 0, 0 FROM tool_calls c JOIN traces t ON t.trace_id = c.trace_id JOIN attempts a ON a.id = t.attempt_id GROUP BY a.exp",
        "features": "SELECT a.exp, COUNT(*), SUM(f.first_edit_gold), SUM(f.n_calls) FROM attempt_features f JOIN attempts a ON a.id = f.attempt_id GROUP BY a.exp",
        "log_events": "SELECT a.exp, COUNT(*), 0, 0 FROM log_events e JOIN attempts a ON a.id = e.attempt_id GROUP BY a.exp",
        "server_load": "SELECT a.exp, COUNT(*), 0, 0 FROM attempt_server_load l JOIN attempts a ON a.id = l.attempt_id GROUP BY a.exp",
    }
    out = {k: {r[0]: r[1:] for r in db.execute(v)} for k, v in q.items()}
    out["totals"] = {t: db.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0] for t in
                     ("attempts", "traces", "steps", "tool_calls", "attempt_features", "log_events", "vllm_servers",
                      "vllm_metrics", "documents", "bundles", "experiments", "log_sections", "arm_catalog")}
    out["unique"] = db.execute("SELECT SUM(dup_of IS NULL) FROM attempts").fetchone()[0]
    db.close()
    return out


def diff(a, b, label):
    bad = 0
    for k in a:
        if a[k] != b[k]:
            if isinstance(a[k], dict):
                keys = sorted(set(a[k]) | set(b[k]), key=str)
                dd = [(x, a[k].get(x), b[k].get(x)) for x in keys if a[k].get(x) != b[k].get(x)]
                print(f"  {label} DIFF {k}: {dd[:6]}")
            else:
                print(f"  {label} DIFF {k}: {a[k]} vs {b[k]}")
            bad += 1
    print(f"{label}: {'IDENTICAL' if not bad else f'{bad} differing groups'}")
    return bad


ref = counts(SRC)
for test, extra in (("no-change append", []), (f"forced re-ingest of {unit}", ["--force", unit])):
    shutil.copy(SRC, COPY)
    t0 = time.time()
    p = subprocess.run([sys.executable, str(ROOT / "kb/attemptdb/append.py"), "--db", str(COPY)] + extra,
                       capture_output=True, text=True)
    print(f"== {test} ({time.time() - t0:.0f}s)\n{p.stdout[-1200:]}{p.stderr[-2000:]}")
    diff(ref, counts(COPY), test)
COPY.unlink(missing_ok=True)
for s in ("-wal", "-shm"):
    Path(str(COPY) + s).unlink(missing_ok=True)
