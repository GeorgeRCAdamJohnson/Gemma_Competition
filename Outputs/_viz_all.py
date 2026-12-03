"""Build every chart from the data on disk -> Outputs/viz/*.png (+ index.md). Re-runnable; each chart is
independent and skips itself (with a note) if its source file is missing."""
import json
import re
import statistics as st
import tarfile
from collections import Counter, defaultdict
from datetime import datetime
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

O = Path(__file__).resolve().parent
V = O / "viz"; V.mkdir(exist_ok=True)
plt.rcParams.update({"figure.dpi": 130, "axes.grid": True, "grid.alpha": 0.25, "axes.spines.top": False,
                     "axes.spines.right": False, "font.size": 9})
C31, CE4, CGR, CRED = "#1f6feb", "#d97706", "#6b7280", "#dc2626"
made = []


def save(fig, name, title, note):
    fig.tight_layout(); fig.savefig(V / name); plt.close(fig); made.append((name, title, note))
    print("wrote", name)


def jload(p):
    p = O / p
    return json.load(open(p, encoding="utf-8")) if p.exists() else None


ever39 = set((jload("_solvable85.json") or {}).get("ever", []))

# 1 ---------------------------------------------------------------- board timeline
subs = [s for s in (jload("_submissions.json") or []) if s["score"] not in (None, "") or s["err"]
        or "COMPLETE" in s["status"] or "ERROR" in s["status"]]
subs = [s for s in subs if "PENDING" not in s["status"]]          # drop the draw that scored after the close
SELECTED = {57760641, 59145330}          # finals: 31B ca5 (0.20 public draw), E4B H3 hybrid v1
BEST_PRIVATE = 57424022                  # Sibling-Conform A3 hard v2, 0.18 / 0.18 (not selected)


def is_e4b(s):
    # url names the model for notebook submissions; zip uploads say it at the start of the description
    return "e4b" in (s["url"] or "").lower() or (s["desc"] or "").lower().startswith("e4b")


def num(v):
    return float(v) if v not in (None, "") else None


if subs:
    fig, ax = plt.subplots(figsize=(11, 4.6))
    for s in subs:
        d = datetime.fromisoformat(s["date"][:19]); col = CE4 if is_e4b(s) else C31
        pu, pr = num(s["score"]), num(s.get("private"))
        if pu is None:
            ax.scatter(d, -0.015, marker="x", color=CRED, s=40, zorder=3)
            continue
        if pr is not None:      # private ring drawn first and larger, so equal scores show a ring around the dot
            ax.plot([d, d], [pu, pr], color=col, lw=0.8, alpha=0.5, zorder=1)
            ax.scatter(d, pr, facecolors="white", edgecolors=col, s=70, zorder=2, lw=1.3)
        ax.scatter(d, pu, color=col, s=30, zorder=3)
        if s["ref"] in SELECTED and pr is not None:
            ax.scatter(d, pr, marker="*", color="k", s=110, zorder=5)
        if s["ref"] == BEST_PRIVATE:
            ax.annotate("A3 hard v2: 0.18 / 0.18\n(best private, not selected)", (d, pr), xytext=(-10, 30),
                        textcoords="offset points", fontsize=7, ha="center",
                        arrowprops=dict(arrowstyle="-", lw=0.6))
    ax.axhline(0.34, color=CGR, ls=":", lw=1); ax.axhline(0.22, color=CGR, ls="--", lw=0.8)
    xr = max(datetime.fromisoformat(s["date"][:19]) for s in subs)
    ax.text(xr, 0.344, "#1 private 0.34 (harness exploit) ", color=CGR, fontsize=8, ha="right")
    ax.text(xr, 0.224, "#2-4 private 0.22 ", color=CGR, fontsize=8, ha="right")
    ax.scatter([], [], color=C31, label="31B public"); ax.scatter([], [], color=CE4, label="E4B public")
    ax.scatter([], [], facecolors="white", edgecolors="k", label="private (same draw)")
    ax.scatter([], [], marker="*", color="k", s=80, label="selected final (private)")
    ax.scatter([], [], marker="x", color=CRED, label="no score")
    ax.set_ylim(-0.03, 0.37); ax.set_ylabel("score (k/58)"); ax.legend(loc="upper left", fontsize=7, ncol=2)
    ax.set_title(f"Every board submission ({len(subs)}): public (filled) and private (ring)")
    fig.autofmt_xdate()
    save(fig, "01_board_timeline.png", "Board submissions over time (public and private)",
         "31B draws fall from public 0.12-0.20 to private 0.08-0.18. The selected finals (stars) scored 0.13 and "
         "0.03 private; an unselected 10-20 draw held 0.18 on both boards.")

