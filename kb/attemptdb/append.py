"""Incremental (append) update of kb/attempts.sqlite.

Unit of change = one experiment folder under Outputs/ (for Outputs/drive_ab_runs and Outputs/ab_logs: each tag
subfolder). A unit's signature is (file count, total bytes, latest mtime); `exp_dirs` stores the signature at ingest.
For every new or changed unit:
  1. delete its old rows from every attempt-scoped table (attempts, traces, steps, tool_calls, attempt_features,
     log_events, vllm_*, attempt_server_load, experiments, arms, registered_files);
  2. build the unit alone into a temporary DB with the normal stage code (core without bundles, traces, logs, vllm),
     scoped to the unit's files (ATTEMPTDB_SCOPED=1: no repo-wide trace / vLLM scans);
  3. merge the temporary rows in with attempt / trace / server ids offset, foreign keys remapped.
Then, over the whole DB (seconds): dedupe, new/changed documents (crawl.index_one), new/changed agent bundles,
experiment-log sections (gemmalog) and the catalog; submissions reloaded; signatures saved. Run verify.py after.

usage: python kb/attemptdb/append.py                 # append new / changed units
       python kb/attemptdb/append.py --bootstrap     # record current signatures (right after a full build)
       python kb/attemptdb/append.py --force <unit>  # re-ingest a unit (e.g. Outputs/e4b-v11-lora-ab-r10-a)
       python kb/attemptdb/build.py --full           # full rebuild (also records signatures)
"""
import argparse
import json
import os
import sqlite3
import sys
import tempfile
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from vfs import ROOT  # noqa: E402

DBP = ROOT / "kb" / "attempts.sqlite"
TAGGED = ("drive_ab_runs", "ab_logs")
EXP_TABLES = ("experiments", "arms", "registered_files")
TEMP_TABLES = ("attempts", "traces", "steps", "tool_calls", "attempt_features", "log_events", "vllm_servers",
               "vllm_metrics", "vllm_errors", "vllm_http", "attempt_server_load") + EXP_TABLES


def units():
    out = {}
    base = ROOT / "Outputs"
    for d in sorted(p for p in base.iterdir() if p.is_dir()):
        if d.name in TAGGED:
            for t in sorted(p for p in d.iterdir() if p.is_dir()):
                out[t.relative_to(ROOT).as_posix()] = t
        else:
            out[d.relative_to(ROOT).as_posix()] = d
    return out


def signature(d):
    n = size = 0
    mt = 0.0
    for p in d.rglob("*"):
        if p.is_file():
            st = p.stat()
            n += 1
            size += st.st_size
            mt = max(mt, st.st_mtime)
    return f"{n}:{size}:{int(mt)}"


def ensure_meta(db):
    db.execute("CREATE TABLE IF NOT EXISTS exp_dirs (unit TEXT PRIMARY KEY, signature TEXT, ingested_at TEXT)")
    db.execute("CREATE TABLE IF NOT EXISTS meta (key TEXT PRIMARY KEY, value TEXT)")


def record_signatures(db, us=None):
    ensure_meta(db)
    now = time.strftime("%Y-%m-%d %H:%M:%S")
    for u, d in (us or units()).items():
        db.execute("INSERT OR REPLACE INTO exp_dirs VALUES (?,?,?)", (u, signature(d), now))
    db.commit()


def cols(db, schema, table):
    return [r[1] for r in db.execute(f"PRAGMA {schema}.table_info({table})")]


def delete_units(db, us, exps):
    like = [u.rstrip("/") + "/%" for u in us]
    cond = " OR ".join(["source_path LIKE ?"] * len(like) + (["exp IN (%s)" % ",".join("?" * len(exps))] if exps else []))
    aids = [a for (a,) in db.execute(f"SELECT id FROM attempts WHERE {cond}", like + list(exps))]
    tcond = " OR ".join(["trace_path LIKE ?"] * len(like))
    tids = set(t for (t,) in db.execute(f"SELECT trace_id FROM traces WHERE {tcond}", like))
    db.execute("CREATE TEMP TABLE IF NOT EXISTS _da (id INTEGER PRIMARY KEY)")
    db.execute("CREATE TEMP TABLE IF NOT EXISTS _dt (id INTEGER PRIMARY KEY)")
    db.execute("CREATE TEMP TABLE IF NOT EXISTS _ds (id INTEGER PRIMARY KEY)")
    for t in ("_da", "_dt", "_ds"):
        db.execute(f"DELETE FROM {t}")
    db.executemany("INSERT OR IGNORE INTO _da VALUES (?)", [(a,) for a in aids])
    db.execute("INSERT OR IGNORE INTO _dt SELECT trace_id FROM traces WHERE attempt_id IN (SELECT id FROM _da)")
    db.executemany("INSERT OR IGNORE INTO _dt VALUES (?)", [(t,) for t in tids])
    scond = " OR ".join(["path LIKE ?"] * len(like))
    db.execute(f"INSERT OR IGNORE INTO _ds SELECT server_id FROM vllm_servers WHERE {scond}", like)
    for t, c, src in (("steps", "trace_id", "_dt"), ("tool_calls", "trace_id", "_dt"), ("attempt_features", "trace_id", "_dt"),
                      ("traces", "trace_id", "_dt"), ("log_events", "attempt_id", "_da"),
                      ("attempt_server_load", "attempt_id", "_da"), ("attempt_server_load", "server_id", "_ds"),
                      ("vllm_metrics", "server_id", "_ds"), ("vllm_errors", "server_id", "_ds"), ("vllm_http", "server_id", "_ds"),
                      ("vllm_servers", "server_id", "_ds"), ("attempts", "id", "_da")):
        db.execute(f"DELETE FROM {t} WHERE {c} IN (SELECT id FROM {src})")
    if exps:
        q = ",".join("?" * len(exps))
        for t in EXP_TABLES:
            db.execute(f"DELETE FROM {t} WHERE exp IN ({q})", list(exps))
    return len(aids)


