#!/usr/bin/env python3
"""Probe every feed in an OPML and record liveness, cadence and freshness.

Usage:
    python probe_feeds.py [input.opml] [output.json]

Defaults: podcasts_opml.xml -> feeds_status.json, both next to this script.
"""
import concurrent.futures as cf
import datetime
import email.utils
import json
import os
import re
import sys
import time
import urllib.request
import xml.etree.ElementTree as ET

HERE = os.path.dirname(os.path.abspath(__file__))
OPML = os.path.join(HERE, "podcasts_opml.xml")
OUT = os.path.join(HERE, "feeds_status.json")
UA = "Mozilla/5.0 (compatible; podfinder/1.0)"
ITUNES = "{http://www.itunes.com/dtds/podcast-1.0.dtd}"
ATOM = "{http://www.w3.org/2005/Atom}"
MAX_BYTES = 50 * 1024 * 1024  # same limit in enrich.py

now = time.time()


def parse_date(txt):
    """Parse RFC 2822 (RSS pubDate) and ISO 8601 (Atom) dates to a unix timestamp.

    Naive timestamps get UTC so they do not drift with the machine's timezone.
    """
    if not txt:
        return None
    txt = txt.strip()
    try:
        dt = email.utils.parsedate_to_datetime(txt)
        if dt is not None:
            if dt.tzinfo is None:
                dt = dt.replace(tzinfo=datetime.timezone.utc)
            return dt.timestamp()
    except (TypeError, ValueError, IndexError):
        pass
    # ISO 8601 fallback, used by Atom feeds: 2026-12-21T10:00:00Z, with an offset or a fraction
    iso = txt[:-1] + "+00:00" if txt.endswith(("Z", "z")) else txt
    try:
        dt = datetime.datetime.fromisoformat(iso)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=datetime.timezone.utc)
        return dt.timestamp()
    except ValueError:
        pass
    for fmt in ("%Y-%m-%dT%H:%M:%S", "%Y-%m-%d"):
        try:
            dt = datetime.datetime.strptime(txt, fmt).replace(tzinfo=datetime.timezone.utc)
            return dt.timestamp()
        except ValueError:
            continue
    return None


def parse_duration(txt):
    if not txt:
        return None
    txt = txt.strip()
    if re.fullmatch(r"\d+(\.\d+)?", txt):
        return float(txt)
    parts = [p for p in txt.split(":") if p != ""]
    try:
        parts = [int(float(p)) for p in parts]
    except Exception:
        return None
    secs = 0
    for p in parts:
        secs = secs * 60 + p
    return float(secs)


def first_text(el, *tags):
    """First non-empty text among the given tag names (RSS tags plus namespaced Atom tags)."""
    for t in tags:
        v = el.findtext(t)
        if v and v.strip():
            return v
    return None


def probe(entry):
    name, url = entry["name"], entry["url"]
    rec = {"name": name, "url": url, "status": None, "error": None,
           "items": 0, "last_pub": None, "first_pub": None, "median_dur": None,
           "feed_title": None, "last_episode": None, "bytes": 0}
    try:
        req = urllib.request.Request(url, headers={"User-Agent": UA,
                                                  "Accept": "application/rss+xml, application/xml, text/xml, */*"})
        with urllib.request.urlopen(req, timeout=25) as r:
            rec["status"] = r.status
            raw = r.read(MAX_BYTES + 1)
            rec["bytes"] = len(raw)
    except Exception as exc:  # noqa: BLE001
        rec["status"] = getattr(exc, "code", None)  # HTTPError has the code, network errors do not
        rec["error"] = f"{type(exc).__name__}: {exc}"[:200]
        return rec

    if len(raw) > MAX_BYTES:
        rec["error"] = f"feed too large: over {MAX_BYTES // 1024 // 1024} MB"
        return rec

    try:
        root = ET.fromstring(raw)
    except Exception as exc:  # noqa: BLE001
        rec["error"] = f"xml: {exc}"[:200]
        rec["items"] = len(re.findall(rb"<item[ >]", raw)) + len(re.findall(rb"<entry[ >]", raw))
        return rec

    chan = root.find("channel")
    if chan is None:
        chan = root            # Atom: the feed element itself holds the entries
    rec["feed_title"] = (first_text(chan, "title", ATOM + "title") or "").strip()[:160]

    items = chan.findall("item") or chan.findall(ATOM + "entry")
    rec["items"] = len(items)
    dates, durs = [], []
    latest = None
    for it in items:
        d = parse_date(first_text(it, "pubDate", "published", "updated",
                                  ATOM + "published", ATOM + "updated"))
        if d:
            dates.append(d)
            if latest is None or d > latest[0]:
                latest = (d, (first_text(it, "title", ATOM + "title") or "").strip()[:160])
        du = parse_duration(first_text(it, ITUNES + "duration", "duration"))
        if du:
            durs.append(du)
    if dates:
        rec["last_pub"] = max(dates)
        rec["first_pub"] = min(dates)
    if latest:
        rec["last_episode"] = latest[1]
    if durs:
        durs.sort()
        rec["median_dur"] = durs[len(durs) // 2]
    return rec


def load_opml():
    tree = ET.parse(OPML)
    out = []
    for e in tree.iter("outline"):
        u = e.get("xmlUrl")
        if u:
            out.append({"name": (e.get("text") or "").strip(), "url": u})
    return out


def main():
    global OPML, OUT
    if len(sys.argv) > 1:
        OPML = sys.argv[1]
    if len(sys.argv) > 2:
        OUT = sys.argv[2]
    entries = load_opml()
    results = []
    t0 = time.time()
    with cf.ThreadPoolExecutor(max_workers=16) as ex:
        for i, rec in enumerate(ex.map(probe, entries), 1):
            results.append(rec)
            if i % 25 == 0:
                print(f"{i}/{len(entries)}  {time.time()-t0:.0f}s", flush=True)
    with open(OUT, "w", encoding="utf-8") as fh:
        json.dump(results, fh, ensure_ascii=False, indent=1)
    print(f"done {len(results)} in {time.time()-t0:.0f}s -> {OUT}")
    failed = sum(1 for r in results if r["status"] != 200)
    if failed > len(results) / 2:
        print(f"WARNING: {failed} of {len(results)} feeds failed. Check your own connection before using the result.")


if __name__ == "__main__":
    main()
