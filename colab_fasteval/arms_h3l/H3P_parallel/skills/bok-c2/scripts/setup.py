"""bok setup: create N private git worktrees _c1.._cN of the repo (at the baseline commit) for the parallel fixers,
copy untracked files (harness conftest/stubs, snapshot extras) into each, hide the copies from every diff
(.git/info/exclude), then HIDE THE ROOT: delete the root's tracked files from the working tree, so the only source
files a fixer can read or edit are inside the copies (E4B does not follow path rules in prompts: smoke 2026-11-28).
choose.py restores the root before the chosen patch is applied. Idempotent.
Env BOK_NO_HIDE=1 (used by the gate's fallback when setup never ran): make the copies but leave the root as is."""
import json
import os
import re
import shutil
import subprocess

N = 3
HIDE = False  # builder sets False for arms whose fixers only edit through the branch skill


def run(cmd, cwd):
    r = subprocess.run(cmd, shell=True, cwd=cwd, capture_output=True, text=True, timeout=300)
    return r.returncode, (r.stdout or "") + (r.stderr or "")


def find_root():
    cands = [p for p in os.environ.get("PYTHONPATH", "").split(os.pathsep) if p] + ["/workspace"]
    home = os.environ.get("HOME", "")
    if home:
        cands.append(os.path.join(os.path.dirname(home.rstrip("/")), "workspace"))
    d = os.path.abspath(os.getcwd())
    while d and d != "/":
        cands.append(os.path.join(d, "workspace"))
        d = os.path.dirname(d)
    for c in cands:
        try:
            rc, out = run("git rev-parse --show-toplevel", c)
            top = out.strip().splitlines()[0] if rc == 0 and out.strip() else ""
            if top:
                return os.path.dirname(top) if re.search(r"[\\/]_c\d+$", top) else top
        except Exception:
            pass
    return cands[0]


def state_dir():
    d = os.path.join(os.environ.get("HOME") or "/tmp", ".bok")
    os.makedirs(d, exist_ok=True)
    return d


def locked(fn):
    """Parallel fixers may all create the copies at once (first edit of each branch); serialize with an O_EXCL lock."""
    import time
    path = os.path.join(state_dir(), "setup.lock")
    for _ in range(900):
        try:
            fd = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
            break
        except FileExistsError:
            try:
                if time.time() - os.path.getmtime(path) > 240:
                    os.unlink(path)
                    continue
            except OSError:
                pass
            time.sleep(0.2)
    else:
        fd = None
    try:
        return fn()
    finally:
        if fd is not None:
            os.close(fd)
            try:
                os.unlink(path)
            except OSError:
                pass


def main():
    return locked(_main)


def _main():
    root = find_root()
    st_path = os.path.join(state_dir(), "setup.json")
    st = json.load(open(st_path)) if os.path.exists(st_path) else {}
    rc, _ = run("git rev-parse -q --verify _swegemma_baseline", root)
    base = "_swegemma_baseline" if rc == 0 else "HEAD"
    rc, ex = run("git rev-parse --git-path info/exclude", root)
    exclude = os.path.join(root, ex.strip()) if not os.path.isabs(ex.strip()) else ex.strip()
    os.makedirs(os.path.dirname(exclude), exist_ok=True)
    cur = open(exclude).read() if os.path.exists(exclude) else ""
    add = "".join("/_c%d/\n" % i for i in range(1, N + 1) if "/_c%d/" % i not in cur)
    if add:
        with open(exclude, "a") as f:
            f.write(("\n" if cur and not cur.endswith("\n") else "") + add)
    if "untracked" not in st:
        rc, others = run("git ls-files --others --exclude-standard", root)
        st["untracked"] = [p for p in others.splitlines() if p and not re.match(r"_c\d+/", p)]
    made = []
    for i in range(1, N + 1):
        c = os.path.join(root, "_c%d" % i)
        if not os.path.isdir(c):
            rc, out = run("git worktree add --detach _c%d %s" % (i, base), root)
            if rc != 0:
                rc, out = run("git worktree prune && git worktree add -f --detach _c%d %s" % (i, base), root)
            if rc != 0:
                print("SETUP_ERROR _c%d: %s" % (i, out[-400:]))
                continue
        for p in st["untracked"]:
            s, t = os.path.join(root, p), os.path.join(c, p)
            if os.path.isfile(s) and not os.path.exists(t):
                os.makedirs(os.path.dirname(t), exist_ok=True)
                shutil.copy2(s, t)
        made.append("_c%d" % i)
    hidden = st.get("hidden", False)
    if HIDE and len(made) == N and not hidden and os.environ.get("BOK_NO_HIDE") != "1":
        rc, out = run("git diff --name-only %s" % base, root)
        dirty = [n for n in out.splitlines() if n.strip()]
        if not dirty:  # never hide a root that already carries edits (a fixer ran before setup)
            rc, files = run("git ls-files", root)
            for p in files.splitlines():
                fp = os.path.join(root, p)
                if p and not re.match(r"_c\d+/", p) and os.path.lexists(fp) and not os.path.isdir(fp):
                    os.unlink(fp)
            hidden = True
    st.update(base=base, hidden=hidden, n=N)
    json.dump(st, open(st_path, "w"))
    print("READY: private copies %s (base %s, %d untracked files copied); repository root %s"
          % (" ".join(made), base, len(st["untracked"]),
             "HIDDEN - work only inside your copy" if hidden else "left as is"))


if __name__ == "__main__":
    try:
        main()
    except Exception as e:
        print("SETUP_ERROR %s: %s" % (type(e).__name__, e))
