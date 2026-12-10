"""Measure SiteWatch on its own data and print the numbers.

1. Classifier: leave-one-out accuracy over the labelled popup texts.
2. Detector: fixture pages with known popups; a page passes when the
   detected popup categories exactly match the expected ones.
"""

import json
import time
from pathlib import Path

from sitewatch.classifier import PopupIndex, leave_one_out_accuracy
from sitewatch.examples import LABELLED_POPUPS
from sitewatch.detector import scan

FIX = Path(__file__).parent / "tests" / "fixtures"


def main() -> None:
    loo = leave_one_out_accuracy()
    print(f"Classifier leave-one-out accuracy: {loo:.1%} on {len(LABELLED_POPUPS)} labelled popups")

    expected = json.loads((FIX / "expected.json").read_text())
    index = PopupIndex()
    passed, times = 0, []
    for name, want in sorted(expected.items()):
        t0 = time.perf_counter()
        res = scan((FIX / f"{name}.html").as_uri(), settle_ms=1200)
        times.append(time.perf_counter() - t0)
        got = sorted(index.classify(p.text)[0] for p in res.popups)
        ok = got == sorted(want)
        passed += ok
        print(f"  {'PASS' if ok else 'FAIL'} {name:20s} expected={sorted(want)} got={got}")
    print(f"Fixture pages correct: {passed}/{len(expected)}")
    print(f"Mean scan time per page: {sum(times) / len(times):.2f}s (includes 1.2s settle wait)")


if __name__ == "__main__":
    main()
