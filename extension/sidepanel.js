import { CATEGORY_NAMES, findings, trend } from "./lib/analysis.js";
import { PopupIndex } from "./lib/classifier.js";
import { Alternatives, download } from "./lib/fmhy.js";

const $ = (id) => document.getElementById(id);
const EVERY_SITE = { origins: ["http://*/*", "https://*/*"] };
const LIST_AGE_MS = 24 * 60 * 60 * 1000;
const COMPARE = 5;
const MAX_SCANS = 50;

let tab = null; // the page the panel is showing
let shown = []; // alternatives on screen
let busy = false;

const percent = (share) => (share > 0 && share < 0.01 ? "under 1%" : `${Math.round(share * 100)}%`);
const isPage = (url) => /^https?:/.test(url || "");
const hostOf = (url) => new URL(url).hostname.replace(/^www\./, "");

function make(tag, { text, className, ...props } = {}, ...children) {
  const node = Object.assign(document.createElement(tag), props);
  if (text !== undefined) node.textContent = text;
  if (className) node.className = className;
  node.append(...children);
  return node;
}

function status(text = "", error = false) {
  $("status").hidden = !text;
  $("status").textContent = text;
  $("status").classList.toggle("error", error);
}

// ---- The current tab ----

async function showTab() {
  const [active] = await chrome.tabs.query({ active: true, currentWindow: true });
  const before = tab;
  tab = active;
  // Without permission for this tab, Chrome leaves out its address.
  const usable = isPage(active?.url);
  $("actions").hidden = !usable;
  $("blocked").hidden = usable;
  $("allow").hidden = Boolean(active?.url);
  if (!usable) {
    $("site").textContent = active?.url ? "A browser page" : "This page";
    $("blocked-text").textContent = active?.url
      ? "SiteWatch works on websites. Open one to use it."
      : "Click the SiteWatch icon in the toolbar to use it on this page.";
  } else {
    $("site").textContent = hostOf(active.url);
  }
  if (before && (before.id !== active?.id || before.url !== active?.url)) {
    $("check-result").hidden = $("alternatives").hidden = true;
    if (!busy) status();
  }
}

/** Shows a result directly under the buttons, above any older one. */
function reveal(id) {
  $("status").after($(id));
  $(id).hidden = false;
}

/** Runs one job at a time, with the buttons off until it ends. */
async function run(message, job) {
  if (busy) return;
  busy = true;
  const buttons = [...document.querySelectorAll("button")];
  buttons.forEach((b) => (b.disabled = true));
  status(message);
  try {
    status((await job()) || "");
  } catch (error) {
    status(error.message, true);
  } finally {
    busy = false;
    buttons.forEach((b) => (b.disabled = false));
  }
}

const stillOn = (page) => tab?.id === page.id && tab?.url === page.url;

// ---- Popup checks ----

let index;
async function popupIndex() {
  index ??= new PopupIndex(await (await fetch("generated/popups.json")).json());
  return index;
}

async function scan(tabId) {
  const [found] = await chrome.scripting.executeScript({ target: { tabId }, files: ["generated/overlays.js"] });
  const classifier = await popupIndex();
  const popups = found.result.map((p) => ({ coverage: p.coverage, category: classifier.classify(p.text).category }));
  const coverage = Math.min(1, popups.reduce((sum, p) => sum + p.coverage, 0));
  return { at: Date.now(), coverage, popups };
}

const history = async () => (await chrome.storage.local.get("sites")).sites || {};

async function save(url, result) {
  const sites = await history();
  const key = hostOf(url);
  const scans = [...(sites[key]?.scans || []), result].slice(-MAX_SCANS);
  sites[key] = { url, scans };
  await chrome.storage.local.set({ sites });
  return scans;
}