# 2 ---------------------------------------------------------------- E4B arms on the 39
def k39(passes, arm=None, kind=None):
    out = []
    for p in passes:
        if not p.get("complete") or (arm and p.get("arm") != arm) or (kind and p.get("kind") != kind):
            continue
        out.append(sum(1 for r in p["rows"] if r["resolved"] and r["id"] in ever39))
    return out


groups = []
cap = jload("e4b_cap_ab/variance_ab.json"); rep = jload("e4b_repro_ab/variance_ab.json")
p1 = jload("e4b_pack1_val/variance_ab.json"); p2 = jload("e4b_pack2_val/variance_ab.json")
if cap:
    groups.append(("plain ca5\n(control)", k39(cap["passes"]), CGR))
if rep:
    groups.append(("fresh retry\n(repro run)", k39(rep["passes"], "ARM_F_retry_fresh"), CE4))
    groups.append(("repro gate", k39(rep["passes"], "ARM_R_retry_repro"), CRED))
if p1:
    groups.append(("pack 1\nvalidation", k39(p1["passes"], kind="score39"), CE4))
if p2:
    groups.append(("pack 2\n(verifier none)", k39(p2["passes"], kind="score39"), "#a16207"))
if groups:
    fig, ax = plt.subplots(figsize=(8.5, 4.2))
    rng = np.random.default_rng(0)
    for i, (lab, ks, col) in enumerate(groups):
        x = i + rng.uniform(-0.18, 0.18, len(ks))
        ax.scatter(x, ks, color=col, alpha=0.6, s=22)
        m = st.mean(ks); ax.hlines(m, i - 0.3, i + 0.3, color="k", lw=2)
        ax.text(i, max(ks) + 0.6, f"{m:.2f}\n(n={len(ks)})", ha="center", fontsize=8)
    ax.set_xticks(range(len(groups))); ax.set_xticklabels([g[0] for g in groups])
    ax.set_ylabel("tasks solved per pass (of 39 ever-solved)"); ax.set_ylim(4, 17)
    ax.set_title("E4B on the 39 ever-solved practice tasks: every pass, every arm")
    save(fig, "02_e4b_arms_39.png", "E4B arms on the 39",
         "Fresh retry ~11.5-12 vs plain 9.8 locally - but pack 1 scored 0.01 on the board (transfer).")

# 3 ---------------------------------------------------------------- 31B passes on the 85 live
ab31 = jload("ca5_31b_ab/ab31.json"); pre = jload("ca5_31b_presubmit_85/presubmit_ab.json")
bars = []
if ab31:
    for a, lab in (("A_control", "ab31 ca5"), ("B_sibling", "ab31 +sibling")):
        bars.append((lab, sum(r["resolved"] for r in ab31["rows"] if r["arm"] == a and r["round"] == 1), C31))
if pre:
    for a, lab in (("A_ca5", "pre85 ca5"), ("B_presubmit", "pre85 +presubmit")):
        bars.append((lab, sum(r["resolved"] for r in pre["rows"] if r["arm"] == a), C31))
v7 = jload("v7_31b_full129/_cap_sim_rows.json")
live = set((jload("../kaggle_pkg/live_ids_31b_ab.json") or {}).get("order", []))
if v7 and live:
    bars.insert(0, ("v7 uncapped", sum(1 for r in v7 if r["resolved"] and r["task"] in live), CGR))
if bars:
    fig, ax = plt.subplots(figsize=(8, 3.6))
    ax.bar([b[0] for b in bars], [b[1] for b in bars], color=[b[2] for b in bars])
    for i, b in enumerate(bars):
        ax.text(i, b[1] + 0.4, str(b[1]), ha="center")
    ax.set_ylim(25, 38); ax.set_ylabel("solved of 85 live tasks"); ax.set_title("31B: one round on the 85 live tasks, every run")
    save(fig, "03_31b_85_rounds.png", "31B rounds on 85 live",
         "Rock-steady 32-34 regardless of prompt add-ons; uncapped v7 also 34.")

