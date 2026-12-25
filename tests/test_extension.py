"""The browser extension: shared data, JavaScript tests, and the panel in a real browser."""

import json
import os
import re
import shutil
import subprocess
from pathlib import Path

import pytest
from playwright.sync_api import expect, sync_playwright

from sitewatch import build_extension
from sitewatch.classifier import PopupIndex
from sitewatch.examples import LABELLED_POPUPS

ROOT = Path(__file__).resolve().parent.parent
EXTENSION = ROOT / "extension"
FIXTURES = ROOT / "tests" / "fixtures"
needs_node = pytest.mark.skipif(shutil.which("node") is None, reason="needs Node.js")


def test_generated_files_are_up_to_date():
    for name, text in build_extension.files().items():
        assert (build_extension.OUT / name).read_text(encoding="utf-8") == text, "run python -m sitewatch.build_extension"


@needs_node
def test_javascript():
    tests = [str(p) for p in (ROOT / "tests" / "extension").glob("*.test.mjs")]
    result = subprocess.run(["node", "--test", *tests], capture_output=True, text=True)
    assert result.returncode == 0, result.stdout + result.stderr


@needs_node
def test_classifier_matches_the_agent():
    texts = [text for text, _ in LABELLED_POPUPS] + [
        "", "zzz qqq", "Accept cookies?", "Únete a nuestro boletín — 10% off!", "Log in to read more", "Chat with us  now",
    ] + [re.sub(r"<[^>]+>", " ", p.read_text()) for p in sorted(FIXTURES.glob("*.html"))]
    script = f"""
      import {{ readFileSync }} from "node:fs";
      import {{ PopupIndex }} from {json.dumps((EXTENSION / "lib" / "classifier.js").as_uri())};
      const index = new PopupIndex(JSON.parse(readFileSync({json.dumps(str(EXTENSION / "generated" / "popups.json"))})));
      const texts = JSON.parse(readFileSync(0));
      console.log(JSON.stringify(texts.map((t) => index.classify(t))));
    """
    out = subprocess.run(["node", "--input-type=module", "-e", script], input=json.dumps(texts),
                         capture_output=True, text=True, check=True).stdout
    index = PopupIndex()
    for text, got in zip(texts, json.loads(out), strict=True):
        category, confidence = index.classify(text)
        assert got["category"] == category, text
        assert got["confidence"] == pytest.approx(confidence, abs=0.002), text


FMHY = """\
## ▷ Note-Taking
* [Busy](https://busy.example/) or [Broken](https://broken.example/) - Note-Taking
* ⭐ **[Calm](https://calm.example/)** - Note-Taking
"""
PAGES = {"busy.example": "combo", "calm.example": "clean", "news.example": "cookie"}


@pytest.fixture
def browser(tmp_path):
    # The question "allow on every site?" is Chrome's own and cannot be clicked from
    # a test, so this copy of the extension starts with that permission.
    copy = tmp_path / "extension"
    shutil.copytree(EXTENSION, copy)
    manifest = json.loads((copy / "manifest.json").read_text())
    manifest["host_permissions"] = manifest.pop("optional_host_permissions")
    (copy / "manifest.json").write_text(json.dumps(manifest))

    def serve(route):
        host = route.request.url.split("/")[2]
        if host == "raw.githubusercontent.com":
            route.fulfill(body=FMHY if "text-tools" in route.request.url else "", content_type="text/plain",
                          headers={"access-control-allow-origin": "*"})
        elif host in PAGES:
            route.fulfill(path=FIXTURES / f"{PAGES[host]}.html", content_type="text/html")
        else:
            route.fulfill(status=503, body="down")

    with sync_playwright() as p:
        exe = os.environ.get("SITEWATCH_CHROME")
        context = p.chromium.launch_persistent_context(
            tmp_path / "profile", headless=True, executable_path=exe or None, channel=None if exe else "chromium",
            args=[f"--disable-extensions-except={copy}", f"--load-extension={copy}"])
        context.route(re.compile(r"^https?://"), serve)
        worker = context.service_workers[0] if context.service_workers else context.wait_for_event("serviceworker")
        # The panel runs in a tab here, and follows whichever tab is in front.
        panel = context.new_page()
        panel.goto(worker.url.replace("background.js", "sidepanel.html"))
        yield context, panel
        context.close()


def visit(context, url):
    page = context.new_page()
    page.goto(url)
    page.bring_to_front()
    return page


def press(panel, name):
    """Click without bringing the panel's own tab to the front."""
    panel.get_by_role("button", name=name, exact=True).dispatch_event("click")


@pytest.mark.browser
def test_check_page_and_history(browser):
    context, panel = browser
    page = visit(context, "https://news.example/")
    expect(panel.locator("#site")).to_have_text("news.example")
    press(panel, "Check this page for popups")
    expect(panel.locator("#popups")).to_contain_text("Cookie banner")
    expect(panel.locator("#sites")).to_contain_text("checked once")

    # The same site now shows more.
    page.evaluate("""() => document.body.insertAdjacentHTML('beforeend',
      '<div role="dialog" style="position:fixed;inset:0;background:#fff">Advertisement. Skip ad</div>')""")
    press(panel, "Check this page for popups")
    expect(panel.locator("#findings")).to_contain_text("New since last time: advert.")
    expect(panel.locator("#sites")).to_contain_text("up ")
    press(panel, "Forget news.example")
    expect(panel.locator("#history")).to_be_hidden()


@pytest.mark.browser
def test_alternatives_and_comparison(browser):
    context, panel = browser
    visit(context, "https://news.example/")
    expect(panel.locator("#site")).to_have_text("news.example")
    press(panel, "Find better alternatives")
    expect(panel.locator("#how")).to_contain_text("does not list this site")
    panel.locator("#query").evaluate("(input) => { input.value = 'note taking'; }")
    press(panel, "Search")
    names = panel.locator("#results .name")
    expect(names).to_have_text(["Calm", "Busy", "Broken"])

    visit(context, "https://busy.example/")
    expect(panel.locator("#alternatives")).to_be_hidden()
    press(panel, "Find better alternatives")
    expect(names).to_have_text(["Broken", "Calm"])
    press(panel, "Compare their popups")
    expect(names).to_have_text(["Calm", "Broken"], timeout=20000)
    expect(panel.locator("#results .measure")).to_have_text(["No popups", "Could not be checked"])