async function checkPage() {
  const page = tab;
  const result = await scan(page.id);
  const scans = page.incognito ? [result] : await save(page.url, result);
  await showHistory();
  if (!stillOn(page)) return;
  const n = result.popups.length;
  $("verdict").textContent = n
    ? `${n} ${n === 1 ? "popup covers" : "popups cover"} ${percent(result.coverage)} of the page.`
    : "Nothing is covering this page.";
  $("cover-bar").style.width = `${result.coverage * 100}%`;
  $("popups").replaceChildren(...result.popups.map((p) => make("li", {},
    make("span", { text: CATEGORY_NAMES[p.category] }), make("span", { text: percent(p.coverage) }))));
  $("findings").replaceChildren(...findings(scans).map((text) => make("li", { text })));
  $("saved").textContent = page.incognito ? "Not saved, because this is a private window."
    : scans.length === 1 ? "First check of this site. Check again another day to see if it gets worse."
      : `Compared with ${scans.length - 1} earlier ${scans.length === 2 ? "check" : "checks"}.`;
  reveal("check-result");
}

// ---- Alternatives ----

let alternatives;
async function loadAlternatives() {
  if (alternatives) return alternatives;
  const { fmhy } = await chrome.storage.local.get("fmhy");
  let items = fmhy?.items;
  if (!items || Date.now() - fmhy.at > LIST_AGE_MS) {
    try {
      items = await download();
      await chrome.storage.local.set({ fmhy: { at: Date.now(), items } });
    } catch (error) {
      if (!items) throw new Error("Could not download the FMHY lists. Check your connection and try again.");
    }
  }
  alternatives = new Alternatives(items);
  return alternatives;
}

async function describePage(tabId) {
  const [{ result }] = await chrome.scripting.executeScript({
    target: { tabId },
    func: () => `${document.title} ${document.querySelector('meta[name="description" i]')?.content || ""}`.slice(0, 300),
  });
  return result;
}

async function findAlternatives() {
  const page = tab;
  const source = await loadAlternatives();
  const entries = source.entriesFor(page.url);
  let found = source.forSite(page.url);
  let how = entries.length ? `FMHY lists ${hostOf(page.url)} under ${entries[0].section}. These are the closest matches.`
    : `FMHY describes these as alternatives to ${hostOf(page.url)}.`;
  if (!found.length) {
    found = source.search(await describePage(page.id), page.url);
    how = found.length ? "FMHY does not list this site. These match how the page describes itself, so some may be off."
      : "FMHY does not list this site. Say what you need and search.";
  }
  if (!stillOn(page)) return;
  $("query").value = "";
  const name = encodeURIComponent(hostOf(page.url));
  $("alternativeto").href = `https://alternativeto.net/browse/search/?q=${name}`;
  $("web").href = `https://duckduckgo.com/?q=${encodeURIComponent("alternatives to ")}${name}`;
  reveal("alternatives");
  showResults(found, how);
}

function showResults(found, how) {
  shown = found;
  $("how").textContent = how;
  $("results").replaceChildren(...found.map((a) => {
    const row = make("li", {}, make("a", { className: "name", text: a.name, href: a.url, target: "_blank", rel: "noreferrer" }));
    if (a.starred) row.append(make("span", { className: "pick", text: "FMHY pick" }));
    row.append(make("p", { className: "about", text: a.description }));
    if (a.measure) row.append(make("p", { className: `measure ${a.measure.tone}`, text: a.measure.text }));
    return row;
  }));
  $("compare").hidden = $("compare-note").hidden = !found.length;
}

// ---- Opening pages to check them ----

function loaded(tabId, timeoutMs = 20000) {
  return new Promise((resolve, reject) => {
    const done = (finish) => {
      clearTimeout(timer);
      chrome.tabs.onUpdated.removeListener(listener);
      finish();
    };
    const listener = (id, change, { url }) => {
      if (id === tabId && change.status === "complete" && url !== "about:blank") done(resolve);
    };
    const timer = setTimeout(() => done(() => reject(new Error("too slow to load"))), timeoutMs);
    chrome.tabs.onUpdated.addListener(listener);
  });
}

