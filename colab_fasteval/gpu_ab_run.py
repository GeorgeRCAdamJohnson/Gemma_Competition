"""E4B arm A/B on Colab. Runs ON the GPU VM with /content/venv/bin/python (the Kaggle-matched env).

One vLLM server with the Kaggle kernel's exact VllmConfig. Rounds: every round runs EVERY arm once over the
landable task set (each arm = one `swegemma eval` pass, --concurrency 8 as on the Kaggle nodes). The arm order
rotates each round so drift (thermal, Drive, time of day) cannot favour one arm. After every pass the pass's
results are copied to Drive and /content/ab/progress.json is updated. Stops after N_ROUNDS or at DEADLINE_H.
usage: python gpu_ab_run.py [n_rounds] [deadline_hours]
"""
import json
import os
import shutil
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

import torch
import yaml
from adk_submission import VllmConfig, VllmServer, discover_adapters

try:
    from swegemma.config import ALLOWED_ADAPTER_EXTENSIONS
except Exception:
    ALLOWED_ADAPTER_EXTENSIONS = frozenset({'.safetensors', '.bin', '.pt', '.pth', '.gguf', '.ggml'})

N_ROUNDS = int(sys.argv[1]) if len(sys.argv) > 1 else 10
# multi-server on one GPU (e.g. G4 96 GB): each driver gets its own port, memory share and round range
PORT = int(os.environ.get("AB_PORT", "8000"))
UTIL = float(os.environ.get("AB_UTIL", "0.85"))
ROUND_FROM = int(os.environ.get("AB_ROUND_FROM", "1"))
DEADLINE = time.time() + float(sys.argv[2] if len(sys.argv) > 2 else 20) * 3600
WORK = Path(os.environ.get("AB_WORK", "/content/work"))  # Kaggle: /kaggle/working/work
ARMS_DIR = WORK / os.environ.get("AB_ARMS", "arms")
ARMS = sorted(p.name for p in ARMS_DIR.iterdir() if p.is_dir())
TASK_IDS = json.loads((WORK / os.environ.get("AB_TASK_FILE", "ab_tasks.json")).read_text())  # per-lane subsets
TASKS = WORK / "tasks.jsonl"
SNAPS = Path(os.environ.get("AB_SNAPS", "/content/snaps"))
OUT = Path(os.environ.get("AB_OUT", "/content/ab"))
DRIVE_OUT = Path(os.environ.get("AB_DRIVE_ROOT", "/content/drive/MyDrive/gemma_fasteval/ab_runs")) / os.environ.get("AB_TAG", "e4b_ab")
TARGET_MODEL_NAME = os.environ.get("MODEL_NAME", "gemma-4-e4b-it-qat-w4a16-ct")  # must match each arm's agent.yaml
# concurrent tasks per pass; 8 for E4B. For 31B on one GPU, lower it so per-sequence decode speed stays near the
# scorer's (~23-30 tok/s on 4xL4 TP4), or 8-minute timeouts are inflated for every arm alike.
CONC = int(os.environ.get("AB_CONC", "8"))
# optional per-arm concurrency (WORK/arm_conc.json, e.g. {"C_v11": 12, "H3_parallel": 4}) so arms that run several model
# streams per task (best-of-k) get the same GPU load as single-stream arms; arms not listed use AB_CONC
_cf = WORK / "arm_conc.json"
ARM_CONC = json.loads(_cf.read_text()) if _cf.exists() else {}
T0 = time.time()


def log(*a):
    print(f"[{(time.time() - T0) / 60:7.1f}m]", *a, flush=True)


log("arms", ARMS, "| tasks", len(TASK_IDS), "| rounds", N_ROUNDS, "| conc", CONC, "| per-arm conc", ARM_CONC)
assert len(list(SNAPS.glob("*.tgz"))) >= len(TASK_IDS)
OUT.mkdir(parents=True, exist_ok=True)

# adapters from EVERY arm on one server (previously only ARMS[0] was scanned); names must not collide
manifests = [discover_adapters(str(ARMS_DIR / a), adapter_extensions=ALLOWED_ADAPTER_EXTENSIONS) for a in ARMS]
merged = {}
for a, m in zip(ARMS, manifests):
    for name, info in m.adapters.items():
        assert name not in merged, f"adapter name {name} in two arms"
        merged[name] = info
        log("adapter", name, "from arm", a)
