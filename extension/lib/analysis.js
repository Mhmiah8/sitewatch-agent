// "Is this site getting worse?", as in sitewatch/analysis.py and ranking.py.
// Load time is left out: in a normal browser the cache makes it jump around.

const median = (values) => {
  const v = [...values].sort((a, b) => a - b);
  const mid = v.length >> 1;
  return v.length % 2 ? v[mid] : (v[mid - 1] + v[mid]) / 2;
};

const percent = (share) => `${Math.round(share * 100)}%`;
const categories = (scan) => new Set(scan.popups.map((p) => p.category));

/** What is worse in the latest scan than in the median of up to 7 before it. */
export function findings(history) {
  const latest = history.at(-1);
  const previous = history.slice(-8, -1);
  if (!previous.length) return [];
  const out = [];
  const base = median(previous.map((s) => s.coverage));
  const rise = (latest.coverage - base) * 100;
  if (rise >= 10) out.push(`Popups cover ${percent(latest.coverage)} of the page, up from ${percent(base)}.`);
  const known = new Set(previous.flatMap((s) => [...categories(s)]));
  for (const c of [...categories(latest)].sort()) {
    if (!known.has(c)) out.push(`New since last time: ${CATEGORY_NAMES[c].toLowerCase()}.`);
  }
  const count = median(previous.map((s) => s.popups.length));
  if (latest.popups.length - count >= 2) out.push(`${latest.popups.length} popups, usually ${count}.`);
  return out;
}

/** Change in coverage, in percentage points, between the first and last scans. */
export function trend(history) {
  const k = Math.min(3, history.length >> 1);
  if (!k) return null;
  const cover = (scans) => median(scans.map((s) => s.coverage));
  return Math.round((cover(history.slice(-k)) - cover(history.slice(0, k))) * 1000) / 10;
}

export const CATEGORY_NAMES = {
  cookie_consent: "Cookie banner",
  newsletter: "Newsletter popup",
  paywall: "Paywall or sign-in wall",
  chat_widget: "Chat widget",
  advert: "Advert",
  unknown: "Other overlay",
};
