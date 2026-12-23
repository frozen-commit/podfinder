#!/usr/bin/env python3
"""Analyse feeds_status.json: liveness buckets, cadence, duplicates, dead list.

Usage:
    python analyse.py [feeds_status.json]
"""
import json
import os
import statistics
import sys
import time

sys.stdout.reconfigure(encoding="utf-8")  # Windows before Python 3.15 cannot write emoji to a redirected file
HERE = os.path.dirname(os.path.abspath(__file__))
IN = sys.argv[1] if len(sys.argv) > 1 else os.path.join(HERE, "feeds_status.json")
recs = json.load(open(IN, encoding="utf-8"))
now = time.time()
DAY = 86400

ok = [r for r in recs if r["status"] == 200]
fail = [r for r in recs if r["status"] != 200]
nodate = [r for r in ok if not r["last_pub"]]


def age(r):
    return (now - r["last_pub"]) / DAY if r["last_pub"] else None


buckets = {"under 30 days": [], "30-90 days": [], "3-6 mo": [], "6-12 mo": [], "over 12 mo": [], "no date": []}
for r in ok:
    a = age(r)
    if a is None:
        buckets["no date"].append(r)
    elif a <= 30:
        buckets["under 30 days"].append(r)
    elif a <= 90:
        buckets["30-90 days"].append(r)
    elif a <= 182:
        buckets["3-6 mo"].append(r)
    elif a <= 365:
        buckets["6-12 mo"].append(r)
    else:
        buckets["over 12 mo"].append(r)

print(f"feeds total: {len(recs)}  ok: {len(ok)}  failed: {len(fail)}  no date: {len(nodate)}")
for k, v in buckets.items():
    print(f"  {k:14s} {len(v):4d}")
live = buckets["under 30 days"] + buckets["30-90 days"]
print(f"active (<=90 days): {len(live)}")
print(f"dead (>12 mo): {len(buckets['over 12 mo'])}")

durs = [r["median_dur"] for r in live if r["median_dur"]]
if durs:
    durs.sort()
    print(f"\nmedian length on active feeds: {statistics.median(durs)/60:.0f} min  (p10 {durs[len(durs)//10]/60:.0f}, p90 {durs[9*len(durs)//10]/60:.0f} min)")

# items per feed
it = [r["items"] for r in live]
if it:
    print(f"items per active feed: median {statistics.median(it):.0f}, min {min(it)}, max {max(it)}")

print("\n--- FAILED ---")
for r in fail:
    print(f"  {r['status']}  {r['name'][:55]:55s} {r['url'][:70]}  {r['error'] or ''}")

print("\n--- NO DATE ---")
for r in nodate:
    reason = r["error"] or ("feed without dates" if r["items"] else "no episodes")
    print(f"  {r['name'][:55]:55s} {reason}")

print("\n--- DEAD (over 12 mo) ---")
for r in sorted(buckets["over 12 mo"], key=lambda x: x["last_pub"]):
    d = time.strftime("%d/%m/%Y", time.localtime(r["last_pub"]))
    print(f"  {d}  {r['name'][:60]}")

print("\n--- 6-12 MO ---")
for r in sorted(buckets["6-12 mo"], key=lambda x: x["last_pub"]):
    d = time.strftime("%d/%m/%Y", time.localtime(r["last_pub"]))
    print(f"  {d}  {r['name'][:60]}")

print("\n--- ACTIVE, newest first ---")
for r in sorted(live, key=lambda x: -x["last_pub"]):
    d = time.strftime("%d/%m", time.localtime(r["last_pub"]))
    du = f"{r['median_dur']/60:5.0f}m" if r["median_dur"] else "    ?"
    print(f"  {d}  {du}  {r['name'][:55]:55s} {(r['last_episode'] or '')[:50]}")
