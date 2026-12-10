from fastapi.testclient import TestClient

from sitewatch import api
from sitewatch.agent import SiteWatchAgent
from sitewatch.detector import Popup, ScanResult
from sitewatch.store import Store


def fake_scanner_factory():
    calls = {"n": 0}

    def scanner(url):
        calls["n"] += 1
        popups = [Popup("div", "cc", "", 0.15, 999, "We use cookies. Accept all")]
        if calls["n"] >= 4:  # a full-screen ad appears on the 4th scan
            popups.append(Popup("div", "ad", "", 0.9, 9999, "Advertisement. Skip ad"))
        return ScanResult(url=url, load_ms=300.0, popups=popups)

    return scanner


def make_client(tmp_path):
    agent = SiteWatchAgent(Store(tmp_path / "t.db"), scanner=fake_scanner_factory(), use_llm=False)
    api._state["agent"] = agent
    return TestClient(api.app)


def test_flow(tmp_path):
    c = make_client(tmp_path)
    assert c.get("/health").json() == {"status": "ok"}
    site = c.post("/sites", json={"url": "https://example.com/"}).json()
    for _ in range(3):
        assert c.post(f"/sites/{site['id']}/scan").json()["degraded"] is False
    res = c.post(f"/sites/{site['id']}/scan").json()
    assert res["degraded"] is True
    assert "advert" in res["summary"]
    rep = c.get(f"/sites/{site['id']}/report").json()
    assert rep["scans"] == 4 and rep["degraded"]


def test_unknown_site_404(tmp_path):
    c = make_client(tmp_path)
    assert c.post("/sites/99/scan").status_code == 404


def test_classify_endpoint(tmp_path):
    c = make_client(tmp_path)
    r = c.post("/classify", json={"text": "Subscribe to our newsletter for 10% off"}).json()
    assert r["category"] == "newsletter"