# 4 ---------------------------------------------------------------- timeout A/B per task + totals
tab = jload("ca5_31b_timeout_ab/presubmit_ab.json"); bc = jload("ca5_31b_bc_check/presubmit_ab.json")
if tab:
    rows = [r for r in tab["rows"] if r["chunk_complete"]]
    arms = ["A_ca5", "B_cmd60", "C_time10"]; cols = [CGR, "#0891b2", C31]
    tasks = ["rich_3480", "fastapi_14616", "fastapi_14851", "rich_3506", "fastapi_14419", "rich_3521"]
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(11, 3.8), gridspec_kw={"width_ratios": [3, 1]})
    w = 0.26
    for j, (a, c) in enumerate(zip(arms, cols)):
        vals = [sum(r["resolved"] for r in rows if r["arm"] == a and r["id"] == t) for t in tasks]
        ax1.bar(np.arange(len(tasks)) + (j - 1) * w, vals, w, color=c, label=a)
    if bc:
        brow = {r["id"]: r for r in bc["rows"] if r["chunk_complete"]}
        ax1.scatter(np.arange(len(tasks)) + 1.6 * w, [6 * int(brow[t]["resolved"]) if t in brow else np.nan for t in tasks],
                    marker="*", s=90, color="#7c3aed", zorder=4, label="B+C check (1 run, x6 scale)")
    ax1.set_xticks(range(len(tasks))); ax1.set_xticklabels(tasks, rotation=20); ax1.set_ylabel("solved of 6 rounds")
    ax1.legend(fontsize=7); ax1.set_title("Recoverable timeout tasks, per task")
    tot = [sum(r["resolved"] for r in rows if r["arm"] == a) for a in arms]
    tos = [sum("timeout" in (r["err"] or "") for r in rows if r["arm"] == a) for a in arms]
    ax2.bar(["A", "B", "C"], tot, color=cols)
    for i, (t, o) in enumerate(zip(tot, tos)):
        ax2.text(i, t + 0.5, f"{t}/36\n{o} t/o", ha="center", fontsize=8)
    ax2.set_ylim(0, 26); ax2.set_title("Totals (p: B .14, C .03)")
    save(fig, "04_timeout_ab.png", "Timeout recovery A/B",
         "10-min cap converts the time-bound tasks (12 of 19 C solves landed after 8 min).")

# 5 ---------------------------------------------------------------- telemetry
tel = O / "ca5_31b_presubmit_85" / "telemetry.jsonl"
if tel.exists():
    T = [json.loads(l) for l in open(tel) if l.strip()]
    by = defaultdict(list)
    for a, b in zip(T, T[1:]):
        dt = b["t"] - a["t"]
        if dt > 0:
            run = round((a.get("vllm:num_requests_running", 0) + b.get("vllm:num_requests_running", 0)) / 2)
            by[run].append((b.get("vllm:generation_tokens_total", 0) - a.get("vllm:generation_tokens_total", 0)) / dt)
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(11, 3.6))
    ks = sorted(k for k in by if k > 0)
    agg = [st.mean(by[k]) for k in ks]
    ax1.plot(ks, agg, "o-", color=C31, label="aggregate tok/s")
    ax1.plot(ks, [a / k for a, k in zip(agg, ks)], "s--", color=CE4, label="per-sequence tok/s")
    ax1.set_xlabel("requests in flight"); ax1.set_ylabel("decode tokens / s"); ax1.legend(); ax1.set_title("31B on 4xL4: throughput vs load")
    t_h = [r["t"] / 3600 for r in T if r.get("gpu")]
    pw = [st.mean(g[4] for g in r["gpu"]) for r in T if r.get("gpu")]
    ut = [st.mean(g[0] for g in r["gpu"]) for r in T if r.get("gpu")]
    ax2.plot(t_h, pw, color=CRED, lw=0.8, label="mean power W (TDP 72)")
    ax2.plot(t_h, ut, color=CGR, lw=0.8, label="mean util %")
    ax2.plot([r["t"] / 3600 for r in T], [25 * r.get("vllm:num_requests_running", 0) for r in T], color=C31, lw=0.6,
             alpha=0.6, label="in flight x25")
    ax2.set_xlabel("hours into run"); ax2.legend(fontsize=7); ax2.set_title("GPU power / util / load over the run")
    save(fig, "05_telemetry.png", "31B server telemetry",
         "Power-limited at ~69 W; per-sequence speed drops 30 -> 23 tok/s at 4 in flight; chunk tails idle.")

