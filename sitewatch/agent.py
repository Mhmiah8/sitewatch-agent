"""The watch loop: scan every site, classify popups, compare, alert."""

from __future__ import annotations

import argparse
import json
import logging
import time
import urllib.request
from typing import Callable

from .analysis import Report, analyse
from .classifier import PopupIndex
from .detector import ScanResult, scan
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
        result = self.scanner(site["url"])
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

    def run_once(self) -> list[dict]:
        out = []
        for site in self.store.sites():
            try:
                out.append(self.check_site(site["id"]))
            except Exception as exc:  # one broken site must not stop the loop
                log.error("scan failed for %s: %s", site["url"], exc)
        return out

    def run_forever(self, interval_s: int) -> None:
        while True:
            self.run_once()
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
    args = ap.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    store = Store(args.db)
    for u in args.urls:
        store.add_site(u)
    agent = SiteWatchAgent(store, webhook=args.webhook)
    if args.interval > 0:
        agent.run_forever(args.interval)
    else:
        print(json.dumps(agent.run_once(), indent=2, default=str))


if __name__ == "__main__":
    main()
