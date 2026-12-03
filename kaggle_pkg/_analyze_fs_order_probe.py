"""Analyze the filesystem-order probe: compare search output across sessions (machines) and within a session.

usage: python -m kaggle_pkg._analyze_fs_order_probe
Reads Outputs/fs-order-probe/results_<k>/probe_results.jsonl (+ probe_identity.json) for every copy present.
Writes Outputs/fs-order-probe/ORDER_REPORT.md and order_sensitivity.json.
"""
import json
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
D = ROOT / "Outputs" / "fs-order-probe"


def main():
    sessions = {}
    for res in sorted(D.glob("results_*/probe_results.jsonl")):
        k = res.parent.name.split("_")[1]
        ident = json.loads((res.parent / "probe_identity.json").read_text()) if (res.parent / "probe_identity.json").exists() else {}
        sessions[k] = ([json.loads(l) for l in res.read_text(encoding="utf-8").splitlines() if l.strip()], ident)
    if not sessions:
        raise SystemExit("no results downloaded yet")
    lines = [f"# Filesystem-order probe report ({len(sessions)} sessions)\n"]
    for k, (_, ident) in sessions.items():
        lines.append(f"- session {k}: host {ident.get('hostname')}, boot {str(ident.get('boot_id'))[:8]}, "
                     f"working fs `{ident.get('working_fs')}`, tmp fs `{ident.get('tmp_fs')}`")

    # P1: within session, work_a vs work_b (same fs) and work vs tmp
    same_fs = diff_fs = n_cmp = 0
    for k, (rows, _) in sessions.items():
        by = defaultdict(dict)
        for r in rows:
            by[(r["task"], r["cmd"])][r["loc"]] = r["sha1"]
        for locs in by.values():
            if {"work_a", "work_b", "tmp"} <= set(locs):
                n_cmp += 1
                same_fs += locs["work_a"] == locs["work_b"]
                diff_fs += locs["work_a"] == locs["tmp"]
    lines.append(f"\n## P1 within session\n- same filesystem (work_a vs work_b): identical output in {same_fs}/{n_cmp} "
                 f"({100 * same_fs / max(1, n_cmp):.1f}%)\n- /kaggle/working vs /tmp: identical in {diff_fs}/{n_cmp} "
                 f"({100 * diff_fs / max(1, n_cmp):.1f}%)")

    # P2/P3: across sessions, use work_a (the harness-like location)
    cmd_sessions = defaultdict(dict)
    meta = {}
    for k, (rows, _) in sessions.items():
        for r in rows:
            if r["loc"] != "work_a":
                continue
            key = (r["task"], r["cmd"])
            cmd_sessions[key][k] = r
            meta[key] = r["uses"]
    differ = trunc = 0
    flips = []
    per_task = defaultdict(lambda: {"uses": 0, "weighted_flip": 0.0, "weighted_gold_share": 0.0, "cmds": []})
    for key, by_s in cmd_sessions.items():
        task, cmd = key
        shas = {r["sha1"] for r in by_s.values()}
        differ += len(shas) > 1
        any_trunc = any(r["truncated"] for r in by_s.values())
        trunc += any_trunc
        golds = list(next(iter(by_s.values()))["gold_in_window"].keys())
        in_win = [any(r["gold_in_window"].values()) for r in by_s.values()]
        in_full = any(any(r["gold_in_full"].values()) for r in by_s.values())
        share = sum(in_win) / len(in_win)
        flip = 0 < share < 1
        u = meta[key]
        t = per_task[task]
        t["uses"] += u
        t["weighted_flip"] += u * flip
        t["weighted_gold_share"] += u * share
        t["cmds"].append({"cmd": cmd, "uses": u, "sessions": len(in_win), "gold_in_window_share": share,
                          "gold_in_full": in_full, "outputs_differ": len(shas) > 1, "truncated": any_trunc})
        if flip:
            flips.append((task, cmd, u, share, golds))
    n = len(cmd_sessions)
    lines.append(f"\n## P2 across sessions\n- commands compared: {n}; output differs between sessions: {differ} "
                 f"({100 * differ / max(1, n):.1f}%); output longer than 5,000 chars in some session: {trunc}")
    lines.append(f"\n## P3 gold file inside the 5,000-char window in some sessions but not others\n"
                 f"- {len(flips)} task/command pairs, {len({f[0] for f in flips})} tasks\n")
    lines.append("| task | command | agent uses | sessions with gold in window |\n|---|---|---|---|")
    for task, cmd, u, share, golds in sorted(flips, key=lambda f: -f[2]):
        lines.append(f"| {task} | `{cmd[:80]}` | {u} | {share:.0%} |")
    ranked = sorted(per_task.items(), key=lambda kv: -kv[1]["weighted_flip"] / max(1, kv[1]["uses"]))
    lines.append("\n## Tasks ranked by order sensitivity (share of the agent's searches whose gold visibility flips)\n")
    lines.append("| task | searches mined | flip share | mean gold-in-window share |\n|---|---|---|---|")
    for task, t in ranked[:40]:
        if t["weighted_flip"] == 0:
            break
        lines.append(f"| {task} | {t['uses']} | {t['weighted_flip'] / t['uses']:.0%} | "
                     f"{t['weighted_gold_share'] / t['uses']:.0%} |")
    (D / "ORDER_REPORT.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    (D / "order_sensitivity.json").write_text(json.dumps(per_task, indent=1), encoding="utf-8")
    print("\n".join(lines))


if __name__ == "__main__":
    main()