# 6 ---------------------------------------------------------------- E4B fresh-retry mechanism
mech = jload("_mechanism_rows.json")
if mech:
    cat = Counter()
    for x in mech:
        if x["ovf"] and not x["sub"]:
            k = "overflow"
        elif not x["v"]:
            k = "no gate"
        elif x["v"][-1].startswith("ACC"):
            k = f"accepted @{len(x['v'])}"
        else:
            k = "3 rejects->restore"
        cat[(k, x["res"])] += 1
    keys = ["accepted @1", "accepted @2", "accepted @3", "3 rejects->restore", "overflow", "no gate"]
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(11, 3.8))
    sol = [cat[(k, True)] for k in keys]; uns = [cat[(k, False)] for k in keys]
    ax1.bar(keys, sol, color=CE4, label="solved"); ax1.bar(keys, uns, bottom=sol, color=CGR, alpha=0.5, label="unsolved")
    ax1.set_xticklabels(keys, rotation=25, ha="right"); ax1.legend(); ax1.set_title("E4B pack runs: where the submitted patch came from")
    vc = Counter(c for x in mech for c in x["v"])
    ks2 = [k for k, _ in vc.most_common()]
    ax2.barh(ks2, [vc[k] for k in ks2], color=[C31 if k.startswith("ACC") else CRED for k in ks2])
    ax2.invert_yaxis(); ax2.set_title("Gate verdicts on every attempt")
    save(fig, "06_e4b_retry_mechanism.png", "E4B fresh-retry mechanism",
         "80% of solves are attempt 1; the retry adds 31 conversions, half via the syntax check.")

# 7 ---------------------------------------------------------------- practice vs board (transfer)
pts = [("31B ca5", 0.26, 10.6 / 58, C31), ("E4B ca5", 0.078, 2 / 58, CE4), ("E4B pack 1", 13 / 129, 1 / 58, "#a16207")]
fig, ax = plt.subplots(figsize=(5.2, 4.4))
for lab, x, y, c in pts:
    ax.scatter(x, y, s=70, color=c); ax.annotate(f"{lab}\nratio {y/x:.2f}", (x, y), textcoords="offset points", xytext=(6, 4), fontsize=8)
ax.plot([0, 0.3], [0, 0.3], color=CGR, ls="--", lw=1, label="perfect transfer")
ax.set_xlim(0, 0.3); ax.set_ylim(0, 0.3); ax.set_xlabel("practice-set solve rate (our Kaggle runs)")
ax.set_ylabel("board rate (mean draw)"); ax.legend(fontsize=8); ax.set_title("Practice -> hidden-set transfer")
save(fig, "07_transfer.png", "Practice vs board transfer",
     "Hidden repos != practice repos (host-confirmed). Weaker model + task-specific gains transfer worst.")

# 8 ---------------------------------------------------------------- 31B per-task solve-rate heatmap
src = {}
if ab31:
    src["ab31"] = [(r["id"], r["resolved"]) for r in ab31["rows"]]
if pre:
    src["pre85"] = [(r["id"], r["resolved"]) for r in pre["rows"]]
capab = jload("ca5_31b_cap_ab/cap_ab.json")
if capab:
    src["cap"] = [(r["id"], r["resolved"]) for r in capab["rows"]]
if tab:
    src["timeout"] = [(r["id"], r["resolved"]) for r in tab["rows"] if r["arm"] == "A_ca5"]
if v7:
    src["v7"] = [(r["task"], r["resolved"]) for r in v7]
