from sitewatch.analysis import analyse


def scan(cov, cats, load=500.0):
    return {"total_coverage": cov, "load_ms": load,
            "popups": [{"category": c} for c in cats]}


def test_no_history_not_degraded():
    assert not analyse([]).degraded
    assert not analyse([scan(0.1, ["cookie_consent"])]).degraded


def test_stable_site_not_degraded():
    hist = [scan(0.15, ["cookie_consent"]) for _ in range(6)]
    assert not analyse(hist).degraded


def test_new_full_screen_popup_is_critical():
    hist = [scan(0.15, ["cookie_consent"]) for _ in range(5)] + [scan(0.95, ["cookie_consent", "advert"])]
    r = analyse(hist)
    kinds = {f.kind for f in r.findings}
    assert r.degraded and {"coverage", "new_popup"} <= kinds
    assert any(f.severity == "critical" for f in r.findings)


def test_one_noisy_scan_does_not_move_baseline():
    hist = [scan(0.1, [])] * 3 + [scan(0.9, ["advert"])] + [scan(0.1, [])] * 3 + [scan(0.12, [])]
    assert not analyse(hist).degraded


def test_load_time_regression():
    hist = [scan(0.1, [], 400)] * 4 + [scan(0.1, [], 900)]
    assert [f.kind for f in analyse(hist).findings] == ["load_time"]
