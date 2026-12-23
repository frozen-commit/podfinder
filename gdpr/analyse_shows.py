#!/usr/bin/env python3
"""Per-show analysis of a Pocket Casts history: what gets finished and what gets dropped."""
import csv
import json
import os
import sys
import time
from collections import Counter, defaultdict

sys.stdout.reconfigure(encoding="utf-8")  # Windows before Python 3.15 cannot write emoji to a redirected file
HERE = os.path.dirname(os.path.abspath(__file__))
P = lambda n: os.path.join(HERE, "parsed", n)


def load():
    eps = {e["uuid"]: e for e in json.load(open(P("episodes.json"), encoding="utf-8"))}
    hist = json.load(open(P("history.json"), encoding="utf-8"))
    names = json.load(open(os.path.join(HERE, "podcast_names.json"), encoding="utf-8"))
    pods = json.load(open(P("podcasts.json"), encoding="utf-8"))
    return eps, hist, names, pods


def nice(slug):
    if not slug:
        return "(ukendt)"
    import urllib.parse
    return urllib.parse.unquote(slug).replace("-", " ")


def num(v, default=0.0):
    try:
        return float(v)
    except (TypeError, ValueError):
        return default


def main():
    eps, hist, names, pods = load()
    per = defaultdict(lambda: {"rows": 0, "done": 0, "partial": 0, "started": 0,
                               "secs": 0.0, "last": 0, "titles": []})
    joined = 0
    for h in hist:
        uid, pu = h["uuid"], h["podcast"]
        e = eps.get(uid)
        if not e:
            continue
        joined += 1
        d = per[pu]
        d["rows"] += 1
        pos, dur = num(e["played up to"]), num(e["duration"])
        d["secs"] += pos
        if dur > 0:
            d["started"] += 1
            if e["playing status"] == "3" or pos / dur >= 0.95:
                d["done"] += 1
            elif pos / dur >= 0.05:
                d["partial"] += 1
        try:
            d["last"] = max(d["last"], int(h["modified at"]) / 1000)
        except (TypeError, ValueError):
            pass
        if len(d["titles"]) < 2:
            d["titles"].append(h["title"])

    print(f"history rows: {len(hist)}, of which joined to the episode table: {joined}")

    rows = []
    for pu, d in per.items():
        slug = names.get(pu)
        completion = d["done"] / d["started"] if d["started"] else 0
        rows.append({
            "show": nice(slug), "slug": slug or "", "uuid": pu,
            "played": d["rows"], "started": d["started"], "finished": d["done"],
            "partial": d["partial"], "finished_pct": round(100 * completion),
            "hours": round(d["secs"] / 3600, 1),
            "last": time.strftime("%d/%m/%Y", time.localtime(d["last"])) if d["last"] else "",
        })
    rows.sort(key=lambda r: -r["hours"])

    with open(os.path.join(HERE, "shows_lytning.csv"), "w", encoding="utf-8-sig", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0].keys()), delimiter=";")
        w.writeheader()
        w.writerows(rows)

    tot_h = sum(r["hours"] for r in rows)
    print(f"shows with listening: {len(rows)}  total {tot_h:.0f} hours")

    print("\nTOP 15 BY HOURS (show, hours, episodes, finished pct, last):")
    for r in rows[:15]:
        print(f"  {r['show'][:42]:42s} {r['hours']:6.1f} h  {r['played']:4d} eps  {r['finished_pct']:3d}%  {r['last']}")

    print("\nTOP 15 BY FINISHED EPISODES:")
    for r in sorted(rows, key=lambda r: -r["finished"])[:15]:
        print(f"  {r['show'][:42]:42s} {r['finished']:4d} finished of {r['started']:4d} started  {r['finished_pct']:3d}%")

    dropped = [r for r in rows if r["started"] >= 5 and r["finished_pct"] <= 25]
    dropped.sort(key=lambda r: -r["started"])
    print(f"\nDROPPED (5+ started, under 25 pct finished), {len(dropped)} shows:")
    for r in dropped[:12]:
        print(f"  {r['show'][:42]:42s} {r['started']:3d} started, {r['finished']:2d} finished ({r['finished_pct']}%)  last {r['last']}")

    played = {r["uuid"] for r in rows}
    never = [p for p in pods if p["uuid"] not in played]
    print(f"\nfollowed without a single play: {len(never)} of {len(pods)}")
    print(f"active follows right now: {sum(1 for p in pods if p['deleted?'] == 'false')}")
    print(f"unsubscribed over time: {sum(1 for p in pods if p['deleted?'] == 'true')}")

    # year by year
    yr = Counter()
    yr_h = defaultdict(float)
    for h in hist:
        try:
            y = time.strftime("%Y", time.localtime(int(h["modified at"]) / 1000))
        except (TypeError, ValueError):
            continue
        yr[y] += 1
        e = eps.get(h["uuid"])
        if e:
            yr_h[y] += num(e["played up to"]) / 3600
    print("\nyear: plays / hours")
    for y in sorted(yr):
        print(f"  {y}: {yr[y]:5d} / {yr_h[y]:6.0f} h")


if __name__ == "__main__":
    main()