if src and live:
    tl = sorted(live)
    rate = {}
    for s, rows in src.items():
        agg = defaultdict(lambda: [0, 0])
        for t, ok in rows:
            agg[t][0] += bool(ok); agg[t][1] += 1
        rate[s] = {t: (agg[t][0] / agg[t][1]) if agg[t][1] else np.nan for t in tl}
    allr = {t: np.nanmean([rate[s][t] for s in rate]) for t in tl}
    tl.sort(key=lambda t: -np.nan_to_num(allr[t], nan=-1))
    M = np.array([[rate[s][t] for t in tl] for s in rate])
    fig, ax = plt.subplots(figsize=(14, 2.8))
    im = ax.imshow(M, aspect="auto", cmap="viridis", vmin=0, vmax=1)
    ax.set_yticks(range(len(rate))); ax.set_yticklabels(list(rate))
    ax.set_xticks(range(len(tl))); ax.set_xticklabels(tl, rotation=90, fontsize=5)
    fig.colorbar(im, ax=ax, fraction=0.02, label="solve rate")
    ax.set_title("31B per-task solve rate across every run (85 live tasks, sorted)"); ax.grid(False)
    save(fig, "08_31b_task_heatmap.png", "31B per-task heatmap",
         "~28 always / ~8 flippy / ~49 never - the flippy middle is where every lever lives.")

# 9 ---------------------------------------------------------------- where timeout runs spend time
if (O / "ca5_31b_presubmit_85" / "results.tar.gz").exists() and pre:
    A_ = re.compile(r"\x1b\[[0-9;]*m"); TS = re.compile(r"^\s*\[\s*([\d.]+)s\]\s+(.*)$")
    rs = {(r["arm"], r["id"]): r for r in pre["rows"]}
    turns = {"timeout": [], "solved": []}
    with tarfile.open(O / "ca5_31b_presubmit_85" / "results.tar.gz") as tf:
        for m in tf.getmembers():
            if not (m.name.endswith(".log") and "/logs/" in m.name):
                continue
            arm = "A_ca5" if "/A_ca5/" in m.name else "B_presubmit"
            r = rs.get((arm, m.name.rsplit("/", 1)[1][:-4]))
            if not r:
                continue
            kind = "timeout" if "timeout" in (r["err"] or "") else ("solved" if r["resolved"] else None)
            if not kind:
                continue
            last = 0.0
            for l in A_.sub("", tf.extractfile(m).read().decode("utf-8", "replace")).splitlines():
                mm = TS.match(l)
                if not mm:
                    continue
                t, s = float(mm.group(1)), mm.group(2)
                if "💭" in s:
                    turns[kind].append(t - last)
                if s.lstrip().startswith(("→", "✓", "❌")):
                    last = t
    # share of turns per bin (NOT density: density on log-width bins hides the slow tail) + share of wall time
    fig, (ax, ax2) = plt.subplots(1, 2, figsize=(11, 3.6))
    bins = np.logspace(0, np.log10(320), 25)
    for k, c in (("solved", C31), ("timeout", CRED)):
        v = np.array(turns[k]); v = v[v > 0]
        ax.hist(v, bins=bins, alpha=0.55, color=c, weights=np.ones(len(v)) / len(v),
                label=f"{k} runs: {100*np.mean(v > 60):.0f}% of turns > 60 s (n={len(v)})")
        tb = np.histogram(v, bins=bins, weights=v)[0]
        ax2.step(bins[1:], np.cumsum(tb) / tb.sum(), where="post", color=c, label=f"{k} runs")
    ax.axvline(60, color=CGR, ls="--", lw=1)
    ax.set_xscale("log"); ax.set_xlabel("seconds per model turn (log)"); ax.set_ylabel("share of turns"); ax.legend(fontsize=7)
    ax.set_title("31B: turn-time distribution")
    ax2.axvline(60, color=CGR, ls="--", lw=1); ax2.set_xscale("log"); ax2.set_ylim(0, 1)
    ax2.set_xlabel("seconds per model turn (log)"); ax2.set_ylabel("cumulative share of MODEL TIME"); ax2.legend(fontsize=8)
    ax2.set_title("Where the clock goes: slow turns eat timeout runs")
    save(fig, "09_31b_turn_times.png", "31B model-turn time distribution",
         "Turns > 60 s are a small share of turns but a large share of the clock in timeout runs; they carry "
         "~10k chars of text before a run_command.")