def build_temp(us, tmp_path):
    """Run the normal stages for these units only, into tmp_path."""
    os.environ["ATTEMPTDB_SCOPED"] = "1"
    import importlib
    import vfs as vfsmod
    importlib.reload(vfsmod)
    import build
    importlib.reload(build)
    for m in ("deep_traces", "deep_logs", "deep_vllm"):
        if m in sys.modules:
            importlib.reload(sys.modules[m])
    build.index_bundles = lambda db, only=None: None  # bundles are handled on the main DB
    db = sqlite3.connect(tmp_path)
    v = vfsmod.VFS(roots=tuple(us))
    build.core(db, v)
    db.commit()
    for st in ("deep_traces", "deep_logs", "deep_vllm"):
        __import__(st).run(db, v)
        db.commit()
    db.close()
    os.environ.pop("ATTEMPTDB_SCOPED", None)


def merge(db, tmp_path):
    db.execute("ATTACH DATABASE ? AS t", (str(tmp_path),))
    a_off = db.execute("SELECT COALESCE(MAX(id), 0) FROM attempts").fetchone()[0]
    t_off = db.execute("SELECT COALESCE(MAX(trace_id), 0) FROM traces").fetchone()[0]
    s_off = db.execute("SELECT COALESCE(MAX(server_id), 0) FROM vllm_servers").fetchone()[0]
    # skip vLLM logs already ingested from another folder (same content hash)
    dup_s = [s for (s,) in db.execute("SELECT server_id FROM t.vllm_servers WHERE sha12 IN (SELECT sha12 FROM main.vllm_servers)")]
    remap = {"id": f"id + {a_off}", "attempt_id": f"attempt_id + {a_off}", "dup_of": "NULL",
             "trace_id": f"trace_id + {t_off}", "server_id": f"server_id + {s_off}"}
    n = {}
    for table in TEMP_TABLES:
        tc = cols(db, "t", table)
        mc = cols(db, "main", table)
        if not tc or not mc:
            continue
        if tc != mc:
            raise SystemExit(f"schema mismatch in {table}: {tc} vs {mc}")
        sel = ", ".join(remap.get(c, c) if not (table in EXP_TABLES) else c for c in tc)
        where = ""
        if "server_id" in tc and dup_s:
            where = f" WHERE server_id NOT IN ({','.join(map(str, dup_s))})"
        if table == "attempt_features" and "attempt_id" in tc:
            sel = ", ".join({"attempt_id": f"attempt_id + {a_off}", "trace_id": f"trace_id + {t_off}"}.get(c, c) for c in tc)
        db.execute(f"INSERT INTO main.{table} ({', '.join(tc)}) SELECT {sel} FROM t.{table}{where}")
        n[table] = db.execute("SELECT changes()").fetchone()[0]
    db.commit()
    db.execute("DETACH DATABASE t")
    return n


def incremental_docs(db):
    import crawl
    have = {p: (b, m, d) for d, p, b, m in db.execute("SELECT doc_id, path, bytes, mtime FROM documents")}
    seen, new, changed = set(), 0, 0
    for p in sorted(ROOT.rglob("*")):
        c = crawl.candidate(p)
        if c is None:
            continue
        rel, k, size = c
        seen.add(rel)
        mt = time.strftime("%Y-%m-%d %H:%M", time.gmtime(p.stat().st_mtime))
        old = have.get(rel)
        if old and old[0] == size and old[1] == mt:
            continue
        if old:
            drop_doc(db, old[2], rel)
            changed += 1
        else:
            new += 1
        crawl.index_one(db, p, rel, k, size)
    gone = [p for p in have if p not in seen]
    for p in gone:
        drop_doc(db, have[p][2], p)
    db.commit()
    return new, changed, len(gone)


def drop_doc(db, doc_id, rel):
    r = db.execute("SELECT path, kind, text FROM documents WHERE doc_id = ?", (doc_id,)).fetchone()
    if r:
        db.execute("INSERT INTO documents_fts (documents_fts, rowid, path, kind, text) VALUES ('delete', ?, ?, ?, ?)",
                   (doc_id, *r))
    db.execute("DELETE FROM documents WHERE doc_id = ?", (doc_id,))
    db.execute("DELETE FROM kernels WHERE path = ?", (rel,))
    db.execute("DELETE FROM adapters WHERE path = ?", (rel,))


