# SiteWatch Agent

[![CI](https://github.com/Mhmiah8/sitewatch-agent/actions/workflows/ci.yml/badge.svg)](https://github.com/Mhmiah8/sitewatch-agent/actions/workflows/ci.yml)

An autonomous Python agent that watches websites for **popup degradation**: cookie walls, newsletter modals, paywalls, chat widgets and ad interstitials that creep in and cover more of the page over time.

It can build its own watch list from [FMHY](https://fmhy.net), a community-run index of free sites and tools, then rank the listed sites by how much their popups have worsened.

Every round it loads each site in a headless browser, finds the overlays, classifies them, compares the result with the site's own history, and raises an alert (optionally explained by an LLM) when things get worse.

It also comes as a [Chrome side panel](#browser-side-panel): press the icon on any page to find better alternatives to that site and see how much of it popups cover.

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

## Browser side panel

The `extension/` folder is a Chrome extension (Chrome 116 or later) that puts SiteWatch next to the page you are on. It needs no server, account or API key.

![The side panel on docker.com, listing alternatives](docs/side-panel.png)

**Install:** open `chrome://extensions`, turn on **Developer mode**, click **Load unpacked** and choose the `extension` folder. Pin the SiteWatch icon, then press it on any website.

- **Find better alternatives** looks the site up in eight of FMHY's lists. Tools FMHY names as an alternative to it come first, then tools listed on the same line, then the most similar entries. If the site isn't listed, it matches the page's own title and description, and you can type what you need instead.
- **Compare their popups** opens the first five in a small window, runs the detector on each and sorts the cleanest first.
- **Check this page for popups** runs the agent's own detector and classifier in the page and compares the result with your earlier checks.
- **Sites you have checked** shows which ones are getting worse, and can check them all again.

Good to know:

- By default it can only read a page after you press the icon there. Comparing and re-checking open other sites, so Chrome asks for access to all sites the first time.
- Checks are saved in the browser and sent nowhere. The lists are downloaded from GitHub once a day.
- It checks the page as you see it, so a cookie banner you have already accepted is not counted, and window size affects the share covered.
- Entries about piracy, paywall or protection bypass, and adult content are left out by keyword.

The detector and labelled examples in `extension/generated/` are copied from the Python code. After changing either, run `python -m sitewatch.build_extension`; a test fails if they differ.

## Tests

```bash
python -m pytest -v            # unit, API, extension and headless-browser tests (Node.js for the extension)
python -m pytest -m "not browser"   # skip the browser tests
```

## Licence

MIT
