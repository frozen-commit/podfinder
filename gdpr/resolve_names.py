#!/usr/bin/env python3
"""Resolve a Pocket Casts podcast uuid to a name via the pca.st redirect.

pca.st/podcast/<uuid> answers 302 with Location https://pocketcasts.com/podcast/<slug>/<uuid>.
The slug is the name in URL form, which is enough for reporting and for matching
against an OPML file.
"""
import concurrent.futures as cf
import json
import os
import re
import time
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
PODS = os.path.join(HERE, "parsed", "podcasts.json")
OUT = os.path.join(HERE, "podcast_names.json")
UA = "Mozilla/5.0 (compatible; podfinder/1.0)"


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


opener = urllib.request.build_opener(NoRedirect)


def resolve(uuid):
    url = f"https://pca.st/podcast/{uuid}"
    try:
        req = urllib.request.Request(url, headers={"User-Agent": UA})
        opener.open(req, timeout=15)
        return uuid, None
    except urllib.error.HTTPError as exc:
        loc = exc.headers.get("Location") or ""
        m = re.search(r"/podcast/([^/]+)/" + re.escape(uuid), loc)
        return uuid, (m.group(1) if m else None)
    except Exception:
        return uuid, None


def main():
    pods = json.load(open(PODS, encoding="utf-8"))
    uuids = [p["uuid"] for p in pods]
    out = {}
    if os.path.exists(OUT):
        out = json.load(open(OUT, encoding="utf-8"))
    todo = [u for u in uuids if u not in out]
    print(f"{len(uuids)} podcasts, {len(todo)} still missing a name")
    t0 = time.time()
    with cf.ThreadPoolExecutor(max_workers=12) as ex:
        for i, (u, slug) in enumerate(ex.map(resolve, todo), 1):
            out[u] = slug
            if i % 100 == 0:
                print(f"  {i}/{len(todo)} {time.time()-t0:.0f}s", flush=True)
    json.dump(out, open(OUT, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    got = sum(1 for v in out.values() if v)
    print(f"done: {got}/{len(out)} names found")


if __name__ == "__main__":
    main()
