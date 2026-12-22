#!/usr/bin/env python3
"""Build a list of already-played episodes from a Pocket Casts GDPR export.

The History table carries the episode title and podcast uuid for everything that
was played, so it is the base. Keys are normalised (lowercase, ae/oe/aa folded,
non-alphanumeric stripped) so titles can be matched against other sources. The
show key is the slug from podcast_names.json.

Usage:
    python build_played.py [output.json]
"""
import json
import os
import sys
import re
import urllib.parse

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = sys.argv[1] if len(sys.argv) > 1 else os.path.join(HERE, "played.json")


def slug(t):
    t = (t or "").lower().strip()
    t = re.sub(r"[^0-9a-zæøåäöü ]+", "", t)
    return re.sub(r"\s+", "-", t)


def norm(t):
    t = (t or "").lower()
    for a, b in (("æ", "ae"), ("ø", "oe"), ("å", "aa")):
        t = t.replace(a, b)
    return re.sub(r"[^a-z0-9]+", "", t)


def main():
    hist = json.load(open(os.path.join(HERE, "parsed", "history.json"), encoding="utf-8"))
    names = json.load(open(os.path.join(HERE, "podcast_names.json"), encoding="utf-8"))
    eps = {e["uuid"]: e for e in json.load(open(os.path.join(HERE, "parsed", "episodes.json"), encoding="utf-8"))}

    rows = []
    for h in hist:
        show = urllib.parse.unquote(names.get(h["podcast"]) or "")
        title = h.get("title") or ""
        if not title:
            continue
        e = eps.get(h["uuid"]) or {}
        rows.append({
            "show_key": slug(show),
            "title_key": norm(title),
            "status": e.get("playing status"),
            "pos": e.get("played up to"),
            "dur": e.get("duration"),
            "show": show,
            "title": title,
        })

    # actually played only: status 3 or almost to the end
    played = []
    for r in rows:
        try:
            pos, dur = float(r["pos"] or 0), float(r["dur"] or 0)
        except ValueError:
            pos, dur = 0.0, 0.0
        if r["status"] == "3" or (dur > 0 and pos / dur >= 0.9):
            played.append(r)

    # The queue (Up Next): episodes queued but not played yet.
    # They should not be suggested again, but they are not "played" either.
    queued = []
    try:
        up = json.load(open(os.path.join(HERE, "parsed", "upnext.json"), encoding="utf-8"))
        for u in up:
            show = urllib.parse.unquote(names.get(u.get("podcast")) or "")
            queued.append({"show_key": slug(show), "title_key": norm(u.get("title") or ""),
                           "show": show, "title": u.get("title") or ""})
    except FileNotFoundError:
        pass

    json.dump({"generated": int(__import__("time").time()), "played": played, "queued": queued},
              open(OUT, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    shows = len({p["show_key"] for p in played})
    print(f"wrote {OUT}: {len(played)} played episodes across {shows} shows (of {len(rows)} history rows)")
    print(f"  plus {len(queued)} episodes in Up Next, queued but not played yet")


if __name__ == "__main__":
    main()