def incremental_bundles(db):
    import build
    have = {p: (b, s) for b, p, s in db.execute("SELECT bundle_id, path, sha12 FROM bundles")}
    stats = {"new": 0, "changed": 0}

    def skip(d, sha12):
        rel = d.relative_to(ROOT).as_posix()
        old = have.get(rel)
        if old and old[1] == sha12:
            return True
        if old:
            db.execute("DELETE FROM bundle_files WHERE bundle_id = ?", (old[0],))
            db.execute("DELETE FROM bundles WHERE bundle_id = ?", (old[0],))
            stats["changed"] += 1
        else:
            stats["new"] += 1
        return False
    build.bundles_skip = skip
    build.index_bundles(db)
    build.bundles_skip = None
    db.commit()
    return stats


def reload_submissions(db):
    p = ROOT / "Outputs" / "_submissions.json"
    if not p.is_file():
        return 0
    import re
    db.execute("DELETE FROM submissions")
    n = 0
    for s in json.loads(p.read_text(encoding="utf-8")) or []:
        url = s.get("url") or ""
        slug = (re.search(r"/code/([^?]+)", url) or [None, None])[1]
        desc = (s.get("desc") or "").lower()
        track = "E4B" if ("e4b" in url.lower() or desc.startswith("e4b")) else "31B/main"
        db.execute("INSERT OR REPLACE INTO submissions VALUES (?,?,?,?,?,?,?,?,?)",
                   (s["ref"], s.get("date"), s.get("desc"), s.get("status"),
                    float(s["score"]) if s.get("score") not in (None, "") else None, s.get("err"), url, slug, track))
        n += 1
    return n


def rerun_global(db):
    import build
    import catalog
    import gemmalog
    build.dedupe(db)
    db.commit()
    for t in ("log_mentions", "log_sections_fts", "log_sections"):
        db.execute(f"DROP TABLE IF EXISTS {t}")
    gemmalog.run(db, None)
    db.commit()
    db.execute("DROP VIEW IF EXISTS repeated_experiments")
    for t in ("bundle_diffs", "arm_bundles", "experiment_catalog", "arm_catalog"):
        db.execute(f"DROP TABLE IF EXISTS {t}")
    catalog.run(db, None)
    db.commit()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--db", default=str(DBP))
    ap.add_argument("--bootstrap", action="store_true")
    ap.add_argument("--force", nargs="*", default=[])
    a = ap.parse_args()
    t0 = time.time()
    db = sqlite3.connect(a.db)
    db.execute("PRAGMA journal_mode=WAL")
    ensure_meta(db)
    if a.bootstrap:
        record_signatures(db)
        print(f"bootstrap: recorded {db.execute('SELECT COUNT(*) FROM exp_dirs').fetchone()[0]} unit signatures")
        return
    if not db.execute("SELECT COUNT(*) FROM exp_dirs").fetchone()[0]:
        raise SystemExit("exp_dirs is empty: run a full build (build.py --full) or --bootstrap right after one")
    us = units()
    known = dict(db.execute("SELECT unit, signature FROM exp_dirs"))
    sigs = {u: signature(d) for u, d in us.items()}
    todo = {u: us[u] for u in us if known.get(u) != sigs[u] or u in a.force}
    print(f"units {len(us)}; new/changed {len(todo)}: {sorted(todo)[:12]}{' ...' if len(todo) > 12 else ''}", flush=True)
    merged = {}
    if todo:
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td) / "unit.sqlite"
            build_temp(list(todo), tmp)
            tdb = sqlite3.connect(tmp)
            exps = sorted({e for (e,) in tdb.execute("SELECT DISTINCT exp FROM attempts WHERE exp IS NOT NULL")}
                          | {e for (e,) in tdb.execute("SELECT exp FROM experiments")})
            tdb.close()
            removed = delete_units(db, list(todo), exps)
            db.commit()
            merged = merge(db, tmp)
            print(f"  removed {removed} old attempt rows; merged {merged}", flush=True)
    nd = incremental_docs(db)
    nb = incremental_bundles(db)
    ns = reload_submissions(db)
    db.commit()
    rerun_global(db)
    record_signatures(db, {u: us[u] for u in todo})
    for u in set(known) - set(us):
        db.execute("DELETE FROM exp_dirs WHERE unit = ?", (u,))
    db.execute("INSERT OR REPLACE INTO meta VALUES ('appended_at', ?)", (time.strftime("%Y-%m-%d %H:%M:%S"),))
    db.commit()
    n, u = db.execute("SELECT COUNT(*), SUM(dup_of IS NULL) FROM attempts").fetchone()
    print(f"documents new {nd[0]} changed {nd[1]} removed {nd[2]}; bundles {nb}; submissions {ns}")
    print(f"appended in {time.time() - t0:.0f}s: {n} attempt rows, {u} unique")
    db.close()


if __name__ == "__main__":
    main()
