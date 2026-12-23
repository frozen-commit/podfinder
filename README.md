# podfinder

A small stdlib-only Python toolkit for auditing a podcast subscription list and analysing what you actually listen to.

Two tracks, both run against local files with no API keys:

1. **Feed health** from an OPML export: which feeds are alive, how often they publish, and which ones can be dropped.
2. **Listening history** from a Pocket Casts GDPR export: per-show completion and hours, plus a per-show affinity profile and a set of "already heard" keys for a recommender.

Built for a self-hosted RSS/podcast setup (FreshRSS or similar as backend, OPML as the portable subscription list).

## Scripts

### Feed health

| Script | Input | Output |
|---|---|---|
| `probe_feeds.py` | an OPML file | `feeds_status.json`: HTTP status, item count, newest/oldest item, median duration |
| `enrich.py` | `feeds_status.json` | `feeds_meta.json`: publisher category (`itunes:category`), language, author |
| `analyse.py` | `feeds_status.json` | console report: liveness buckets, cadence, dead list, median length |
| `dom.py` | both JSON files | `feeds_dom.csv`: one verdict per feed (keep / keep? / finished series / unsubscribe / dead link / could not check / unknown) and a console summary |

### Listening history

Run these from the `gdpr/` folder. Input is the `data.txt` you get from a Pocket Casts data export.

| Script | Output |
|---|---|
| `gdpr/parse_gdpr.py` | splits `data.txt` into `parsed/podcasts.json`, `episodes.json`, `history.json`, `upnext.json` and prints summary numbers |
| `gdpr/resolve_names.py` | `podcast_names.json`: podcast uuid to name, resolved through the `pca.st` redirect slug |
| `gdpr/analyse_shows.py` | `shows_lytning.csv`: per show hours, episodes started/finished, completion percent, last played |
| `gdpr/build_affinity.py` | `affinity.json`: per-show affinity (hours, completion, last played) plus shows followed but never played |
| `gdpr/build_played.py` | `played.json`: normalised show/title keys for episodes already heard, and for the Up Next queue |
| `gdpr/build_stats_page.py` | a self-contained `site/index.html` with listening stats (no external assets) |

## Usage

```bash
# Feed health. Defaults read/write next to the script.
python probe_feeds.py my-subscriptions.opml
python enrich.py
python analyse.py
python dom.py

# Listening history
cd gdpr
python parse_gdpr.py data.txt parsed
python resolve_names.py
python analyse_shows.py
python build_affinity.py
python build_played.py
python build_stats_page.py ../site
```

The feed-health scripts and `parse_gdpr.py` take explicit input and output paths, so that data can live outside the checkout. The `build_*` scripts take an output path only. `resolve_names.py` and `analyse_shows.py` take no paths. Those five read `parsed/` and `podcast_names.json` from the `gdpr/` folder.

Feed URLs can contain a private token, and they are written to `feeds_status.json`, `feeds_meta.json` and `feeds_dom.csv` and printed by `analyse.py`. `.gitignore` covers every `.txt`, `.json`, `.csv`, `.zip`, `.xml` and `.opml` file in the repo.

The export does not quote commas in titles, so `parse_gdpr.py` has its own rule for splitting History and Up Next rows. Its tests run with `python -m unittest` from the `gdpr/` folder.

## What is deliberately not in the repo

- `genres.py`, a keyword bucket classifier. Its pattern list was tuned against one person's real subscriptions, which makes it personal data rather than tooling.
- Any OPML, GDPR export, JSON/CSV output or credential helper. Clone the repo and bring your own exports; nothing in here identifies a subscription list or a listening history.

## Notes

- Console output, CSV headers, JSON keys and the stats page are in English. The app-facing Pocket Casts field names stay as they appear in the export (`playing status`, `played up to`, `deleted?`, ...).
- Python 3, standard library only.
- Feed behaviour differs by publisher: DR's `mu/Feed` endpoints can answer 401 to plain clients, and Google News RSS links are opaque tokens that neither FreshRSS nor a readability pass can resolve into publisher URLs. Use the Google News feeds as a discovery layer and the publisher feeds for reading.
- `resolve_names.py` hits `pca.st` once per podcast uuid, with a small thread pool and its own cache file, so re-runs only fetch what is missing.

## License

MIT, see `LICENSE`.