# 10 ---------------------------------------------------------------- phase-annotated timeline (paper Fig. 1)
if subs:
    D = lambda s: datetime.fromisoformat(s)
    phases = [("P1 design +\nearly wins", "2026-10-01", "2026-10-03", "#dbeafe"),
              ("P2 31B-only plateau\n(LoRA, prompt levers)", "2026-10-03", "2026-10-12", "#fee2e2"),
              ("P3 small models legal\nbudget recipe", "2026-10-12", "2026-10-28", "#dcfce7"),
              ("P4 measurement +\nsmall-model prize", "2026-10-28", "2026-11-04", "#fef9c3"),
              ("P5 architecture +\ntimeouts", "2026-11-04", "2026-11-10", "#ede9fe"),
              ("P6 intel DB +\nE4B adapters", "2026-11-10", "2026-11-28", "#e0f2fe"),
              ("P7 best-of-3\n+ scorer env", "2026-11-28", "2026-12-02", "#fce7f3")]
    fig, ax = plt.subplots(figsize=(12, 4.6))
    for i, (lab, a, b, c) in enumerate(phases):
        ax.axvspan(D(a), D(b), color=c, alpha=0.8, lw=0)
        ax.text(D(a), 0.305 if i % 2 == 0 else 0.272, " " + lab, fontsize=7, va="top")   # stagger: no overlap
    for s in subs:
        d = D(s["date"][:19]); txt = f"{s['desc'] or ''} {s['url'] or ''}".lower()
        col = CE4 if "e4b" in txt else C31
        if s["score"] not in (None, ""):
            ax.scatter(d, float(s["score"]), color=col, s=34, zorder=3)
        else:
            ax.scatter(d, -0.015, marker="x", color=CRED, s=36, zorder=3)
    events = [("2026-10-03", 0.12, "v6 0.12\n(held 10 days)"), ("2026-10-10", 0.05, "edit-discipline\nLoRA 0.05"),
              ("2026-10-13", 0.15, "v6w budget\nrecipe 0.15"), ("2026-10-20", 0.18, "A3 delimiter\nfix 0.18"),
              ("2026-10-30", 0.20, "ca5 0.20\n(best public)"), ("2026-11-08", 0.01, "E4B fresh-retry\n0.01"),
              ("2026-11-30", 0.06, "E4B best-of-3\n0.06")]
    scored = [(D(s["date"][:19]), float(s["score"])) for s in subs if s["score"] not in (None, "")]
    for d, y, t in events:
        # snap the label onto the actual submission with that score nearest the logged date
        cand = [p for p in scored if abs(p[1] - y) < 1e-9]
        xy = min(cand, key=lambda p: abs((p[0] - D(d)).total_seconds())) if cand else (D(d), y)
        ax.annotate(t, xy, xytext=(0, 14), textcoords="offset points", ha="center", fontsize=7,
                    arrowprops=dict(arrowstyle="-", color=CGR, lw=0.6))
    ax.axhline(0.25, color=CGR, ls="--", lw=0.8)
    ax.text(D("2026-12-02"), 0.253, "public #1 0.25 ", color=CGR, fontsize=7, ha="right")
    ax.set_ylim(-0.03, 0.31); ax.set_ylabel("public score (k/58)"); fig.autofmt_xdate()
    ax.set_title("Board history by project phase (blue 31B, orange E4B, x = no score)")
    save(fig, "10_phase_timeline.png", "Board history by phase (paper Fig. 1)",
         "Fast start, a 10-day plateau during the 31B-only/LoRA phase, gains to ca5's 0.20 by 10-30, then a month "
         "of E4B work (intel DB, adapters, best-of-3) whose board draws stayed at 0.01-0.08.")

# 11 ---------------------------------------------------------------- model-size ladder (log L11433-11452)
fig, ax = plt.subplots(figsize=(5.6, 3.6))
sizes = ["E2B", "E4B*", "12B", "31B"]; solved = [0, 3, 3, 4]
ax.bar(sizes, solved, color=[CE4, CE4, "#059669", C31])
for i, v in enumerate(solved):
    ax.text(i, v + 0.1, f"{v}/6", ha="center")
ax.set_ylim(0, 6); ax.set_ylabel("solved (same 6 rich tasks, same prompt)")
ax.set_title("Size ladder: one variable (the model)")
ax.text(0.02, 0.92, "* E4B needed the architecture remap", transform=ax.transAxes, fontsize=7, color=CGR)
save(fig, "11_size_ladder.png", "Model-size ladder",
     "Identical v6w prompt + 6 rich tasks: 31B 4, 12B 3, E4B 3, E2B 0 (log L11433-11452). Tiny n - "
     "it showed small models were viable proxies, not that they match the 31B.")

# 12 ---------------------------------------------------------------- private vs public, every scored draw
pairs = [(num(s["score"]), num(s.get("private")), s) for s in subs if num(s["score"]) is not None
         and num(s.get("private")) is not None]
