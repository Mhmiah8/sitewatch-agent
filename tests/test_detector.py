"""Browser tests: detect and classify popups on local fixture pages."""

import json
from pathlib import Path

import pytest

from sitewatch.classifier import PopupIndex
from sitewatch.detector import scan

FIXTURES = Path(__file__).parent / "fixtures"
EXPECTED = json.loads((FIXTURES / "expected.json").read_text())
INDEX = PopupIndex()


@pytest.mark.browser
@pytest.mark.parametrize("name", sorted(EXPECTED))
def test_fixture_detection(name):
    result = scan((FIXTURES / f"{name}.html").as_uri(), settle_ms=1200)
    labels = sorted(INDEX.classify(p.text)[0] for p in result.popups)
    assert labels == sorted(EXPECTED[name])


@pytest.mark.browser
def test_coverage_is_measured():
    full = scan((FIXTURES / "interstitial.html").as_uri(), settle_ms=200)
    assert full.total_coverage == pytest.approx(1.0, abs=0.01)
    chat = scan((FIXTURES / "chat.html").as_uri(), settle_ms=200)
    assert 0.05 < chat.total_coverage < 0.2
