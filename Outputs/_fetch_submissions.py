"""Refresh Outputs/_submissions.json (all our submissions, public + private scores) from the Kaggle API."""
import json
import warnings
from pathlib import Path

warnings.filterwarnings("ignore")
from kaggle.api.kaggle_api_extended import KaggleApi

api = KaggleApi(); api.authenticate()
rows, page = [], ""
while True:
    subs = api.competition_submissions("gemma-4-developer-agent", page_token=page, page_size=100)
    if not subs:
        break
    for s in subs:
        g = lambda *names: next((getattr(s, n) for n in names if getattr(s, n, None) not in (None, "")), "")
        rows.append(dict(ref=g("ref"), date=str(g("date")), desc=g("description"), status=str(g("status")),
                         score=g("public_score", "publicScore"), private=g("private_score", "privateScore"),
                         err=g("error_description", "errorDescription"), url=g("url")))
    if len(subs) < 100:
        break
    page = getattr(subs, "next_page_token", "") or ""
    if not page:
        break
rows.sort(key=lambda r: r["date"])
out = Path(__file__).resolve().parent / "_submissions.json"
json.dump(rows, open(out, "w", encoding="utf-8"), indent=1)
print(len(rows), "submissions ->", out)
print(sum(1 for r in rows if r["private"] not in ("", None)), "with private scores")