MANIFEST = type(manifests[0])(adapters=merged)
# LoRA serving on whenever any arm carries an adapter (the harness VllmConfig default is enable_lora=True); then
# every arm, adapter or not, runs on the same server configuration
cfg = VllmConfig(model=os.environ.get("AB_MODEL", "/content/model"), port=PORT, host='127.0.0.1', tool_call_parser='gemma4', reasoning_parser='gemma4',
                 dtype='bfloat16' if torch.cuda.is_bf16_supported() else 'auto', enable_auto_tool_choice=True,
                 enable_lora=bool(merged), tensor_parallel_size=1, startup_timeout=60 * 25, max_model_len=32768,
                 gpu_memory_utilization=UTIL, extra_args=['--served-model-name', TARGET_MODEL_NAME, '2'])
log("vLLM port", PORT, "| gpu_memory_utilization", UTIL, "| rounds", ROUND_FROM, "..", N_ROUNDS, "| lora", bool(merged))
srv = VllmServer(cfg, adapter_manifest=MANIFEST)
_orig = srv.build_env
srv.build_env = lambda: {**_orig(), 'CUDA_VISIBLE_DEVICES': os.environ.get('AB_GPU', '0')}
for arm in ARMS:  # every arm must ask for the served model, or the run silently compares the wrong thing
    declared = (ARMS_DIR / arm / "agent.yaml").read_text().split("model:", 1)[1].split()[0]
    assert declared == TARGET_MODEL_NAME, f"arm {arm} declares {declared}, server serves {TARGET_MODEL_NAME}"
log("booting vLLM ...")
srv.start()
ids = [m['id'] for m in json.load(urllib.request.urlopen(srv.base_url.rstrip('/') + '/models'))['data']]
assert TARGET_MODEL_NAME in ids, ids
assert all(any(name in i for i in ids) for name in merged), f"adapter not served: {list(merged)} vs {ids}"
log("vLLM up", srv.base_url)


def caps(agent_dir):
    raw = yaml.safe_load((agent_dir / "eval_config.yaml").read_text()) or {}
    c = raw.get("evaluation", raw) or {}
    out = []
    # timeout_seconds = the scorer's per-command timeout (HARNESS_README: evaluation.timeout_seconds ->
    # command_timeout_seconds); without it every arm silently ran at the 300 s default
    for k, flag in (("max_tool_calls", "--max-tool-calls"), ("max_time_minutes", "--max-time-minutes"),
                    ("max_turns", "--max-turns"), ("timeout_seconds", "--timeout-seconds")):
        if c.get(k) is not None:
            out += [flag, str(c[k])]
    return out


# ---- live per-task progress (like the Kaggle kernels' TASK_END lines) ---------------------------------------------
# optional WORK/task_rates.json: {task: historical control solve rate} -> "expected so far" for each pass
_rf = WORK / "task_rates.json"
RATES = json.loads(_rf.read_text()) if _rf.exists() else {}
LIVE = {"started": time.strftime("%Y-%m-%d %H:%M:%S"), "passes": {}}   # "round:arm" -> per-pass live record


def _flush_live():
    try:
        (OUT / "live.json").write_text(json.dumps(LIVE))
        DRIVE_OUT.mkdir(parents=True, exist_ok=True)
        shutil.copy(OUT / "live.json", DRIVE_OUT / "live.json")
    except Exception as e:  # noqa: BLE001
        log("live.json copy failed:", type(e).__name__, e)


def _scan(out, rnd, arm, seen, t0):
    rf = out / "task_results.jsonl"
    if not rf.exists():
        return
    key = f"{rnd}:{arm}"
    rec = LIVE["passes"].setdefault(key, {"round": rnd, "arm": arm, "done": 0, "solved": 0, "expected": 0.0,
                                          "of": len(TASK_IDS), "tasks": {}})
    for line in rf.read_text(errors="replace").splitlines():
        if not line.strip():
            continue
        try:
            r = json.loads(line)
        except Exception:
            continue
        tid = r.get("instance_id")
        if tid in seen:
            continue
        seen.add(tid)
        ok = bool(r.get("resolved"))
        rec["done"] += 1; rec["solved"] += ok; rec["expected"] += RATES.get(tid, 0.0)
        err = str(r.get("error") or "")
        rec["tasks"][tid] = {"ok": ok, "dur": round(r.get("duration_seconds") or 0), "calls": r.get("tool_calls"),
                             "patch": r.get("agent_patch_size"), "err": err[:120]}
        other = [v["tasks"].get(tid) for k, v in LIVE["passes"].items() if k != key and v["round"] == rnd]
        other = next((o for o in other if o), None)
        vs = "" if other is None else f" | other arm this round: {'OK' if other['ok'] else '--'}"
        log(f"TASK_END r{rnd} {arm} {tid:16s} {'SOLVED' if ok else 'failed'} {round(r.get('duration_seconds') or 0):4d}s "
            f"calls {r.get('tool_calls')} patch {r.get('agent_patch_size')}"
            f"{' ERR ' + err[:60] if err else ''} | pass {rec['solved']}/{rec['done']} of {rec['of']} "
            f"(expected {rec['expected']:.1f}, task rate {RATES.get(tid, float('nan')):.2f}){vs} "
            f"| {(time.time() - t0) / 60:.1f} min")
    _flush_live()


