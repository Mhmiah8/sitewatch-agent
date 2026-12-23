# SiteWatch Agent

[![CI](https://github.com/Mhmiah8/sitewatch-agent/actions/workflows/ci.yml/badge.svg)](https://github.com/Mhmiah8/sitewatch-agent/actions/workflows/ci.yml)

An autonomous Python agent that watches websites for **popup degradation**: cookie walls, newsletter modals, paywalls, chat widgets and ad interstitials that creep in and cover more of the page over time.

It can build its own watch list from [FMHY](https://fmhy.net), a community-run index of free sites and tools, then rank the listed sites by how much their popups have worsened.

Every round it loads each site in a headless browser, finds the overlays, classifies them, compares the result with the site's own history, and raises an alert (optionally explained by an LLM) when things get worse.

## How it works

```
watch list ──► Playwright scan ──► overlay finder ──► vector-search classifier ──► SQLite history
                                                                                      │
                        alert / webhook ◄── LLM or rule-based explanation ◄── baseline comparison
```

- **Detection (Playwright):** loads the page at 1280×800, waits for delayed popups, then finds visible dialogs (`role=dialog`, `aria-modal`, `<dialog open>`) and fixed/sticky overlays, recording how much of the viewport each covers. Pinned navigation, sidebars, app shells, invisible layers and sticky elements still in their normal place are ignored.
- **Classification (vector search):** popup text is embedded as TF-IDF vectors (word and character n-grams) and matched against 40 labelled examples by cosine similarity, k-nearest-neighbour vote. Categories: cookie consent, newsletter, paywall, chat widget, advert.
- **Degradation analysis:** the baseline is the median of the previous 7 scans, so one noisy scan doesn't move it. Findings fire when coverage rises 10+ percentage points, a new popup type appears, the popup count jumps, or load time rises 50%+.
- **FMHY import:** reads the developer tools and privacy lists from FMHY's public markdown at run time (nothing is copied into this repo). It takes the main link of each entry, one per hostname, starred entries first, and skips code hosts, social links, app stores and Tor-only addresses.
- **Ranking:** compares the median of a site's first scans with the median of its latest ones (up to 3 each), so slow, lasting decline shows up even after the alert baseline has caught up. Pages that return an HTTP error are not recorded as scans.
- **LLM reasoning (optional):** with Anthropic credentials set, Claude reads the report and writes a short diagnosis with a likely cause and next step. Without credentials, or if the call fails, a rule-based summary is used, so the agent always runs.
- **FastAPI service:** manage the watch list, trigger scans and read reports over HTTP.

## Results

`python evaluate.py` (also run in CI):

| Check | Result |
|---|---|
| Fixture pages with known popups (clean page, sticky nav, pinned sidebar, sticky panels and invisible layers, hidden dialog, cookie banner, delayed newsletter modal, paywall, chat widget, full-screen ad, cookie + newsletter together) | **10/10** correct |
| Classifier, leave-one-out accuracy over 40 labelled popup texts | **80%** |

These are small, hand-built test sets, so treat them as a sanity check rather than a benchmark. The next step is a larger labelled set collected from real sites.

## Usage

```bash
pip install -r requirements.txt
python -m playwright install chromium

# One-off scan of some sites
python -m sitewatch.agent https://example.com https://news.example.org

# Watch 25 sites from FMHY, loading 4 pages at a time
python -m sitewatch.agent --fmhy --limit 25 --workers 4

# After two or more rounds: which sites are getting worse?
python -m sitewatch.agent --rank

# Keep watching every hour and post alerts to a webhook
python -m sitewatch.agent --interval 3600 --webhook https://hooks.slack.com/services/...

# HTTP API
uvicorn sitewatch.api:app --reload
```

A [scheduled workflow](.github/workflows/daily-scan.yml) scans 40 FMHY sites every day and puts the popups found and the ranking in the run summary.

| Endpoint | What it does |
|---|---|
| `POST /sites` `{"url": ...}` | add a site to the watch list |
| `GET /sites` | list watched sites |
| `POST /import/fmhy` `{"lists": ["privacy"], "limit": 25}` | add sites from FMHY |
| `GET /ranking` | sites whose popups worsened most, worst first |
| `POST /sites/{id}/scan` | scan now; returns popups, findings and summary |
| `GET /sites/{id}/report` | latest vs baseline comparison |
| `POST /classify` `{"text": ...}` | classify popup text and show nearest neighbours |

For LLM explanations, sign in with `ant auth login` or set `ANTHROPIC_API_KEY`.

## Tests

```bash
python -m pytest -v            # unit, API and headless-browser tests
python -m pytest -m "not browser"   # skip the browser tests
```

## Licence

MIT
