import sqlite3
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest
from fastapi.testclient import TestClient

from sitewatch import api, fmhy
from sitewatch.agent import SiteWatchAgent
from sitewatch.detector import Popup, ScanResult, scan
from sitewatch.ranking import rank, to_markdown, trend
from sitewatch.store import Store

# Invented entries in FMHY's format.
SAMPLE = """\
**[Back to Wiki Index](https://www.reddit.com/r/example)**

# ► Dev News

* ⭐ **[Star News](https://www.star.example/)** - News / [Discord](https://discord.gg/abc)
* [\u2060Plain](https://plain.example/a) or [Other](https://other.example/) - News
* [Plain again](https://www.plain.example/b) - Same host
* ↪️ **[More](https://www.reddit.com/r/example/wiki)**
* **Note** - No link here.

## ▷ [Repos](https://www.reddit.com/r/x)

* [Repo](https://github.com/a/b) - Code host
* [Local](http://127.0.0.1/) / [Bare](http://localhost/)
* [Raw](https://raw.githubusercontent.com/a/b.txt) / [Hidden](http://abc.onion/)
* [Hidden](http://abc.onion/)
* [Store](https://play.google.com/store) - App store
* ⭐ **[Tool](https://tool.example)** - Tool
"""


def test_parse_takes_main_links_only():
    got = [(s.name, s.url, s.section, s.starred) for s in fmhy.parse(SAMPLE)]
    assert got == [
        ("Star News", "https://www.star.example/", "Dev News", True),
        ("Plain", "https://plain.example/a", "Dev News", False),
        ("Tool", "https://tool.example", "Repos", True),
    ]


def test_fetch_puts_starred_first_and_removes_duplicates():
    urls = []

    def download(url):
        urls.append(url)
        return SAMPLE

    sites = fmhy.fetch(download=download)
    assert [s.name for s in sites] == ["Star News", "Tool", "Plain"]
    assert len(urls) == len(fmhy.LISTS)
    assert [s.name for s in fmhy.fetch(limit=1, download=download)] == ["Star News"]
    assert all(s.starred for s in fmhy.fetch(starred_only=True, download=download))


def test_small_limit_covers_every_list():
    def download(url):
        name = "dev" if "developer" in url else "priv"
        return "\n".join(f"* ⭐ **[{name}{i}](https://{name}{i}.example/)**" for i in range(3))

    assert [s.name for s in fmhy.fetch(limit=4, download=download)] == ["dev0", "priv0", "dev1", "priv1"]


def test_other_lists_are_refused():
    with pytest.raises(ValueError):
        fmhy.fetch(["video"], download=lambda url: SAMPLE)


def scan_row(cov, n=0):
    return {"total_coverage": cov, "popups": [{}] * n}


def test_trend_needs_two_scans_and_ignores_one_spike():
    assert trend([scan_row(0.1)]) is None
    assert trend([scan_row(0.1), scan_row(0.3, 1)])["coverage_change_pp"] == 20
    spike = [scan_row(0.1)] * 4 + [scan_row(0.9)] + [scan_row(0.1)]
    assert trend(spike)["coverage_change_pp"] == 0


def test_import_scan_and_rank(tmp_path, monkeypatch):
    monkeypatch.setattr(fmhy, "fetch", lambda *a, **k: fmhy.parse(SAMPLE, "fmhy/privacy"))
    rounds = {}

    def scanner(url):
        if "plain" in url:
            raise RuntimeError("HTTP 403")
        rounds[url] = rounds.get(url, 0) + 1
        cov = 0.2 * rounds[url] if "tool" in url else 0.3
        return ScanResult(url=url, load_ms=100.0, popups=[Popup("div", "", "", cov, 1, "We use cookies")])

    agent = SiteWatchAgent(Store(tmp_path / "t.db"), scanner=scanner, use_llm=False)
    monkeypatch.setitem(api._state, "agent", agent)
    client = TestClient(api.app)
    assert len(client.post("/import/fmhy", json={}).json()) == 3
    assert len(client.post("/import/fmhy", json={}).json()) == 3  # importing twice adds nothing
    assert len(agent.store.sites()) == 3
    for _ in range(3):
        assert len(agent.run_once(workers=3)) == 2  # the failing site does not stop the round
    rows = client.get("/ranking").json()
    assert [r["name"] for r in rows] == ["Tool", "Star News"]
    assert rows[0]["coverage_change_pp"] == 40 and rows[1]["coverage_change_pp"] == 0
    assert "[Tool](https://tool.example) | +40.0 pts" in to_markdown(rank(agent.store))


def test_api_refuses_other_lists(tmp_path, monkeypatch):
    monkeypatch.setitem(api._state, "agent", SiteWatchAgent(Store(tmp_path / "t.db"), use_llm=False))
    assert TestClient(api.app).post("/import/fmhy", json={"lists": ["video"]}).status_code == 422


def test_old_database_is_upgraded(tmp_path):
    db = tmp_path / "old.db"
    conn = sqlite3.connect(db)
    conn.execute("CREATE TABLE sites (id INTEGER PRIMARY KEY AUTOINCREMENT, url TEXT NOT NULL UNIQUE,"
                 " added_at REAL NOT NULL)")
    conn.execute("INSERT INTO sites(url, added_at) VALUES ('https://a.example', 1)")
    conn.commit()
    conn.close()
    assert Store(db).sites()[0]["name"] == ""


@pytest.mark.browser
def test_http_error_is_not_a_clean_scan():
    class Forbidden(BaseHTTPRequestHandler):
        def do_GET(self):
            self.send_response(403)
            self.end_headers()
            self.wfile.write(b"<h1>Checking your browser</h1>")

        def log_message(self, *args):
            pass

    server = HTTPServer(("127.0.0.1", 0), Forbidden)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        with pytest.raises(RuntimeError, match="403"):
            scan(f"http://127.0.0.1:{server.server_port}/", settle_ms=0)
    finally:
        server.shutdown()
