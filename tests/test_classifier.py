from sitewatch.classifier import PopupIndex, leave_one_out_accuracy
from sitewatch.examples import CATEGORIES, LABELLED_POPUPS


def test_every_category_has_examples():
    assert len(CATEGORIES) == 5
    for c in CATEGORIES:
        assert sum(1 for _, l in LABELLED_POPUPS if l == c) >= 8


def test_search_returns_sorted_neighbours():
    idx = PopupIndex()
    res = idx.search("accept our cookies", top_k=3)
    assert len(res) == 3
    assert res[0].score >= res[1].score >= res[2].score
    assert res[0].label == "cookie_consent"


def test_empty_text_is_unknown():
    assert PopupIndex().classify("   ")[0] == "unknown"


def test_leave_one_out_accuracy_reasonable():
    # Guard against regressions; the measured value is reported by evaluate.py.
    assert leave_one_out_accuracy() >= 0.8
