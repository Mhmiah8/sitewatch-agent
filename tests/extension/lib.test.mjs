import assert from "node:assert/strict";
import { test } from "node:test";
import { findings, trend } from "../../extension/lib/analysis.js";
import { Alternatives, parse, siteKey } from "../../extension/lib/fmhy.js";

// Invented entries in FMHY's format.
const SAMPLE = `
# ► Office

## ▷ Note-Taking
* ⭐ **[Jotter](https://jotter.example/)** - Note-Taking / Web / [GitHub](https://github.com/jot/jotter), [Discord](https://discord.gg/a)
* [Padly](https://www.padly.example/), [Notey](https://notey.example/app) or [Scrib](https://scrib.example/) - Markdown Note-Taking
* [Inkwell](https://inkwell.example/) / [Web Version](https://web.inkwell.example/) - Handwriting
* [Freepad](https://freepad.example/) - Cracked Note-Taking
* [Chatty](https://discord.gg/chatty) - Note-Taking Server

## ▷ Whiteboards
* [Boardly](https://boardly.example/) - Whiteboard / Open Source Padly Alternative
* [Article](https://jotter.example/blog/whiteboards) - Whiteboard Tips

## ▷ Paywall Bypass
* [Sneak](https://sneak.example/) - Note-Taking
`;
const lists = new Alternatives(parse(SAMPLE, "text-tools"));
const names = (found) => found.map((a) => a.name);

test("tools on one line are separate, links that belong to a tool are not", () => {
  const items = parse(SAMPLE);
  assert.deepEqual(items.map((i) => i.tools.map((t) => t.name)),
    [["Jotter"], ["Padly", "Notey", "Scrib"], ["Inkwell"], ["Boardly"], ["Article"]]);
  assert.equal(items[0].description, "Note-Taking / Web");
  assert.deepEqual(items[0].related, ["github.com/jot/jotter"]);
  assert.ok(items[0].starred);
});

test("named alternatives come first, then tools listed together, then the same section", () => {
  assert.deepEqual(names(lists.forSite("https://padly.example/pricing")), ["Boardly", "Notey", "Scrib", "Jotter", "Inkwell"]);
});

test("a site is found by its subdomain and by its repository, not by an article on it", () => {
  assert.equal(lists.entriesFor("https://app.scrib.example/doc/1")[0].section, "Note-Taking");
  assert.deepEqual(lists.entriesFor("https://jotter.example/x").map((e) => e.section), ["Note-Taking"]);
  assert.ok(!names(lists.forSite("https://github.com/jot/jotter")).includes("Jotter"));
  assert.deepEqual(lists.forSite("https://github.com/other/project"), []);
  assert.deepEqual(lists.forSite("https://unknown.example/"), []);
});

test("search matches what tools do and ignores the site's own name", () => {
  assert.deepEqual(names(lists.search("handwriting")), ["Inkwell"]);
  assert.equal(names(lists.search("markdown notes taking"))[0], "Padly");
  assert.deepEqual(lists.search("Whiteboard", "https://whiteboard.example/"), []);
  assert.deepEqual(lists.search("submarine"), []);
});

test("shared hosts are told apart by path", () => {
  assert.equal(siteKey("https://www.GitHub.com/A/b/issues"), "github.com/a/b");
  assert.equal(siteKey("https://www.jotter.example/a/b"), "jotter.example");
  assert.equal(siteKey("not a url"), "");
});

const scan = (coverage, ...categories) => ({ coverage, popups: categories.map((category) => ({ category })) });

test("only a real rise is reported", () => {
  assert.deepEqual(findings([scan(0.1, "cookie_consent")]), []);
  assert.deepEqual(findings([scan(0.1, "cookie_consent"), scan(0.15, "cookie_consent")]), []);
  const worse = findings([scan(0.1, "cookie_consent"), scan(0.5, "cookie_consent", "advert", "paywall")]);
  assert.equal(worse.length, 4);
  assert.match(worse[0], /50% of the page, up from 10%/);
});

test("the trend ignores one bad scan", () => {
  assert.equal(trend([scan(0.1)]), null);
  assert.equal(trend([scan(0.1), scan(0.3)]), 20);
  assert.equal(trend([scan(0.1), scan(0.1), scan(0.9), scan(0.1), scan(0.1)]), 0);
});
