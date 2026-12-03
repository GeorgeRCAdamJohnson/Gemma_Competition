"""One-off refactor so the build stages can run scoped (append mode). Full-build behaviour is unchanged:
- vfs.py: SCOPED flag (env ATTEMPTDB_SCOPED=1) -> deep_traces / deep_vllm skip their repo-wide (outside Outputs/) scans.
- crawl.py: loop body -> index_one(db, p) (reused by append for new/changed files).
- build.py: index_bundles(db, only=None) indexes all bundle roots, or only the given roots."""
from pathlib import Path

D = Path(__file__).parent


def sub(fn, old, new):
    p = D / fn
    s = p.read_text(encoding="utf-8")
    if s.count(old) != 1:
        raise SystemExit(f"{fn}: anchor count {s.count(old)}: {old[:80]!r}")
    p.write_text(s.replace(old, new, 1), encoding="utf-8")


sub("vfs.py", "import re\nimport tarfile\nfrom pathlib import Path\n",
    "import os\nimport re\nimport tarfile\nfrom pathlib import Path\n")
sub("vfs.py", "ROOT = Path(__file__).resolve().parents[2]\n",
    "ROOT = Path(__file__).resolve().parents[2]\n"
    "SCOPED = bool(os.environ.get(\"ATTEMPTDB_SCOPED\"))  # append mode: only the VFS roots, no repo-wide scans\n")

sub("deep_traces.py", "from vfs import ROOT, SKIP\n", "from vfs import ROOT, SKIP, SCOPED\n")
sub("deep_traces.py", """    outside = [p.relative_to(ROOT).as_posix() for p in ROOT.rglob("trace_*.json")
               if not SKIP.search(str(p)) and p.relative_to(ROOT).parts[0] != "Outputs"]""",
    """    outside = [] if SCOPED else [p.relative_to(ROOT).as_posix() for p in ROOT.rglob("trace_*.json")
                                 if not SKIP.search(str(p)) and p.relative_to(ROOT).parts[0] != "Outputs"]""")

sub("deep_vllm.py", "from vfs import ROOT, SKIP\n", "from vfs import ROOT, SKIP, SCOPED\n")
sub("deep_vllm.py", """    cands += [p.relative_to(ROOT).as_posix() for p in ROOT.rglob("*vllm*") if p.is_file() and p.suffix in (".log", ".txt")
              and not SKIP.search(str(p)) and p.relative_to(ROOT).parts[0] != "Outputs"]""",
    """    cands += [] if SCOPED else [p.relative_to(ROOT).as_posix() for p in ROOT.rglob("*vllm*")
                                if p.is_file() and p.suffix in (".log", ".txt")
                                and not SKIP.search(str(p)) and p.relative_to(ROOT).parts[0] != "Outputs"]""")

# crawl: extract the per-file body
p = D / "crawl.py"
s = p.read_text(encoding="utf-8")
start = s.index("def run(db, vfs):")
body = s[start:]
old_loop_head = """    for p in sorted(ROOT.rglob("*")):
        if not p.is_file() or SKIP.search(str(p)):
            continue
        rel = p.relative_to(ROOT).as_posix()
        if rel.startswith(("kb/attempts.sqlite", ".git/")) or rel == "GEMMA_EXPERIMENT_LOG.md":
            continue
        k = kind_of(rel)
        if not k or (k in ("run_log", "result_json", "code", "doc") and PER_TASK.search("/" + rel)):
            continue
        size = p.stat().st_size
        if size > 50_000_000:
            continue
"""
assert body.count(old_loop_head) == 1
tail_marker = "        n += 1\n"
i0 = body.index(old_loop_head) + len(old_loop_head)
i1 = body.index(tail_marker)
inner = body[i0:i1]
inner_fn = "\n".join(l[4:] if l.startswith("    ") else l for l in inner.splitlines())
new = '''def candidate(p):
    """(rel, kind, size) if the crawl indexes this file, else None."""
    if not p.is_file() or SKIP.search(str(p)):
        return None
    rel = p.relative_to(ROOT).as_posix()
    if rel.startswith(("kb/attempts.sqlite", ".git/")) or rel == "GEMMA_EXPERIMENT_LOG.md":
        return None
    k = kind_of(rel)
    if not k or (k in ("run_log", "result_json", "code", "doc") and PER_TASK.search("/" + rel)):
        return None
    size = p.stat().st_size
    if size > 50_000_000:
        return None
    return rel, k, size


def index_one(db, p, rel, k, size):
''' + inner_fn.rstrip() + '''


def run(db, vfs):
    db.executescript(SCHEMA)
    n = 0
    for p in sorted(ROOT.rglob("*")):
        c = candidate(p)
        if c is None:
            continue
        index_one(db, p, *c)
        n += 1
'''
rest = body[i1 + len(tail_marker):]
p.write_text(s[:start] + new + rest, encoding="utf-8")

# build.py: index_bundles(db, only=None)
sub("build.py", '''    roots = sorted(p.parent for p in ROOT.rglob("agent.yaml") if not skip.search(str(p)))
    roots = [r for r in roots if not any(o != r and o in r.parents for o in roots)]
    for d in roots:''', '''    roots = sorted(p.parent for p in ROOT.rglob("agent.yaml") if not skip.search(str(p)))
    roots = [r for r in roots if not any(o != r and o in r.parents for o in roots)]
    if only is not None:
        roots = [r for r in roots if r in set(only)]
    for d in roots:''')
sub("build.py", "def index_bundles(db):", "def index_bundles(db, only=None):")
sub("build.py", "        top = y(d / \"agent.yaml\")\n", "        if bundles_skip and bundles_skip(d, sha12):\n            continue\n        top = y(d / \"agent.yaml\")\n")
sub("build.py", "def index_bundles(db, only=None):", "bundles_skip = None  # append mode hook: f(dir, sha12) -> True to skip\n\n\ndef index_bundles(db, only=None):")
for f in ("vfs.py", "deep_traces.py", "deep_vllm.py", "crawl.py", "build.py"):
    compile((D / f).read_text(encoding="utf-8"), f, "exec")
print("refactor ok")