DEAD_ZERO_CALL = 2  # tasks per pass that end at the 15-min cap with 0 tool calls -> the lane's vLLM is dead


def _lane_dead(rnd, arm):
    rec = LIVE["passes"].get(f"{rnd}:{arm}", {})
    n = 0
    for v in rec.get("tasks", {}).values():
        try:
            calls = int(float(v.get("calls") or 0))
        except (TypeError, ValueError):
            calls = 0
        if calls == 0 and (v.get("dur") or 0) >= 880:
            n += 1
    return n >= DEAD_ZERO_CALL


def run_pass_live(cmd, env, out, rnd, arm, t0):
    """Popen the eval pass and log every finished task as it lands (task_results.jsonl is appended per task)."""
    errf = open(out / "eval_stderr.live.txt", "w")
    # own process group, so a dead-lane kill also stops the pass's sandboxes (they keep calling the dead server)
    proc = subprocess.Popen(cmd, env=env, cwd=str(WORK), stdout=subprocess.DEVNULL, stderr=errf, text=True,
                            start_new_session=True)
    proc.dead = False
    seen = set()
    while proc.poll() is None:
        if time.time() - t0 > 4 * 3600:
            os.killpg(proc.pid, 9)
            proc.wait()
            log(f"round {rnd} arm {arm}: pass killed after 4 h")
            break
        time.sleep(20)
        _scan(out, rnd, arm, seen, t0)
        if _lane_dead(rnd, arm):
            # 2026-11-30 Kaggle gpu2: vLLM stopped answering; 41 tasks then ran to the 15-min cap with 0 tool calls and
            # were scored as failures. Two such tasks in one pass = the server is dead: kill the pass, the caller
            # restarts vLLM and reruns the pass.
            proc.dead = True
            log(f"LANE_DEAD round {rnd} arm {arm}: >= {DEAD_ZERO_CALL} tasks hit the cap with 0 tool calls; killing the pass")
            try:
                os.killpg(proc.pid, 9)
            except ProcessLookupError:
                pass
            proc.wait()
            break
    _scan(out, rnd, arm, seen, t0)
    errf.close()
    proc.stderr = (out / "eval_stderr.live.txt").read_text(errors="replace")
    return proc


def _hard_exit_watchdog(seconds=90):
    """Smokes 4 and 7: srv.stop() hung after ALL_DONE, the driver stayed alive and the keep-alive never stopped the VM.
    Kill vLLM's process tree and hard-exit even if stop() blocks."""
    import threading

    def _go():
        log(f"watchdog: driver still alive {seconds}s after ALL_DONE; killing vLLM and exiting")
        subprocess.run("pkill -9 -f 'vllm.entrypoints' ; pkill -9 -f 'swegemma eval'", shell=True)
        os._exit(0)
    threading.Timer(seconds, _go).start()


