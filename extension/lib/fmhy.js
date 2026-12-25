// Find alternatives to a site in FMHY (fmhy.net), a community-run link index.
// Its lists are read at run time from the public fmhy/edit repository.

const BASE_URL = "https://raw.githubusercontent.com/fmhy/edit/main/docs/";
export const LISTS = ["ai", "developer-tools", "file-tools", "image-tools", "internet-tools", "misc", "privacy", "text-tools"];

// Sections and entries about getting round payment or protection, or adult content.
const EXCLUDED = /pirat|torrent|crack|keygen|warez|bypass|paywall|captcha|jailbreak|nsfw|porn|leech|roleplay|waifu|\berp\b|usenet|download images|downloaders?\b/i;

// Links that belong to an entry (its chat room, its store page), not tools themselves.
const NOT_A_TOOL = ["reddit.com", "fmhy.net", "rentry.co", "rentry.org", "discord.gg", "discord.com", "t.me", "x.com",
  "twitter.com", "youtube.com", "youtu.be", "greasyfork.org", "addons.mozilla.org", "chromewebstore.google.com",
  "apps.apple.com", "play.google.com", "microsoft.com"];
// Hosts that hold many unrelated projects, with how many path parts name one.
const SHARED = { "github.com": 2, "gitlab.com": 2, "codeberg.org": 2, "sourceforge.net": 2, "huggingface.co": 2, "google.com": 1 };
const SHARED_PARENTS = ["github.io", "gitlab.io", "pages.dev", "netlify.app", "vercel.app", "web.app", "herokuapp.com",
  "blogspot.com", "wordpress.com", "google.com", "co.uk", "com.au"];

const LINK = /\[([^\]]+)\]\((https?:\/\/[^)\s]+)\)/g;
const HEADING = /^#+\s*[►▷]?\s*(.+?)\s*$/;
const STOP = new Set(("a an and are as at be best by can for free from get how in into is it its more most new of on or our "
  + "site sites that the this to tool tools app apps online web website use with you your all any one official home page "
  + "windows macos linux mac android ios software").split(" "));

/** What identifies a site: its hostname, plus the project path on shared hosts. */
export function siteKey(url) {
  let parsed;
  try {
    parsed = new URL(url);
  } catch {
    return "";
  }
  const host = parsed.hostname.toLowerCase().replace(/^www\./, "");
  const parts = parsed.pathname.toLowerCase().split("/").filter(Boolean);
  return host in SHARED ? [host, ...parts.slice(0, SHARED[host])].join("/") : host;
}

/** "zoom" for https://us05.zoom.us/join: the name people call the site. */
const brandOf = (url) => siteKey(url).split("/")[0].split(".").at(-2) || "";
const wholeWord = (word) => `(?<![\\p{L}\\p{N}])${word}(?![\\p{L}\\p{N}])`;

const isFrontPage = (url) => new URL(url).pathname === "/";

const isTool = (key) => key.includes(".") && !/\.onion$/.test(key) && !/^[\d.]+$/.test(key)
  && !NOT_A_TOOL.some((h) => key === h || key.endsWith(`.${h}`));

const stem = (word) => (word.length > 5 ? word.replace(/(ings?|ers?|ors?|s)$/, "") : word.replace(/s$/, ""));
export const keywords = (text) => [...new Set((text.toLowerCase().match(/[\p{L}\p{N}]{2,}/gu) || [])
  .filter((w) => !STOP.has(w)).map(stem))];

/**
 * One item per list line: the tools on it, which FMHY offers as alternatives to
 * each other ("[A](..) or [B](..) - Description"), and links that only belong to
 * one of them ("/ [GitHub](..)"), kept so a project's repository is recognised.
 */