if pairs:
    fig, ax = plt.subplots(figsize=(6.2, 5.4))
    rng = np.random.default_rng(1)
    for pu, pr, s in pairs:
        jx, jy = rng.uniform(-0.004, 0.004, 2)
        ax.scatter(pu + jx, pr + jy, color=CE4 if is_e4b(s) else C31, s=34, alpha=0.75)
        if s["ref"] in SELECTED:
            ax.scatter(pu + jx, pr + jy, marker="*", color="k", s=120, zorder=5)
    b31 = [(pu, pr) for pu, pr, s in pairs if not is_e4b(s)]
    r31 = sum(p for _, p in b31) / sum(u for u, _ in b31)
    xs = np.array([0, 0.22])
    ax.plot(xs, xs, color=CGR, ls="--", lw=1, label="private = public")
    ax.plot(xs, r31 * xs, color=C31, lw=1, label=f"31B mean ratio x{r31:.2f}")
    ax.annotate("A3 hard v2\n0.18 / 0.18", (0.18, 0.18), xytext=(-60, 10), textcoords="offset points", fontsize=7,
                arrowprops=dict(arrowstyle="-", lw=0.6))
    ax.annotate("selected ca5\n0.20 -> 0.13", (0.20, 0.13), xytext=(-12, -34), textcoords="offset points",
                fontsize=7, ha="center", arrowprops=dict(arrowstyle="-", lw=0.6))
    ax.scatter([], [], color=C31, label="31B draw"); ax.scatter([], [], color=CE4, label="E4B draw")
    ax.scatter([], [], marker="*", color="k", s=80, label="selected final")
    ax.set_xlim(-0.01, 0.22); ax.set_ylim(-0.01, 0.22)
    ax.set_xlabel("public score"); ax.set_ylabel("private score"); ax.legend(fontsize=7, loc="upper left")
    ax.set_title(f"Private vs public, our {len(pairs)} scored draws")
    save(fig, "12_private_vs_public.png", "Private vs public, every draw",
         f"Private keeps about {r31:.2f} of public for the 31B and less for E4B. Within a pack, a draw's public "
         "score did not predict its private score.")

# 13 ---------------------------------------------------------------- private leaderboard distribution
import csv
lbp = O / "_leaderboard" / "lb_private.csv"
if lbp.exists():
    ps = [float(r["score"]) for r in csv.DictReader(open(lbp, encoding="utf-8"))]
    n = len(ps); c = Counter(ps); xs = sorted(c)
    fig, ax = plt.subplots(figsize=(9, 4.2))
    ax.bar(range(len(xs)), [c[x] for x in xs],
           color=[C31 if x == 0.13 else ("#059669" if x == 0.18 else "#cbd5e1") for x in xs])
    ax.set_xticks(range(len(xs))); ax.set_xticklabels([f"{x:.2f}" for x in xs])
    ax.set_yscale("log"); ax.set_ylabel("teams (log scale)"); ax.set_xlabel("private score")
    for x in (0.13, 0.18):
        hi = sum(1 for v in ps if v > x) + 1; lo = sum(1 for v in ps if v >= x)
        lab = "our final 0.13" if x == 0.13 else "A3 hard v2 0.18 (not selected)"
        ax.annotate(f"{lab}\nranks {hi:,}-{lo:,}", (xs.index(x), c[x]), xytext=(0, 18), textcoords="offset points",
                    ha="center", fontsize=7, arrowprops=dict(arrowstyle="-", lw=0.6))
    ax.set_ylim(0.8, 6000)
    ax.set_title(f"Private leaderboard, {n:,} teams: top 5% (silver) ends at rank {round(0.05 * n)}")
    save(fig, "13_private_leaderboard.png", "Private leaderboard distribution",
         "The board is compressed: 0.18 shares ranks 44-305 (inside the top 5%), 0.13 shares 3,000-4,460. One task "
         "(0.017) moves a team hundreds of places.")

# 14 ---------------------------------------------------------------- E4B best-of-3 results (log 2026-11-30..12-02)
fig, axs = plt.subplots(1, 3, figsize=(12, 3.9), gridspec_kw={"width_ratios": [1.3, 0.8, 1.2]})
diffs = [("K1", 2), ("K2", 2), ("K3", 6), ("K4", 1), ("K5", 5), ("K6", 5), ("C1", 2), ("C2", -2), ("C3", 0)]
axs[0].bar([d for d, _ in diffs], [v for _, v in diffs],
           color=[CE4 if d.startswith("K") else "#a16207" for d, _ in diffs])
