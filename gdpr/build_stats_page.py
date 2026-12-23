#!/usr/bin/env python3
"""Build a one-page listening statistics site from a Pocket Casts GDPR export.

Writes a self-contained index.html (no external assets) into the output folder.
Source: the parsed GDPR export (data.txt turned into JSON by parse_gdpr.py, with
show names resolved by resolve_names.py).

Usage:
    python build_stats_page.py [output_dir]
"""
import html
import json
import os
import sys
import time
from collections import Counter, defaultdict

HERE = os.path.dirname(os.path.abspath(__file__))
PARSED = os.path.join(HERE, "parsed")
OUT_DIR = sys.argv[1] if len(sys.argv) > 1 else os.path.join(HERE, "site")
OUT = os.path.join(OUT_DIR, "index.html")


def fmt(n):
    return f"{n:,.0f}".replace(",", ".")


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
    import urllib.parse

    per = defaultdict(lambda: {"secs": 0.0, "started": 0, "done": 0, "last": 0})
    years = Counter()
    year_secs = defaultdict(float)
    hours = Counter()
    days = Counter()
    for h in hist:
        e = eps.get(h["uuid"])
        if not e:
            continue
        d = per[h["podcast"]]
        pos, dur = num(e.get("played up to")), num(e.get("duration"))
        d["secs"] += pos
        year_secs[time.strftime("%Y", time.localtime(int(h["modified at"]) / 1000))] += pos / 3600
        years[time.strftime("%Y", time.localtime(int(h["modified at"]) / 1000))] += 1
        if dur > 0:
            d["started"] += 1
            if e.get("playing status") == "3" or pos / dur >= 0.95:
                d["done"] += 1
        ts = int(h["modified at"]) / 1000
        lt = time.localtime(ts)
        hours[lt.tm_hour] += 1
        days[time.strftime("%a", lt)] += 1
        d["last"] = max(d["last"], ts)

    rows = []
    for uuid, d in per.items():
        slug = urllib.parse.unquote(names.get(uuid) or "")
        rows.append({
            "show": slug.replace("-", " ") or uuid,  # keep the hours when the name is missing
            "hours": d["secs"] / 3600,
            "eps": d["started"],
            "done": d["done"],
            "pct": round(100 * d["done"] / d["started"]) if d["started"] else 0,
            "last": time.strftime("%d/%m/%Y", time.localtime(d["last"])) if d["last"] else "",
        })
    rows.sort(key=lambda r: -r["hours"])

    total_h = sum(r["hours"] for r in rows)
    total_eps = sum(r["done"] for r in rows)
    total_started = sum(r["eps"] for r in rows)
    never = len([p for p in pods if not per.get(p["uuid"])])
    active = sum(1 for p in pods if p["deleted?"] == "false")

    def bars(pairs, unit="", width=100):
        top = max([v for _, v in pairs] or [1])
        out = []
        for label, val in pairs:
            pct = round(100 * val / top) if top else 0
            out.append(
                f'<div class="row"><span class="lbl">{html.escape(str(label))}</span>'
                f'<span class="bar"><i style="width:{pct}%"></i></span>'
                f'<span class="val">{fmt(val)}{unit}</span></div>')
        return "\n".join(out)

    ypairs = [(y, round(year_secs[y])) for y in sorted(year_secs)]
    years = sorted(year_secs)
    span = (int(years[-1]) - int(years[0]) + 1) if years else 0
    title = f"{span} years of podcasts"
    hpairs = [(f"{h:02d}", hours[h]) for h in range(24)]
    order = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]
    dpairs = [({"Mon": "Monday", "Tue": "Tuesday", "Wed": "Wednesday", "Thu": "Thursday",
                "Fri": "Friday", "Sat": "Saturday", "Sun": "Sunday"}[d], days[d]) for d in order]

    top_rows = "\n".join(
        f"<tr><td>{i}</td><td>{html.escape(r['show'])}</td><td class='n'>{r['hours']:.0f}</td>"
        f"<td class='n'>{r['done']}</td><td class='n'>{r['pct']}%</td><td class='n'>{r['last']}</td></tr>"
        for i, r in enumerate(rows[:20], 1))

    doc = f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>{title}</title>