prog_path = OUT / "progress.json"
prog = json.loads(prog_path.read_text()) if prog_path.exists() else {"passes": []}
done_keys = {(p["round"], p["arm"]) for p in prog["passes"]}
for rnd in range(ROUND_FROM, N_ROUNDS + 1):
    order = ARMS[(rnd - 1) % len(ARMS):] + ARMS[:(rnd - 1) % len(ARMS)]
    for arm in order:
        if (rnd, arm) in done_keys:
            continue
        if time.time() > DEADLINE:
            log("deadline reached; stopping")
            (OUT / "ALL_DONE").write_text("deadline " + time.strftime("%Y-%m-%d %H:%M:%S"))
            _hard_exit_watchdog()
            try:
                srv.stop()
            finally:
                os._exit(0)
        agent = ARMS_DIR / arm
        out = OUT / arm / f"round_{rnd}"
        if out.exists():
            shutil.rmtree(out)
        out.mkdir(parents=True)
        env = dict(os.environ, OPENAI_BASE_URL=srv.base_url, OPENAI_API_KEY="EMPTY")
        # AB_EVAL_WRAPPER: a script that patches the harness (e.g. scorer-like sandbox) and then runs swegemma.cli.main
        launcher = [sys.executable, os.environ["AB_EVAL_WRAPPER"]] if os.environ.get("AB_EVAL_WRAPPER") else [sys.executable, "-m", "swegemma"]
        cmd = launcher + ["eval", "--tasks", str(TASKS), "--snapshots-dir", str(SNAPS),
               "--results-dir", str(out), "--submission-dir", str(agent), "--sandbox", "subprocess",
               "--concurrency", str(ARM_CONC.get(arm, CONC)), "--display", "quiet"] + caps(agent)
        for t in TASK_IDS:
            cmd += ["--task-id", t]
        t0 = time.time()
        log(f"round {rnd} arm {arm}: start ({len(TASK_IDS)} tasks, concurrency {ARM_CONC.get(arm, CONC)})")
        p = run_pass_live(cmd, env, out, rnd, arm, t0)
        for restart in (1, 2):  # dead lane: restart vLLM and rerun this pass from scratch (at most twice)
            if not getattr(p, "dead", False):
                break
            log(f"LANE_RESTART {restart}: stopping vLLM on port {PORT}")
            try:
                srv.stop()
            except Exception as e:  # noqa: BLE001
                log("srv.stop failed:", type(e).__name__, e)
            subprocess.run(f"pkill -9 -f 'vllm.*--port {PORT}'", shell=True)
            gpu = os.environ.get("AB_GPU", "0")
            for _ in range(36):  # spawned vLLM workers can outlive the API process and keep this GPU's memory
                q = subprocess.run(f"nvidia-smi -i {gpu} --query-compute-apps=pid --format=csv,noheader",
                                   shell=True, capture_output=True, text=True).stdout.split()
                if not q:
                    break
                for pid in q:
                    subprocess.run(f"kill -9 {pid}", shell=True)
                time.sleep(5)
            log("LANE_RESTART: GPU", gpu, "processes left:", q)
            srv.start()
            log("LANE_RESTART: vLLM up again", srv.base_url)
            LIVE["passes"].pop(f"{rnd}:{arm}", None)
            shutil.rmtree(out)
            out.mkdir(parents=True)
            t0 = time.time()
            log(f"round {rnd} arm {arm}: RERUN after lane restart {restart}")
            p = run_pass_live(cmd, env, out, rnd, arm, t0)
        if getattr(p, "dead", False):
            log(f"round {rnd} arm {arm}: lane still dead after 2 restarts; stopping this driver")
            (OUT / "ALL_DONE").write_text("lane dead " + time.strftime("%Y-%m-%d %H:%M:%S"))
            _hard_exit_watchdog()
            try:
                srv.stop()
            finally:
                os._exit(3)
        (out / "eval_stderr.txt").write_text((p.stderr or "")[-20000:])
        rf = out / "task_results.jsonl"
        rows = [json.loads(l) for l in rf.read_text().splitlines() if l.strip()] if rf.exists() else []
        rec = {"round": rnd, "arm": arm, "rc": p.returncode, "seconds": round(time.time() - t0), "n": len(rows),
               "solved": sum(bool(r.get("resolved")) for r in rows),
               "rows": [{"id": r["instance_id"], "resolved": bool(r.get("resolved")), "calls": r.get("tool_calls"),
                         "llm": r.get("total_llm_calls"), "patch": r.get("agent_patch_size"),
                         "dur": r.get("duration_seconds"), "err": str(r.get("error") or "")[:160]} for r in rows]}
        prog["passes"].append(rec)
        same = [q for q in prog["passes"] if q["round"] == rnd and q["arm"] != arm]
        log(f"PASS_END r{rnd} {arm} {rec['solved']}/{rec['n']} (expected {sum(RATES.get(r['id'], 0) for r in rec['rows']):.1f})"
            + "".join(f" | {q['arm']} {q['solved']}/{q['n']}" for q in same)
            + " | cumulative " + ", ".join(f"{a} {sum(q['solved'] for q in prog['passes'] if q['arm'] == a)}"
                                           f"/{sum(q['n'] for q in prog['passes'] if q['arm'] == a)}" for a in ARMS))
        prog_path.write_text(json.dumps(prog))
        log(f"round {rnd} arm {arm}: {rec['solved']}/{rec['n']} in {rec['seconds'] / 60:.1f} min rc={p.returncode}")
        try:  # persist to Drive after EVERY pass (VM loss costs at most one pass)
            (DRIVE_OUT / arm).mkdir(parents=True, exist_ok=True)
            shutil.copytree(out, DRIVE_OUT / arm / f"round_{rnd}", dirs_exist_ok=True)
            shutil.copy(prog_path, DRIVE_OUT / "progress.json")
        except Exception as e:
            log("Drive copy failed:", type(e).__name__, e)
log("ALL ROUNDS DONE")
# 2026-11-11 fix: after the last pass the driver used to stay alive (vLLM child held it), so the chain never fired and the
# keep-alive kept an idle L4 billing for ~7 h. Now: write a done marker, stop vLLM, hard-exit.
(OUT / "ALL_DONE").write_text(time.strftime("%Y-%m-%d %H:%M:%S"))
_hard_exit_watchdog()
try:
    srv.stop()
except Exception as e:
    log("srv.stop failed:", type(e).__name__, e)
os._exit(0)
