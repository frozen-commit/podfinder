#!/usr/bin/env python3
"""Second pass: pull publisher genre (itunes:category) and language for live feeds.

Usage:
    python enrich.py [feeds_status.json] [feeds_meta.json]
"""
import concurrent.futures as cf
import json
import os
import sys
import time
import urllib.request
import xml.etree.ElementTree as ET

HERE = os.path.dirname(os.path.abspath(__file__))
UA = "Mozilla/5.0 (compatible; podfinder/1.0)"
MAX_BYTES = 50 * 1024 * 1024  # same limit in probe_feeds.py
IT = "{http://www.itunes.com/dtds/podcast-1.0.dtd}"
now = time.time()


IN = sys.argv[1] if len(sys.argv) > 1 else os.path.join(HERE, "feeds_status.json")
OUT = sys.argv[2] if len(sys.argv) > 2 else os.path.join(HERE, "feeds_meta.json")
recs = json.load(open(IN, encoding="utf-8"))
targets = [r for r in recs if r["status"] == 200]


def fetch(r):
    out = dict(r)
    out["cats"], out["lang"], out["author"] = [], None, None
    try:
        req = urllib.request.Request(r["url"], headers={"User-Agent": UA})
        raw = urllib.request.urlopen(req, timeout=25).read(MAX_BYTES + 1)
        if len(raw) > MAX_BYTES:
            raise ValueError("feed too large")
        root = ET.fromstring(raw)
        chan = root.find("channel") if root.tag != "feed" else root
        if chan is None:
            chan = root
        cats = []
        for c in chan.iter(IT + "category"):
            t = c.get("text")
            if t and t not in cats:
                cats.append(t)
        out["cats"] = cats
        out["lang"] = (chan.findtext("language") or "").strip() or None
        out["author"] = (chan.findtext(IT + "author") or "").strip()[:80] or None
    except Exception as exc:  # noqa: BLE001
        out["lang"] = f"ERR {type(exc).__name__}"
    return out


res = []
t0 = time.time()
with cf.ThreadPoolExecutor(max_workers=16) as ex:
    for i, r in enumerate(ex.map(fetch, targets), 1):
        res.append(r)
        if i % 50 == 0:
            print(f"{i}/{len(targets)} {time.time()-t0:.0f}s", flush=True)
json.dump(res, open(OUT, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
print("ok", len(res))