export function parse(markdown, list = "") {
  const items = [];
  let section = "";
  let broad = false; // a top-level section, which mixes many kinds of tool
  for (const line of markdown.replace(/[\u200b-\u200d\u2060\ufeff]/g, "").split("\n")) {
    const heading = HEADING.exec(line);
    if (heading) {
      section = heading[1].replace(LINK, "$1");
      broad = line.startsWith("# ");
      continue;
    }
    if (!line.startsWith("* ") || /↪️/.test(line) || EXCLUDED.test(section) || EXCLUDED.test(line)) continue;
    const tools = [];
    const related = [];
    let end = 0;
    let description = "";
    for (const m of line.matchAll(LINK)) {
      const between = line.slice(end, m.index);
      const dash = /\s-\s(.*)$/.exec(between);
      if (end && dash && !description) description = dash[1];
      const offered = !end || (!description && (/\bor\b/.test(between) || (/,/.test(between) && !related.includes(end))));
      end = m.index + m[0].length;
      const key = siteKey(m[2]);
      if (!isTool(key)) {
        if (!tools.length) break; // the entry itself is a chat room or a wiki link
        continue;
      }
      if (offered && !/^(\d+|github|gitlab|source|mirror)$/i.test(m[1].trim())) {
        if (!tools.some((t) => t.key === key)) tools.push({ name: m[1].trim(), url: m[2], key });
      } else {
        related.push(key);
      }
    }
    if (!tools.length) continue;
    if (!description) description = (/\s-\s(.*)$/.exec(line.slice(end)) || ["", ""])[1];
    description = description.replace(/[*_`]/g, "").replace(/\s*\/\s*$/, "").trim();
    items.push({ tools, related, description, section, broad, list, starred: /^\* (🌐 )?⭐/.test(line) });
  }
  return items;
}

const sameSite = (page, key) => page === key
  || (page.endsWith(`.${key}`) && !SHARED_PARENTS.includes(key) && !page.includes("/"));

export class Alternatives {
  constructor(items) {
    this.items = items.map((item) => ({
      ...item,
      about: new Set(keywords(item.description)),
      words: new Set(keywords(`${item.description} ${item.section}`)),
      names: new Set(keywords(item.tools.map((t) => t.name).join(" "))),
    }));
    const df = new Map();
    for (const { words } of this.items) for (const w of words) df.set(w, (df.get(w) || 0) + 1);
    this.weight = (w) => 0.1 + Math.log((1 + this.items.length) / (1 + (df.get(w) || 0)));
    this.sum = (words) => words.reduce((n, w) => n + this.weight(w), 0);
  }

  /** FMHY's entries for this page. Exact matches win over a parent domain. */
  entriesFor(url) {
    const page = siteKey(url);
    const keys = (item) => [...item.tools.map((t) => t.key), ...item.related];
    const exact = this.items.filter((item) => keys(item).includes(page));
    if (!exact.length) return this.items.filter((item) => item.tools.some((t) => sameSite(page, t.key)));
    // A link to one article on a site says nothing about the site as a whole.
    const whole = exact.filter((item) => item.tools.some((t) => t.key === page && isFrontPage(t.url)));
    return whole.length ? whole : exact;
  }

  /** Tools FMHY calls an alternative to this site by name: "Open Source Docker Alternative". */
  named(url) {
    const brand = brandOf(url);
    if (brand.length < 3 || siteKey(url).includes("/")) return [];
    const pattern = new RegExp(`${wholeWord(brand)}[^/]*\\b(alt|alts|alternatives?|clone|replacement)\\b`, "iu");
    return this.items.filter((item) => pattern.test(item.description))
      .flatMap((item) => item.tools.map((tool) => ({ tool, item, score: item.starred ? 1 : 0 })))
      .filter(({ tool }) => !sameSite(siteKey(url), tool.key));
  }

  /** Tools like this page's site, best first. Empty when FMHY knows nothing like it. */
  forSite(url, limit = 8) {
    const page = siteKey(url);
    // A site listed for several jobs gets alternatives for each, taken in turn.
    const groups = this.entriesFor(url).slice(0, 3).map((entry) => {
      const own = new Set([page, ...entry.tools.filter((t) => sameSite(page, t.key)).map((t) => t.key)]);
      if (entry.related.includes(page)) own.add(entry.tools[0].key);
      const section = this.items.filter((i) => i.section === entry.section && i.list === entry.list);
      const scored = [];
      for (const item of this.items) {
        const score = this.likeness(entry, item, section);
        for (const tool of item.tools) if (score && !own.has(tool.key)) scored.push({ tool, item, score });
      }
      return top(scored, limit);
    });
    const named = top(this.named(url), limit);
    const mixed = Array.from({ length: limit }, (_, i) => groups.map((g) => g[i])).flat().filter(Boolean);
    const all = [...named, ...mixed];
    return all.filter((a, i) => all.findIndex((b) => b.key === a.key) === i).slice(0, limit);
  }

  /** How alike two entries are; 0 means not an alternative. */
  likeness(entry, item, section) {
    if (item === entry) return 3; // FMHY lists them together: "A or B"
    const shared = this.sum([...entry.about].filter((w) => item.about.has(w)));
    const all = this.sum([...new Set([...entry.about, ...item.about])]);
    const alike = all ? shared / all : 0;
    const star = item.starred ? 0.25 : 0;
    if (!section.includes(item)) return alike > 0.5 ? alike + star : 0;
    if (alike > 0.15) return alike + 0.5 + star;
    // A small section holds one kind of tool, whatever the descriptions say.
    return !entry.broad && section.length <= 40 ? 0.1 + star : 0;
  }

  /** Tools whose description matches some words, best first. */
  search(text, exceptUrl = "", limit = 8) {
    // A brand name in the page title ("Zoom: video meetings") is not what the site does.
    const brand = brandOf(exceptUrl);
    const plain = brand ? text.replace(new RegExp(wholeWord(brand), "iu"), " ") : text;
    const query = keywords(plain).filter((w) => this.items.some((i) => i.words.has(w) || i.names.has(w)));
    if (!query.length) return [];
    const total = this.sum(query);
    const scored = [];
    for (const item of this.items) {
      const inWords = query.filter((w) => item.words.has(w));
      const inNames = query.filter((w) => !item.words.has(w) && item.names.has(w));
      const score = (this.sum(inWords) + 0.5 * this.sum(inNames)) / total;
      if (score < 0.4) continue;
      const about = item.about.size ? inWords.filter((w) => item.about.has(w)).length / item.about.size : 0;
      for (const tool of item.tools) {
        if (tool.key !== siteKey(exceptUrl)) {
          scored.push({ tool, item, score: score + 0.2 * about + (item.starred ? 0.1 : 0) });
        }
      }
    }
    return top(scored, limit);
  }
}

function top(scored, limit) {
  const seen = new Set();
  return scored
    .sort((a, b) => b.score - a.score)
    .filter(({ tool }) => !seen.has(tool.key) && seen.add(tool.key))
    .slice(0, limit)
    .map(({ tool, item }) => ({
      name: tool.name, url: tool.url, key: tool.key,
      description: item.description || item.section, section: item.section, starred: item.starred,
    }));
}

export async function download(fetcher = fetch) {
  const pages = await Promise.all(LISTS.map(async (name) => {
    const response = await fetcher(`${BASE_URL}${name}.md`);
    if (!response.ok) throw new Error(`FMHY list ${name}: HTTP ${response.status}`);
    return parse(await response.text(), name);
  }));
  return pages.flat();
}