<style>
:root{{--bg:#12151a;--card:#1a1f27;--fg:#e6e9ee;--mut:#8b95a5;--acc:#4f9cf9}}
*{{box-sizing:border-box}}
body{{margin:0;background:var(--bg);color:var(--fg);font:15px/1.5 system-ui,-apple-system,Segoe UI,Roboto,sans-serif}}
.wrap{{max-width:900px;margin:0 auto;padding:28px 18px 60px}}
h1{{font-size:24px;margin:0 0 4px}}
.sub{{color:var(--mut);margin:0 0 24px}}
.cards{{display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:12px;margin-bottom:26px}}
.card{{background:var(--card);border-radius:14px;padding:14px 16px}}
.card b{{display:block;font-size:26px;line-height:1.2}}
.card span{{color:var(--mut);font-size:13px}}
h2{{font-size:16px;margin:28px 0 10px;color:var(--mut);text-transform:uppercase;letter-spacing:.06em}}
.row{{display:flex;align-items:center;gap:10px;margin:3px 0}}
.lbl{{width:64px;color:var(--mut);font-variant-numeric:tabular-nums;font-size:13px}}
.bar{{flex:1;background:#232a34;border-radius:6px;height:14px;overflow:hidden}}
.bar i{{display:block;height:100%;background:linear-gradient(90deg,#3f7fd6,#4f9cf9)}}
.val{{width:78px;text-align:right;color:var(--mut);font-variant-numeric:tabular-nums;font-size:13px}}
table{{width:100%;border-collapse:collapse;font-size:14px}}
th,td{{text-align:left;padding:7px 8px;border-bottom:1px solid #232a34}}
th{{color:var(--mut);font-weight:500;font-size:12px;text-transform:uppercase;letter-spacing:.05em}}
td.n{{text-align:right;font-variant-numeric:tabular-nums}}
.note{{color:var(--mut);font-size:13px;margin-top:26px}}
</style></head><body><div class="wrap">
<h1>{title}</h1>
<p class="sub">From a Pocket Casts GDPR export: everything played since {years[0] if years else '?'}.</p>
<div class="cards">
  <div class="card"><b>{fmt(total_h)}</b><span>hours listened</span></div>
  <div class="card"><b>{fmt(total_eps)}</b><span>episodes finished</span></div>
  <div class="card"><b>{len(rows)}</b><span>shows with listening</span></div>
  <div class="card"><b>{active}</b><span>followed right now</span></div>
  <div class="card"><b>{never}</b><span>followed, never played</span></div>
</div>
<h2>Hours per year</h2>
{bars(ypairs, " h")}
<h2>Time of day</h2>
{bars(hpairs)}
<h2>Weekdays</h2>
{bars(dpairs)}
<h2>Top 20 shows</h2>
<table><thead><tr><th>#</th><th>Show</th><th class="n">Hours</th><th class="n">Played</th><th class="n">Finished</th><th class="n">Last</th></tr></thead>
<tbody>{top_rows}</tbody></table>
<p class="note">Almost everything that was started got finished: {fmt(total_eps)} of {fmt(total_started)} started episodes were played to the end.
The numbers cover the episodes still present in the Pocket Casts database. Episodes that were cleaned up are not included.</p>
</div></body></html>
"""
    os.makedirs(OUT_DIR, exist_ok=True)
    with open(OUT, "w", encoding="utf-8") as fh:
        fh.write(doc)
    print(f"wrote {OUT} ({os.path.getsize(OUT)//1024} kB): {total_h:.0f} h, {len(rows)} shows")


if __name__ == "__main__":
    main()
