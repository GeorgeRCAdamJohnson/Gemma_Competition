"""Wait N hours, then submit a kernel once no competition submission is PENDING (the scorer allows one pending).
Guards: never submits if a submission already exists for the current UTC day (1 per day) or if this kernel already
landed after the start of this script. Polls the wall clock (Windows sleep-safe). Gives up after --max-wait-h.

usage: python kaggle_pkg/_submit_when_clear.py <owner/slug> <message> --after-h 5 --max-wait-h 12
"""
import argparse
import datetime as dt
import time

import requests
from kaggle.api.kaggle_api_extended import KaggleApi

COMP = "gemma-4-developer-agent"
p = argparse.ArgumentParser()
p.add_argument("kernel")
p.add_argument("message")
p.add_argument("--after-h", type=float, default=5.0)
p.add_argument("--max-wait-h", type=float, default=12.0)
p.add_argument("--poll-min", type=float, default=10.0)
a = p.parse_args()
owner, slug = a.kernel.split("/", 1)
utc = lambda: dt.datetime.now(dt.timezone.utc)
start = utc()
check_at = start + dt.timedelta(hours=a.after_h)
give_up = check_at + dt.timedelta(hours=a.max_wait_h)
print(f"{start:%Y-%m-%d %H:%M} UTC start; first check {check_at:%H:%M} UTC; give up {give_up:%Y-%m-%d %H:%M} UTC", flush=True)
beat = 0.0
while utc() < check_at:
    if time.time() - beat > 1800:
        print(f"  {utc():%H:%M} UTC waiting ({(check_at - utc()).total_seconds() / 3600:.2f} h to first check)", flush=True)
        beat = time.time()
    time.sleep(30)

api = KaggleApi()
api.authenticate()
version = 1
try:
    from kagglesdk.kernels.types.kernels_api_service import ApiGetKernelRequest
    req = ApiGetKernelRequest()
    req.user_name, req.kernel_slug = owner, slug
    with api.build_kaggle_client() as c:
        version = c.kernels.kernels_api_client.get_kernel(req).metadata.current_version_number or 1
except Exception as e:
    print(f"version lookup failed ({type(e).__name__}: {e}); using v1", flush=True)


def state():
    subs = api.competition_submissions(COMP)[:10]
    now = utc()
    pending = [s for s in subs if "PENDING" in str(s.status).upper()]
    today = [s for s in subs if dt.datetime.fromisoformat(str(s.date)).replace(tzinfo=dt.timezone.utc).date() == now.date()]
    mine = [s for s in subs if slug in str(getattr(s, "url", "")) and
            dt.datetime.fromisoformat(str(s.date)).replace(tzinfo=dt.timezone.utc) >= start]
    return pending, today, mine


while True:
    try:
        pending, today, mine = state()
    except Exception as e:
        print(f"{utc():%H:%M} UTC submissions check failed ({type(e).__name__}: {str(e)[:200]})", flush=True)
        pending, today, mine = None, None, None
    if mine:
        print(f"{utc():%H:%M} UTC already landed: ref {mine[0].ref} ({mine[0].status}); stopping", flush=True)
        break
    if pending is not None:
        if pending:
            print(f"{utc():%H:%M} UTC still pending: {[(s.ref, str(s.date)) for s in pending]}", flush=True)
        elif today:
            print(f"{utc():%H:%M} UTC pending cleared, but a submission exists for today UTC "
                  f"{[(s.ref, str(s.date), str(s.status)) for s in today]}; waiting for the next UTC day", flush=True)
        else:
            print(f"{utc():%H:%M} UTC no pending, none today: submitting {a.kernel} v{version}", flush=True)
            try:
                r = api.competition_submit_code(file_name="submission.zip", message=a.message, competition=COMP,
                                                kernel=a.kernel, kernel_version=version)
                print(f"{utc():%H:%M} UTC SUBMITTED {a.kernel} v{version}: {r}", flush=True)
                break
            except requests.HTTPError as e:
                print(f"{utc():%H:%M} UTC HTTP {e.response.status_code}: {e.response.text[:400]}", flush=True)
            except Exception as e:
                print(f"{utc():%H:%M} UTC {type(e).__name__}: {str(e)[:300]}", flush=True)
    if utc() > give_up:
        print(f"{utc():%H:%M} UTC giving up (max wait reached); nothing submitted", flush=True)
        break
    nxt = time.time() + a.poll_min * 60
    while time.time() < nxt:
        time.sleep(30)
