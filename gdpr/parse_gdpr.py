#!/usr/bin/env python3
"""Parse a Pocket Casts GDPR export (data.txt) into JSON tables and summary numbers.

Usage:
    python parse_gdpr.py [data.txt] [parsed_dir]
"""
import csv
import io
import json
import os
import re
import sys
from collections import Counter, defaultdict

sys.stdout.reconfigure(encoding="utf-8")  # Windows before Python 3.15 cannot write emoji to a redirected file
HERE = os.path.dirname(os.path.abspath(__file__))
SRC = sys.argv[1] if len(sys.argv) > 1 else os.path.join(HERE, "data.txt")
OUT = sys.argv[2] if len(sys.argv) > 2 else os.path.join(HERE, "parsed")

# what this and the other gdpr scripts read; the export has more sections and columns than these
REQUIRED = {
    "Podcasts": ("uuid", "deleted?"),
    "Episodes": ("uuid", "playing status", "played up to", "duration", "starred", "deleted?"),
    "History": ("uuid", "podcast", "title", "modified at"),
    "Up Next": ("podcast", "title"),
}
SECTIONS = {"Email changes", "Podcasts", "Episodes", "Playlists", "Devices", "Up Next",
            "History", "Folders", "Bookmarks", "Podcast Ratings"}
# these end in a free-text title and a url, and the export does not quote commas in them
FREE_TEXT = ("History", "Up Next")
YEAR_2000_MS = 946_684_800_000


def sections(text):
    """Split on a 'Name\\n-----\\n' header and return (name, csv_text).

    A dashed line can also be part of a title, so the line above it must be a known
    section name, or follow a blank line in case the export gets a new section.
    """
    lines = text.split("\n")   # splitlines() also splits on characters such as U+2028
    idx = [i for i, l in enumerate(lines) if i > 0 and re.fullmatch(r"-{5,}", l.strip())
           and (lines[i - 1].strip() in SECTIONS or (i > 1 and not lines[i - 2].strip()))]
    out = {}
    for n, a in enumerate(idx):
        name = lines[a - 1].strip()
        end = idx[n + 1] - 1 if n + 1 < len(idx) else len(lines)
        out[name] = "\n".join(lines[a + 1:end]).strip()
    return out


def rows(csv_text):
    if not csv_text.strip():
        return []
    return list(csv.DictReader(io.StringIO(csv_text)))


def free_text_rows(csv_text):
    """Read a table whose last two columns are title and url. Returns (rows, warnings).

    The export writes no quotes, so a comma in a title looks like a field separator.
    The columns before the title are split off from the left. The url starts at the
    first comma followed by http:// or https://, and everything after that is the url.
    Quotes are plain text here: the csv module would let a title that starts with a
    quote swallow the rows after it.
    """
    lines = [l for l in csv_text.split("\n") if l]
    if not lines:
        return [], []
    header = lines[0].split(",")
    fixed = len(header) - 2
    out, short, no_url, unclear = [], 0, 0, 0
    for line in lines[1:]:
        parts = line.split(",", fixed)
        if len(parts) <= fixed:
            short += 1
            continue
        rest = parts.pop()
        starts = [m.start() for m in re.finditer(r",(?=https?://)", rest, re.IGNORECASE)]
        if starts:
            title, url = rest[:starts[0]], rest[starts[0] + 1:]
            unclear += len(starts) > 1
        else:
            title, url = rest.removesuffix(","), ""     # the comma before the empty url field
            no_url += 1
        out.append(dict(zip(header, parts + [title, url])))
    warnings = [f"{n} rows {what}" for n, what in (
        (short, "are too short and were skipped"),
        (no_url, "have no http url, the whole text was used as the title"),
        (unclear, "have more than one possible start of the url, the first was used")) if n]
    return out, warnings


def check(sec):
    """Return a list of the ways the export differs from what the scripts expect."""
    problems = []
    for name, columns in REQUIRED.items():
        if name not in sec:
            problems.append(f"section '{name}' is missing, found: {', '.join(sec) or 'none'}")
            continue
        if name == "Up Next" and not sec[name]:
            continue            # an empty queue is fine, even without a header row
        found = csv.DictReader(io.StringIO(sec[name])).fieldnames or []
        missing = [c for c in columns if c not in found]
        if missing:
            problems.append(f"'{name}' has no column {', '.join(missing)}, found: {', '.join(found) or 'none'}")
        elif name in FREE_TEXT and found[-2:] != ["title", "url"]:
            problems.append(f"'{name}' does not end with the columns title, url, found: {', '.join(found)}")
    if not problems:
        hist = free_text_rows(sec["History"])[0]
        stamps = [int(h["modified at"]) for h in hist if (h["modified at"] or "").isdigit()]
        if hist and max(stamps, default=0) < YEAR_2000_MS:
            problems.append("'modified at' in 'History' is not in milliseconds")
    return problems


