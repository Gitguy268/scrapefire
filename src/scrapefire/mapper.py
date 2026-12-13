"""Discover a site's URLs from robots.txt, sitemaps and the page itself."""

import gzip
import html
import re
from urllib.parse import urlsplit, urlunsplit
from urllib.robotparser import RobotFileParser

from . import content
from .fetch import fetch

LOC = re.compile(r"<loc>\s*(?:<!\[CDATA\[)?\s*(.*?)\s*(?:\]\]>)?\s*</loc>", re.S | re.I)
UA = "scrapefire"


def origin(url: str) -> str:
    p = urlsplit(url)
    return f"{p.scheme}://{p.netloc}"


def host(url: str) -> str:
    return (urlsplit(url).hostname or "").lower().removeprefix("www.")


def same_site(url: str, root: str, subdomains: bool) -> bool:
    h, r = host(url), host(root)
    return h == r or (subdomains and h.endswith("." + r))


def normalize(url: str, drop_query: bool = False) -> str:
    p = urlsplit(url)
    path = re.sub(r"/index\.(html?|php)$", "/", p.path).rstrip("/") or "/"
    return urlunsplit((p.scheme, p.netloc.lower(), path, "" if drop_query else p.query, ""))


async def _text(url: str) -> str | None:
    try:
        page = await fetch(url, engine="http", timeout_ms=15000)
    except RuntimeError:
        return None
    if page.status != 200:
        return None
    if page.raw[:2] == b"\x1f\x8b":  # a .xml.gz served without content-encoding
        return gzip.decompress(page.raw).decode("utf-8", "replace")
    return page.html


async def robots(url: str):
    """Parsed robots.txt (allows everything when missing) and the sitemaps it lists."""
    rp = RobotFileParser()
    txt = await _text(origin(url) + "/robots.txt") or ""
    rp.parse(txt.splitlines())
    return rp, list(rp.site_maps() or [])


async def sitemap_urls(url: str, listed=(), max_files: int = 50, max_urls: int = 50000) -> list[str]:
    todo = list(dict.fromkeys([*listed, origin(url) + "/sitemap.xml"]))
    done, found = set(), []
    while todo and len(done) < max_files and len(found) < max_urls:
        sm = todo.pop(0)
        if sm in done:
            continue
        done.add(sm)
        body = await _text(sm)
        if not body:
            continue
        locs = [html.unescape(u) for u in LOC.findall(body)]
        if "<sitemapindex" in body[:2000].lower():
            todo += locs
        else:
            found += locs
    return found[:max_urls]


async def map_site(
    url: str,
    search: str | None = None,
    limit: int = 5000,
    include_subdomains: bool = True,
    sitemap: str = "include",
    ignore_query: bool = True,
) -> list[dict]:
    found: dict[str, dict] = {}

    def add(u, title=None):
        if u.startswith(("http://", "https://")) and same_site(u, url, include_subdomains):
            n = normalize(u, ignore_query)
            found.setdefault(n, {"url": n})
            if title and "title" not in found[n]:
                found[n]["title"] = title

    add(url)
    if sitemap != "skip":
        _, listed = await robots(url)
        for u in await sitemap_urls(url, listed):
            add(u)
    if sitemap != "only":
        try:
            page = await fetch(url)
            tree = content.parse(page.html, page.url)
            for a in tree.xpath("//a[@href]"):
                add(a.get("href").split("#")[0], " ".join(a.text_content().split()) or None)
        except RuntimeError:
            pass  # the sitemap results still stand
    links = list(found.values())
    if search:
        terms = search.lower().split()

        def score(d):
            hay = (d["url"] + " " + d.get("title", "")).lower()
            return sum(t in hay for t in terms)

        links = sorted((d for d in links if score(d)), key=score, reverse=True)
    return links[:limit]
