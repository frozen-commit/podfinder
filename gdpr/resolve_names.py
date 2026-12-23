#!/usr/bin/env python3
"""Resolve a Pocket Casts podcast uuid to a name via the pca.st redirect.

pca.st/podcast/<uuid> answers 302 with Location https://pocketcasts.com/podcast/<slug>/<uuid>.
The slug is the name in URL form, which is enough for reporting and for matching
against an OPML file.

Only names that were found are cached, so a failed lookup is tried again next run.
"""
import concurrent.futures as cf
import json
import os
import re
import time
import urllib.request
from collections import Counter

HERE = os.path.dirname(os.path.abspath(__file__))
PODS = os.path.join(HERE, "parsed", "podcasts.json")
OUT = os.path.join(HERE, "podcast_names.json")
UA = "Mozilla/5.0 (compatible; podfinder/1.0)"


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


opener = urllib.request.build_opener(NoRedirect)


def resolve(uuid):
    """Return (uuid, slug, None), or (uuid, None, reason) when no name was found."""
    url = f"https://pca.st/podcast/{uuid}"
    try:
        req = urllib.request.Request(url, headers={"User-Agent": UA})
        with opener.open(req, timeout=15) as r:
            return uuid, None, f"HTTP {r.status} without a redirect"
    except urllib.error.HTTPError as exc:
        loc = exc.headers.get("Location") or ""
        m = re.search(r"/podcast/([^/]+)/" + re.escape(uuid), loc)
        if m:
            return uuid, m.group(1), None
        return uuid, None, f"HTTP {exc.code}" + (" with an unexpected redirect" if loc else "")
    except Exception as exc:  # noqa: BLE001
        return uuid, None, type(exc).__name__


def main():
    pods = json.load(open(PODS, encoding="utf-8"))
    uuids = [p["uuid"] for p in pods]
    out = {}
    if os.path.exists(OUT):
        out = json.load(open(OUT, encoding="utf-8"))
    out = {u: s for u, s in out.items() if s}
    todo = [u for u in uuids if u not in out]
    print(f"{len(uuids)} podcasts, {len(todo)} still missing a name")
    failed = Counter()
    t0 = time.time()
    with cf.ThreadPoolExecutor(max_workers=12) as ex:
        for i, (u, slug, reason) in enumerate(ex.map(resolve, todo), 1):
            if slug:
                out[u] = slug
            else:
                failed[reason] += 1
            if i % 100 == 0:
                print(f"  {i}/{len(todo)} {time.time()-t0:.0f}s", flush=True)
    json.dump(out, open(OUT, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print(f"done: {sum(1 for u in uuids if u in out)}/{len(uuids)} names found")
    for reason, n in failed.most_common():
        print(f"  failed: {n} x {reason} (tried again next run)")


if __name__ == "__main__":
    main()