/** Scan pages one by one in an unfocused window the size SiteWatch's agent uses. */
async function scanEach(urls, report) {
  const win = await chrome.windows.create({ url: "about:blank", type: "popup", focused: false, width: 1280, height: 800 });
  const tabId = win.tabs[0].id;
  try {
    for (const [i, url] of urls.entries()) {
      status(`Checking ${i + 1} of ${urls.length}: ${hostOf(url)}`);
      let result = null;
      try {
        const ready = loaded(tabId);
        await Promise.all([ready, chrome.tabs.update(tabId, { url })]);
        await new Promise((r) => setTimeout(r, 1500)); // delayed popups
        const [{ result: http }] = await chrome.scripting.executeScript({
          target: { tabId },
          func: () => performance.getEntriesByType("navigation")[0]?.responseStatus || 0,
        });
        if (http < 400) result = await scan(tabId);
      } catch (error) {
        // Closing the window is how to stop early.
        if (!(await chrome.windows.get(win.id).catch(() => null))) throw new Error("Stopped, because the window was closed.");
      }
      await report(url, result);
    }
  } finally {
    await chrome.windows.remove(win.id).catch(() => {});
  }
}

async function compare() {
  const list = shown;
  await scanEach(list.slice(0, COMPARE).map((a) => a.url), (url, result) => {
    const item = list.find((a) => a.url === url);
    item.coverage = result ? result.coverage : 2; // could not be checked: after the rest
    item.measure = !result ? { tone: "", text: "Could not be checked" }
      : result.popups.length ? { tone: "bad", text: `Popups cover ${percent(result.coverage)}` }
        : { tone: "good", text: "No popups" };
  });
  if (shown !== list) return;
  const order = (a) => a.coverage ?? 3;
  showResults([...list].sort((a, b) => order(a) - order(b)), "Sorted by fewest popups first.");
}

// ---- Sites checked before ----

async function showHistory() {
  const sites = Object.entries(await history()).map(([key, site]) => ({ key, ...site, change: trend(site.scans) }));
  sites.sort((a, b) => (b.change ?? -Infinity) - (a.change ?? -Infinity) || b.scans.at(-1).coverage - a.scans.at(-1).coverage);
  $("history").hidden = !sites.length;
  $("sites").replaceChildren(...sites.map(({ key, url, scans, change }) => {
    const forget = make("button", { text: "Forget", ariaLabel: `Forget ${key}` });
    forget.onclick = async () => {
      const all = await history();
      delete all[key];
      await chrome.storage.local.set({ sites: all });
      await showHistory();
    };
    const now = `${percent(scans.at(-1).coverage)} covered`;
    const moved = change === null ? "checked once" : change > 0 ? `up ${change} points` : change < 0 ? `down ${-change} points` : "no change";
    return make("li", {}, make("a", { text: key, href: url, target: "_blank", rel: "noreferrer" }), forget,
      make("span", { className: `measure ${change > 0 ? "bad" : ""}`, text: `${now}, ${moved}` }));
  }));
}

async function recheck() {
  let failed = 0;
  await scanEach(Object.values(await history()).map((s) => s.url), async (url, result) => {
    if (result) await save(url, result);
    else failed++;
  });
  await showHistory();
  return failed ? `${failed} could not be checked.` : "";
}

// ---- Buttons ----

// Chrome only shows the permission question straight after a click.
async function withEverySite(message, job) {
  if (await chrome.permissions.request(EVERY_SITE)) return run(message, job);
  return status("SiteWatch needs that permission to open and check other sites.", true);
}

$("find").onclick = () => run("Looking for alternatives…", findAlternatives);
$("check").onclick = () => run("Checking…", checkPage);
$("compare").onclick = () => withEverySite("Opening the sites…", compare);
$("recheck").onclick = () => withEverySite("Opening the sites…", recheck);
$("allow").onclick = async () => {
  await chrome.permissions.request(EVERY_SITE);
  await showTab();
};
$("search").onsubmit = (event) => {
  event.preventDefault();
  const words = $("query").value.trim();
  if (!words) return;
  run("Searching…", async () => {
    const found = (await loadAlternatives()).search(words, tab?.url);
    showResults(found, found.length ? `Best matches for “${words}”.` : `Nothing found for “${words}”. Try simpler words.`);
  });
};

chrome.tabs.onActivated.addListener(showTab);
chrome.tabs.onUpdated.addListener((id, change) => {
  if (id === tab?.id && (change.url || change.status === "complete")) showTab();
});
chrome.runtime.onMessage.addListener((message) => {
  if (message.type === "tab-allowed") showTab();
});

await Promise.all([showTab(), showHistory()]);
