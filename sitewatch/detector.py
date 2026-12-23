"""Find popups and overlays on a page with a headless browser (Playwright).

A "popup" is any visible element that is a dialog (role=dialog, aria-modal,
<dialog open>) or is position fixed/sticky, sits above the page (z-index),
and covers a meaningful share of the viewport. For each one we record how
much of the viewport it covers and its text, which is later classified.
"""

from __future__ import annotations

import os
import time
from dataclasses import asdict, dataclass, field

from playwright.sync_api import sync_playwright

VIEWPORT = {"width": 1280, "height": 800}

# Runs in the page. Returns one entry per top-most overlay element.
_FIND_OVERLAYS_JS = """
() => {
  const vw = window.innerWidth, vh = window.innerHeight, area = vw * vh;
  const out = [];
  const isFurniture = (el) => {
    if (el.matches('nav, header, main, [role=navigation], [role=banner], [role=main]')) return true;
    if (el.querySelector('nav, main, [role=navigation], [role=main]')) return true;
    const links = [...el.querySelectorAll('a')];
    const length = (node) => (node.innerText || '').replace(/\\s+/g, '').length;
    const linked = links.reduce((n, a) => n + length(a), 0);
    return links.length > 5 && linked > length(el) / 2;
  };
  // A sticky element that has not been pushed out of its normal place covers nothing.
  const inNormalPlace = (el) => {
    const before = el.getBoundingClientRect();
    const position = el.style.getPropertyValue('position');
    const priority = el.style.getPropertyPriority('position');
    el.style.setProperty('position', 'static', 'important');
    const after = el.getBoundingClientRect();
    el.style.setProperty('position', position, priority);
    return Math.abs(before.top - after.top) < 1 && Math.abs(before.left - after.left) < 1;
  };
  const isInvisible = (el, cs) =>
    !(el.innerText || '').trim() && !el.querySelector('iframe, img, video, canvas, object')
    && cs.backgroundImage === 'none' && /^(transparent|rgba\\(.*, 0\\))$/.test(cs.backgroundColor);
  const seen = new Set();
  for (const el of document.querySelectorAll('body *')) {
    const cs = getComputedStyle(el);
    if (cs.display === 'none' || cs.visibility === 'hidden' || parseFloat(cs.opacity) === 0) continue;
    const isDialog = el.getAttribute('role') === 'dialog' || el.getAttribute('aria-modal') === 'true'
                     || (el.tagName === 'DIALOG' && el.open);
    const fixed = cs.position === 'fixed' || cs.position === 'sticky';
    if (!isDialog && !fixed) continue;
    const r = el.getBoundingClientRect();
    const w = Math.max(0, Math.min(r.right, vw) - Math.max(r.left, 0));
    const h = Math.max(0, Math.min(r.bottom, vh) - Math.max(r.top, 0));
    const coverage = (w * h) / area;
    if (coverage < 0.02) continue;
    // Skip normal site headers: thin bars pinned to the top with links or just a title.
    if (!isDialog && r.top <= 0 && r.height < 90
        && (el.querySelectorAll('a').length > 3 || (el.innerText || '').trim().length < 40)) continue;
    // Skip page furniture pinned in place: menus, sidebars and app shells. Anything
    // nested inside is still checked, so a banner within a pinned shell is found.
    if (!isDialog && (isFurniture(el) || isInvisible(el, cs))) continue;
    if (!isDialog && cs.position === 'sticky' && inNormalPlace(el)) continue;
    // Only keep the outermost overlay.
    let p = el.parentElement, nested = false;
    while (p) { if (seen.has(p)) { nested = true; break; } p = p.parentElement; }
    if (nested) continue;
    seen.add(el);
    out.push({
      tag: el.tagName.toLowerCase(),
      id: el.id || '',
      role: el.getAttribute('role') || '',
      coverage: Math.round(coverage * 1000) / 1000,
      z_index: parseInt(cs.zIndex) || 0,
      text: (el.innerText || '').replace(/\\s+/g, ' ').trim().slice(0, 500),
    });
  }
  return out;
}
"""


@dataclass
class Popup:
    tag: str
    id: str
    role: str
    coverage: float  # share of the viewport covered, 0-1
    z_index: int
    text: str
    category: str = "unknown"
    confidence: float = 0.0


@dataclass
class ScanResult:
    url: str
    load_ms: float
    popups: list[Popup] = field(default_factory=list)
    scanned_at: float = field(default_factory=time.time)

    @property
    def total_coverage(self) -> float:
        return round(min(1.0, sum(p.coverage for p in self.popups)), 3)

    def to_dict(self) -> dict:
        d = asdict(self)
        d["total_coverage"] = self.total_coverage
        return d


def _launch(p):
    exe = os.environ.get("SITEWATCH_CHROME")  # optional path to a local Chrome
    return p.chromium.launch(headless=True, executable_path=exe or None)


def scan(url: str, settle_ms: int = 1500, timeout_ms: int = 20000) -> ScanResult:
    """Load ``url`` and return the overlays visible after ``settle_ms``.

    Waiting lets delayed popups (newsletter modals, chat widgets) appear.
    """
    with sync_playwright() as p:
        browser = _launch(p)
        try:
            page = browser.new_page(viewport=VIEWPORT)
            start = time.perf_counter()
            response = page.goto(url, wait_until="load", timeout=timeout_ms)
            load_ms = (time.perf_counter() - start) * 1000
            # An error or bot-check page has no popups of its own; do not record it as a clean scan.
            if response is not None and response.status >= 400:
                raise RuntimeError(f"HTTP {response.status}")
            page.wait_for_timeout(settle_ms)
            raw = page.evaluate(_FIND_OVERLAYS_JS)
        finally:
            browser.close()
    return ScanResult(url=url, load_ms=round(load_ms, 1), popups=[Popup(**r) for r in raw])
