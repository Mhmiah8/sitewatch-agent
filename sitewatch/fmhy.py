"""Import watch-list sites from FMHY (fmhy.net), a community-run link index.

FMHY keeps its pages as markdown in the public ``fmhy/edit`` repository. The
pages are read at run time and nothing from them is stored in this repository.
Only the lists named in ``LISTS`` can be imported.
"""

from __future__ import annotations

import ipaddress
import re
import urllib.request
from dataclasses import dataclass
from itertools import zip_longest
from typing import Callable, Iterable
from urllib.parse import urlsplit

BASE_URL = "https://raw.githubusercontent.com/fmhy/edit/main/docs/{}.md"
LISTS = ("developer-tools", "privacy")

# Code hosts, social networks and app stores: their popups belong to the
# platform, not to the project FMHY is linking to.
SKIP_HOSTS = frozenset({
    "github.com", "githubusercontent.com", "gitlab.com", "codeberg.org", "reddit.com", "fmhy.net", "rentry.co", "rentry.org",
    "discord.gg", "discord.com", "t.me", "x.com", "twitter.com", "youtube.com", "google.com",
    "greasyfork.org", "addons.mozilla.org", "apps.apple.com", "microsoft.com",
})

_HEADING = re.compile(r"^#+\s*[►▷]?\s*(.+?)\s*$")
_LINK = re.compile(r"\[([^\]]+)\]\((https?://[^)\s]+)\)")
_INVISIBLE = re.compile("[\u200b-\u200d\u2060\ufeff]")


@dataclass(frozen=True)
class ListedSite:
    name: str
    url: str
    section: str
    starred: bool  # FMHY marks its recommended entries with a star
    source: str = ""


def _hostname(url: str) -> str:
    try:
        host = (urlsplit(url).hostname or "").lower()
    except ValueError:
        return ""
    return host.removeprefix("www.")


def _watchable(host: str) -> bool:
    if "." not in host:
        return False
    try:
        ipaddress.ip_address(host)
        return False
    except ValueError:
        pass
    parts = host.split(".")
    if parts[-1] == "onion":  # only reachable through Tor
        return False
    return not any(".".join(parts[i:]) in SKIP_HOSTS for i in range(len(parts)))


def parse(markdown: str, source: str = "") -> list[ListedSite]:
    """Return the main link of each list entry, one per hostname."""
    sites: list[ListedSite] = []
    seen: set[str] = set()
    section = ""
    for line in _INVISIBLE.sub("", markdown).splitlines():
        heading = _HEADING.match(line)
        if heading:
            section = _LINK.sub(r"\1", heading[1])
            continue
        if not line.startswith("* "):
            continue
        # The first link is the site; later ones are mirrors, source code, Discord...
        link = _LINK.search(line)
        if link is None:
            continue
        host = _hostname(link[2])
        if not _watchable(host) or host in seen:
            continue
        seen.add(host)
        starred = "⭐" in line[:link.start()]
        sites.append(ListedSite(link[1].strip(), link[2], section, starred, source))
    return sites


def _download(url: str) -> str:
    with urllib.request.urlopen(url, timeout=20) as resp:
        return resp.read().decode("utf-8")


def _alternate(groups: list[list[ListedSite]]) -> list[ListedSite]:
    """Take one site from each list in turn, so a small limit still covers every list."""
    return [s for row in zip_longest(*groups) for s in row if s is not None]


def fetch(lists: Iterable[str] = LISTS, limit: int | None = None, starred_only: bool = False,
          download: Callable[[str], str] = _download) -> list[ListedSite]:
    """Download FMHY lists and return their sites, starred entries first."""
    lists = list(lists)
    unknown = [name for name in lists if name not in LISTS]
    if unknown:
        raise ValueError(f"unsupported FMHY list: {', '.join(unknown)} (choose from {', '.join(LISTS)})")
    groups = []
    for name in lists:
        found = parse(download(BASE_URL.format(name)), source=f"fmhy/{name}")
        groups += [[s for s in found if s.starred], [s for s in found if not s.starred]]
    if starred_only:
        ordered = _alternate(groups[0::2])
    else:
        ordered = _alternate(groups[0::2]) + _alternate(groups[1::2])
    by_host: dict[str, ListedSite] = {}
    for site in ordered:
        by_host.setdefault(_hostname(site.url), site)
    return list(by_host.values())[:limit]
