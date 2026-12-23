"""Rank watched sites by how much their popups have worsened over time.

``analyse`` asks "is the latest scan worse than the recent baseline?", and that
baseline catches up once a site stays bad. Ranking compares the first scans
with the latest ones instead, so slow, lasting decline still shows up.
"""

from __future__ import annotations

from statistics import median

from .store import Store


def trend(history: list[dict], sample: int = 3) -> dict | None:
    """Compare the median of the first and last scans (up to ``sample`` each)."""
    k = min(sample, len(history) // 2)
    if k == 0:
        return None
    first, last = history[:k], history[-k:]

    def change(value) -> tuple[float, float]:
        return median(map(value, first)), median(map(value, last))

    cov_then, cov_now = change(lambda s: s["total_coverage"])
    pop_then, pop_now = change(lambda s: len(s["popups"]))
    return {
        "coverage_before": cov_then, "coverage_now": cov_now,
        "coverage_change_pp": round((cov_now - cov_then) * 100, 1),
        "popups_before": pop_then, "popups_now": pop_now,
        "popups_change": pop_now - pop_then,
        "scans": len(history),
    }


def rank(store: Store) -> list[dict]:
    """Sites with at least two scans, worst change first."""
    rows = []
    for site in store.sites():
        t = trend(store.history(site["id"], limit=None))
        if t is not None:
            rows.append({"site_id": site["id"], "url": site["url"], "name": site["name"],
                         "source": site["source"], "section": site["section"], **t})
    rows.sort(key=lambda r: (-r["coverage_change_pp"], -r["popups_change"], -r["coverage_now"], r["url"]))
    return rows


def to_markdown(rows: list[dict], top: int = 20) -> str:
    if not rows:
        return "No ranking yet: each site needs at least two successful scans."
    lines = ["| # | Site | Coverage change | Coverage now | Popups | Scans |",
             "|---|---|---|---|---|---|"]
    for i, r in enumerate(rows[:top], 1):
        name = (r["name"] or r["url"]).replace("|", "\\|")
        lines.append(f"| {i} | [{name}]({r['url']}) | {r['coverage_change_pp']:+.1f} pts | {r['coverage_now']:.0%} "
                     f"| {r['popups_before']:g} → {r['popups_now']:g} | {r['scans']} |")
    return "\n".join(lines)
