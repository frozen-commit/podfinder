#!/usr/bin/env python3
"""Build affinity.json from a Pocket Casts GDPR export.

Per show: hours listened, share of started episodes finished, and when it was
last played. Useful as a show-affinity signal when scoring or sorting feeds, so
a list leans toward what is actually listened to and not only toward category.

Usage:
    python build_affinity.py [output.json]
"""
import json
import os
import sys
import urllib.parse
import time
from collections import defaultdict

sys.stdout.reconfigure(encoding="utf-8")  # Windows before Python 3.15 cannot write emoji to a redirected file
HERE = os.path.dirname(os.path.abspath(__file__))
PARSED = os.path.join(HERE, "parsed")
OUT = sys.argv[1] if len(sys.argv) > 1 else os.path.join(HERE, "affinity.json")


def num(v):
    try:
        return float(v)
    except (TypeError, ValueError):
        return 0.0


def main():
    eps = {e["uuid"]: e for e in json.load(open(os.path.join(PARSED, "episodes.json"), encoding="utf-8"))}
    hist = json.load(open(os.path.join(PARSED, "history.json"), encoding="utf-8"))
    names = json.load(open(os.path.join(HERE, "podcast_names.json"), encoding="utf-8"))
    pods = json.load(open(os.path.join(PARSED, "podcasts.json"), encoding="utf-8"))

    per = defaultdict(lambda: {"secs": 0.0, "started": 0, "done": 0, "last": 0})
    for h in hist:
        e = eps.get(h["uuid"])
        if not e:
            continue
        d = per[h["podcast"]]
        d["secs"] += num(e["played up to"])
        if num(e["duration"]) > 0:
            d["started"] += 1
            if e["playing status"] == "3" or num(e["played up to"]) / num(e["duration"]) >= 0.95:
                d["done"] += 1
        try:
            d["last"] = max(d["last"], int(h["modified at"]) / 1000)
        except (TypeError, ValueError):
            pass

    shows = {}
    for uuid, d in per.items():
        slug = urllib.parse.unquote(names.get(uuid) or uuid)  # keep the hours when the name is missing
        cur = shows.setdefault(slug, {"hours": 0.0, "started": 0, "done": 0, "last": 0})
        cur["hours"] += d["secs"] / 3600
        cur["started"] += d["started"]
        cur["done"] += d["done"]
        cur["last"] = max(cur["last"], d["last"])

    for slug, d in shows.items():
        d["completion"] = round(d["done"] / d["started"], 3) if d["started"] else 0.0
        d["last"] = time.strftime("%Y-%m-%d", time.localtime(d["last"])) if d["last"] else ""

    # shows followed but never played: penalise them when scoring
    unplayed = []
    for p in pods:
        slug = urllib.parse.unquote(names.get(p["uuid"]) or p["uuid"])
        if slug not in shows:
            unplayed.append({"slug": slug, "deleted": p["deleted?"] == "true"})

    payload = {
        "generated": int(time.time()),
        "source": "Pocket Casts GDPR export",
        "shows": shows,
        "unplayed": unplayed,
    }
    json.dump(payload, open(OUT, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print(f"wrote {OUT}: {len(shows)} shows with listening, {len(unplayed)} followed without a play")
    top = sorted(shows.items(), key=lambda kv: -kv[1]["hours"])[:5]
    for slug, d in top:
        print(f"  {slug[:45]:45s} {d['hours']:6.1f} h  {d['completion']*100:3.0f}%  last {d['last']}")


if __name__ == "__main__":
    main()
