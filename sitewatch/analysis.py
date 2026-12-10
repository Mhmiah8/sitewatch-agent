"""Decide whether a site's popups have degraded compared with its baseline.

The baseline is the median of the previous scans (up to ``window``), so one
noisy scan does not move it. A finding is raised when:

* total viewport coverage rises by ``coverage_pp`` percentage points or more
* a popup category appears that was not in any baseline scan
* the number of popups rises by ``count_jump`` or more
* page load time rises by more than ``load_ratio`` times the baseline
"""

from __future__ import annotations

from dataclasses import dataclass, field
from statistics import median


@dataclass
class Finding:
    kind: str
    message: str
    severity: str  # "warning" | "critical"


@dataclass
class Report:
    degraded: bool
    findings: list[Finding] = field(default_factory=list)
    baseline: dict = field(default_factory=dict)
    latest: dict = field(default_factory=dict)


def _categories(scan: dict) -> set[str]:
    return {p.get("category", "unknown") for p in scan["popups"]}


def analyse(history: list[dict], window: int = 7, coverage_pp: float = 10.0,
            count_jump: int = 2, load_ratio: float = 1.5) -> Report:
    if not history:
        return Report(degraded=False)
    latest = history[-1]
    previous = history[-1 - window:-1]
    latest_summary = {
        "coverage": latest["total_coverage"],
        "popups": len(latest["popups"]),
        "load_ms": latest["load_ms"],
        "categories": sorted(_categories(latest)),
    }
    if not previous:
        return Report(degraded=False, latest=latest_summary)

    base_cov = median(s["total_coverage"] for s in previous)
    base_count = median(len(s["popups"]) for s in previous)
    base_load = median(s["load_ms"] for s in previous)
    base_cats = set().union(*(_categories(s) for s in previous))
    baseline = {"coverage": base_cov, "popups": base_count, "load_ms": base_load,
                "categories": sorted(base_cats)}

    findings: list[Finding] = []
    delta_pp = (latest["total_coverage"] - base_cov) * 100
    if delta_pp >= coverage_pp:
        sev = "critical" if latest["total_coverage"] >= 0.5 else "warning"
        findings.append(Finding("coverage", f"Popups now cover {latest['total_coverage']:.0%} of the "
                                f"viewport, up {delta_pp:.0f} points on the {base_cov:.0%} baseline.", sev))
    new_cats = _categories(latest) - base_cats
    for cat in sorted(new_cats):
        findings.append(Finding("new_popup", f"New popup type appeared: {cat}.", "warning"))
    if len(latest["popups"]) - base_count >= count_jump:
        findings.append(Finding("count", f"{len(latest['popups'])} popups, baseline {base_count:g}.", "warning"))
    if base_load > 0 and latest["load_ms"] > base_load * load_ratio:
        findings.append(Finding("load_time", f"Load time {latest['load_ms']:.0f} ms, baseline "
                                f"{base_load:.0f} ms.", "warning"))
    return Report(degraded=bool(findings), findings=findings, baseline=baseline, latest=latest_summary)
