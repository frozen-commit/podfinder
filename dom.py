#!/usr/bin/env python3
"""Build the pruning report: a CSV with one verdict per feed, plus a console summary.

Usage:
    python dom.py [feeds_status.json] [feeds_meta.json] [feeds_dom.csv]
"""
import csv
import json
import os
import sys
import time
from collections import Counter

sys.stdout.reconfigure(encoding="utf-8")  # Windows before Python 3.15 cannot write emoji to a redirected file
HERE = os.path.dirname(os.path.abspath(__file__))
STATUS = sys.argv[1] if len(sys.argv) > 1 else os.path.join(HERE, "feeds_status.json")
META = sys.argv[2] if len(sys.argv) > 2 else os.path.join(HERE, "feeds_meta.json")
OUT = sys.argv[3] if len(sys.argv) > 3 else os.path.join(HERE, "feeds_dom.csv")
meta = {r["url"]: r for r in json.load(open(META, encoding="utf-8"))}
recs = json.load(open(STATUS, encoding="utf-8"))
now = time.time()
DAY = 86400


def days(r):
    return int((now - r["last_pub"]) / DAY) if r["last_pub"] else None


rows = []
for r in recs:
    m = meta.get(r["url"], {})
    d = days(r)
    cats = m.get("cats") or []
    lang = (m.get("lang") or "")
    if r["status"] in (404, 410):
        verdict, why = "dead link", (r["error"] or "")[:80]
    elif r["status"] != 200:
        # 401, 429, 5xx, timeouts and DNS errors say nothing about whether the feed is alive
        verdict, why = "could not check", (r["error"] or f"HTTP {r['status']}")[:80]
    elif r["error"]:
        verdict, why = "unknown", r["error"][:80]
    elif not r["items"]:
        verdict, why = "unknown", "no episodes"
    elif d is None:
        verdict, why = "unknown", "feed without dates"
    elif d <= 90:
        verdict, why = "keep", f"active, last episode {d} days ago"
    elif d <= 365:
        verdict, why = "keep?", f"thin, last episode {d} days ago"
    else:
        # a DR limited series that finished vs an abandoned show
        if "api.dr.dk" in r["url"] and d > 400:
            verdict, why = "finished series", f"DR series, ended {d//365} years ago"
        else:
            verdict, why = "unsubscribe", f"dead for {d//30} months"
    rows.append({
        "name": r["name"], "status": r["status"], "last_episode": time.strftime("%d/%m/%Y", time.localtime(r["last_pub"])) if r["last_pub"] else "",
        "days_since": d if d is not None else "", "items": r["items"],
        "median_min": round(r["median_dur"] / 60) if r["median_dur"] else "",
        "category": cats[0] if cats else "", "language": lang[:5],
        "verdict": verdict, "reason": why, "url": r["url"],
    })

rows.sort(key=lambda x: (x["verdict"] != "unsubscribe", x["days_since"] if isinstance(x["days_since"], int) else -1), reverse=False)
with open(OUT, "w", encoding="utf-8-sig", newline="", errors="replace") as fh:
    w = csv.DictWriter(fh, fieldnames=list(rows[0].keys()), delimiter=";")
    w.writeheader()
    w.writerows(rows)

c = Counter(r["verdict"] for r in rows)
print(dict(c))
print()
live = [r for r in rows if r["verdict"] == "keep"]
lc = Counter(r["category"] or "no category" for r in live)
print("ALIVE (<=90 days) per publisher category:")
for k, n in lc.most_common():
    print(f"  {n:4d}  {k}")
print()
for heading, verdict in (("DEAD LINKS (404 or 410):", "dead link"),
                         ("COULD NOT CHECK (other errors, may be alive):", "could not check")):
    print(heading)
    for r in rows:
        if r["verdict"] == verdict:
            print(f"   {r['name'][:50]:50s} {r['reason'][:60]}")
    print()
unsub = [r for r in rows if r["verdict"] == "unsubscribe"]
print(f"Unsubscribe candidates: {len(unsub)}")
for r in sorted(unsub, key=lambda x: x["days_since"], reverse=True)[:40]:
    print(f"   {r['last_episode']}  {r['name'][:55]}")
