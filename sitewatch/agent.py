"""The watch loop: scan every site, classify popups, compare, alert."""

from __future__ import annotations

import argparse
import json
import logging
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from typing import Callable

from . import fmhy
from .analysis import Report, analyse
from .classifier import PopupIndex
from .detector import ScanResult, scan
from .ranking import rank, to_markdown
from .reasoning import explain
from .store import Store

log = logging.getLogger("sitewatch")


class SiteWatchAgent:
    def __init__(self, store: Store, scanner: Callable[[str], ScanResult] = scan,
                 index: PopupIndex | None = None, webhook: str | None = None,
                 use_llm: bool | None = None):
        self.store = store
        self.scanner = scanner
        self.index = index or PopupIndex()
        self.webhook = webhook
        self.use_llm = use_llm

    def check_site(self, site_id: int) -> dict:
        site = self.store.site(site_id)
        if site is None:
            raise KeyError(site_id)
        return self._record(site, self.scanner(site["url"]))

    def _record(self, site: dict, result: ScanResult) -> dict:
        site_id = site["id"]
        for p in result.popups:
            p.category, p.confidence = self.index.classify(p.text)
        self.store.save_scan(site_id, result.to_dict())
        report: Report = analyse(self.store.history(site_id))
        summary = explain(site["url"], report, use_llm=self.use_llm)
        if report.degraded:
            log.warning(summary)
            self._alert(site["url"], summary)
        else:
            log.info(summary)
        return {"site": site, "scan": result.to_dict(), "degraded": report.degraded,
                "findings": [f.__dict__ for f in report.findings], "summary": summary}

    def import_fmhy(self, lists=fmhy.LISTS, limit: int | None = None, starred_only: bool = False) -> list[dict]:
        """Add sites from FMHY's lists to the watch list and return them."""
        ids = [self.store.add_site(s.url, name=s.name, source=s.source, section=s.section)
               for s in fmhy.fetch(lists, limit=limit, starred_only=starred_only)]
        return [self.store.site(i) for i in ids]

    def run_once(self, workers: int = 1) -> list[dict]:
        """Scan every site. Pages load in parallel; results are stored from this thread."""
        out = []
        with ThreadPoolExecutor(max_workers=workers) as pool:
            jobs = [(site, pool.submit(self.scanner, site["url"])) for site in self.store.sites()]
            for site, job in jobs:
                try:
                    out.append(self._record(site, job.result()))
                except Exception as exc:  # one broken site must not stop the loop
                    log.error("scan failed for %s: %s", site["url"], exc)
        return out

    def run_forever(self, interval_s: int, workers: int = 1) -> None:
        while True:
            self.run_once(workers)
            time.sleep(interval_s)

    def _alert(self, url: str, summary: str) -> None:
        if not self.webhook:
            return
        body = json.dumps({"text": summary, "url": url}).encode()
        req = urllib.request.Request(self.webhook, data=body, headers={"Content-Type": "application/json"})
        try:
            urllib.request.urlopen(req, timeout=10).close()
        except Exception as exc:
            log.error("webhook failed: %s", exc)


def main() -> None:
    ap = argparse.ArgumentParser(description="Watch websites for popup degradation")
    ap.add_argument("urls", nargs="*", help="URLs to add to the watch list")
    ap.add_argument("--db", default="sitewatch.db")
    ap.add_argument("--interval", type=int, default=0, help="seconds between rounds (0 = run once)")
    ap.add_argument("--webhook", help="POST alerts to this URL (e.g. a Slack webhook)")
    ap.add_argument("--fmhy", nargs="*", choices=fmhy.LISTS, metavar="LIST",
                    help=f"add sites from FMHY lists (default: all of {', '.join(fmhy.LISTS)})")
    ap.add_argument("--limit", type=int, help="with --fmhy, add at most this many sites (starred first)")
    ap.add_argument("--starred", action="store_true", help="with --fmhy, add only FMHY's starred sites")
    ap.add_argument("--workers", type=int, default=1, help="pages to load at the same time")
    ap.add_argument("--rank", action="store_true",
                    help="print the sites whose popups worsened most, without scanning")
    args = ap.parse_args()
    if args.workers < 1 or (args.limit is not None and args.limit < 1):
        ap.error("--workers and --limit must be at least 1")
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    store = Store(args.db)
    for u in args.urls:
        store.add_site(u)
    agent = SiteWatchAgent(store, webhook=args.webhook)
    if args.fmhy is not None:
        added = agent.import_fmhy(args.fmhy or fmhy.LISTS, limit=args.limit, starred_only=args.starred)
        log.info("watching %d sites from FMHY", len(added))
    if args.rank:
        print(to_markdown(rank(store)))
    elif args.interval > 0:
        agent.run_forever(args.interval, args.workers)
    else:
        print(json.dumps(agent.run_once(args.workers), indent=2, default=str))


if __name__ == "__main__":
    main()