for i, (_, v) in enumerate(diffs):
    axs[0].text(i, v + (0.15 if v >= 0 else -0.45), f"{v:+d}" if v else "0", ha="center", fontsize=8)
axs[0].set_ylim(-2.8, 7)
axs[0].axhline(1.0, color=CGR, ls="--", lw=0.8); axs[0].text(8.4, 1.15, "pre-registered +1.0", fontsize=7, ha="right")
axs[0].set_ylabel("best-of-3 minus baseline (tasks of 39)")
axs[0].set_title("Paired rounds: Kaggle K, Colab C\n129 vs 108, z +2.45", fontsize=9)
axs[1].bar(["baseline\nv1.1", "best-of-3\nH3P"], [19, 28], color=[CGR, CE4])
for i, v in enumerate([19, 28]):
    axs[1].text(i, v + 0.5, str(v), ha="center")
axs[1].set_ylim(0, 33); axs[1].set_ylabel("solved of 129")
axs[1].set_title("Scorer-like sandbox, 129 tasks\n1 attempt each, z +2.50", fontsize=9)
r20 = [23, 22, 24, 22, 20, 25, 23, 26, 24, 23, 24, 22, 24, 23]
cc = Counter(r20)
axs[2].bar(sorted(cc), [cc[k] for k in sorted(cc)], color=CE4)
axs[2].axvline(st.mean(r20), color="k", lw=1.2)
axs[2].text(st.mean(r20) + 0.15, max(cc.values()) - 0.3, f"mean {st.mean(r20):.1f}", fontsize=8)
axs[2].set_xlabel("solved of 49 solvable tasks"); axs[2].set_ylabel("rounds")
axs[2].yaxis.set_major_locator(matplotlib.ticker.MaxNLocator(integer=True))
axs[2].set_title("H3P repeated, 14 rounds\nsd 1.48, 0 at the time cap", fontsize=9)
save(fig, "14_best_of_3.png", "E4B best-of-3 results",
     "Locally +2.1 tasks per round over the baseline, x1.47 on all 129 public tasks in a scorer-like sandbox, "
     "and a steady 23.2 of 49 over 14 rounds. Board draws 0.06 and 0.05 public, 0.03 private.")

# 15 ---------------------------------------------------------------- environment gap (log 2026-12-02)
fig, ax = plt.subplots(figsize=(5.6, 3.4))
ax.barh(["our old env\n(subprocess)", "scorer-like\n(zbigniewkirchner)"], [74, 127], color=[CRED, "#059669"])
for i, v in enumerate([74, 127]):
    ax.text(v + 1, i, f"{v} / 129", va="center")
ax.set_xlim(0, 145); ax.set_xlabel("public tasks whose gold patch passes")
ax.set_title("Tasks our test environment could grade")
save(fig, "15_env_gap.png", "Gradable tasks: old env vs scorer-like",
     "install_test_dependencies returned early for the subprocess sandbox, so 55 public tasks could never pass. "
     "10 of best-of-3's 28 solves in the scorer-like run were on tasks we had never measured.")

# index
with open(V / "index.md", "w", encoding="utf-8") as f:
    f.write(f"# Visualizations - built {datetime.now():%Y-%m-%d %H:%M}\n\nRegenerate: `python Outputs/_viz_all.py`\n\n"
            "Four-tab HTML record: `Write-up/gemma-agent-score-record.html` "
            "(hand-maintained; its score chart is rebuilt from the submission cache by "
            "`python Write-up/_rebuild_score_svg.py`, checks: `python Write-up/_check_score_record.py`).\n\n")
    for name, title, note in made:
        f.write(f"## {title}\n![{title}]({name})\n\n{note}\n\n")
print(f"{len(made)} charts -> {V}")
# mirror into the repo-root Write-up/ folder (charts + README index; links are relative so they work unchanged)
import shutil
W = O.parent / "Write-up"; W.mkdir(exist_ok=True)
for name, _, _ in made:
    shutil.copy2(V / name, W / name)
shutil.copy2(V / "index.md", W / "README.md")
print(f"mirrored {len(made)} charts + README.md -> {W}")