def main():
    text = open(SRC, encoding="utf-8-sig").read()
    sec = sections(text)
    problems = check(sec)
    if problems:
        sys.exit("The export does not look as expected, nothing was written:\n  " + "\n  ".join(problems))
    os.makedirs(OUT, exist_ok=True)
    hist, hist_warnings = free_text_rows(sec["History"])
    upnext, upnext_warnings = free_text_rows(sec["Up Next"])
    counts = {"History": len(hist), "Up Next": len(upnext)}
    print("sections:", ", ".join(f"{k} ({counts.get(k, len(rows(v)))})" for k, v in sec.items()))

    for name, warnings in (("History", hist_warnings), ("Up Next", upnext_warnings)):
        for w in warnings:
            print(f"WARNING: '{name}': {w}")
    for name in ("Podcasts", "Episodes"):
        bad = sum(1 for r in rows(sec[name]) if None in r or None in r.values())
        if bad:
            print(f"WARNING: {bad} rows in '{name}' have the wrong number of columns")

    pods = rows(sec["Podcasts"])
    eps = rows(sec["Episodes"])
    for name, data in (("podcasts", pods), ("episodes", eps), ("history", hist), ("upnext", upnext)):
        json.dump(data, open(os.path.join(OUT, f"{name}.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)

    print(f"\npodcasts: {len(pods)}  of which active {sum(1 for p in pods if p['deleted?']=='false')}")
    print(f"episodes: {len(eps)}")
    print(f"history: {len(hist)}")

    st = Counter(e["playing status"] for e in eps)
    print("\nepisode status (1 not started, 2 in progress, 3 played):")
    for k, v in sorted(st.items()):
        print(f"  status {k}: {v}")
    print(f"starred: {sum(1 for e in eps if e['starred']=='true')}")
    print(f"archived / deleted?: {sum(1 for e in eps if e['deleted?']=='true')}")

    # how far each episode was played, as a share of its duration
    buckets = Counter()
    tot_sec = 0
    for e in eps:
        try:
            dur = float(e["duration"] or 0)
            pos = float(e["played up to"] or 0)
        except ValueError:
            continue
        if dur <= 0:
            continue
        pct = min(1.0, pos / dur)
        tot_sec += pos
        if e["playing status"] == "3" or pct >= 0.95:
            buckets["finished"] += 1
        elif pct == 0:
            buckets["never started"] += 1
        elif pct < 0.15:
            buckets["under 15 pct"] += 1
        elif pct < 0.6:
            buckets["15-60 pct"] += 1
        else:
            buckets["over 60 pct"] += 1
    print("\nhow far into the episode:")
    for k, v in buckets.most_common():
        print(f"  {k}: {v}")
    print(f"total played time in the table: {tot_sec/3600:.0f} hours ({tot_sec/86400:.1f} days)")

    # history: when is the listening happening
    hours = Counter()
    years = Counter()
    days = Counter()
    for h in hist:
        try:
            ts = int(h["modified at"]) / 1000
        except (ValueError, KeyError):
            continue
        import time as _t
        lt = _t.localtime(ts)
        hours[lt.tm_hour] += 1
        years[_t.strftime("%Y", lt)] += 1
        days[_t.strftime("%a", lt)] += 1
    print("\nplays per year (history):")
    for y in sorted(years):
        print(f"  {y}: {years[y]}")
    print("\nplays per hour of the day:")
    for hh in range(24):
        bar = "#" * int(hours[hh] / 20)
        print(f"  {hh:02d}: {hours[hh]:4d} {bar}")
    print("\nplays per weekday:", dict(days.most_common()))

    # top podcasts from the history
    per_pod = Counter(h["podcast"] for h in hist)
    json.dump(per_pod.most_common(40), open(os.path.join(OUT, "top_podcasts.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print("\ntop 10 podcast uuids by number of history rows:")
    for u, n in per_pod.most_common(10):
        titles = [h["title"] for h in hist if h["podcast"] == u][:2]
        print(f"  {n:5d}  {u}  {titles[0][:45] if titles else ''}")


if __name__ == "__main__":
    main()
