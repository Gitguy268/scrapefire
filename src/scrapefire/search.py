"""Web search with no API key: your own SearXNG when SEARXNG_URL is set, else DuckDuckGo's HTML page."""

import asyncio
import json
import os
from urllib.parse import parse_qs, quote_plus, urlsplit

from . import content
from .fetch import fetch
from .scrape import scrape


async def _searxng(base: str, query: str, limit: int, lang: str | None) -> list[dict]:
    url = f"{base.rstrip('/')}/search?q={quote_plus(query)}&format=json" + (f"&language={lang}" if lang else "")
    page = await fetch(url, engine="http", timeout_ms=20000)
    if page.status != 200:
        raise RuntimeError(f"SearXNG answered HTTP {page.status}; is format=json enabled in its settings?")
    rows = json.loads(page.html).get("results", [])
    return [{"url": r["url"], "title": r.get("title"), "description": r.get("content")} for r in rows[:limit]]


async def _duckduckgo(query: str, limit: int) -> list[dict]:
    # plain HTTP only: a search engine's bot check is a "no", not something to get around
    page = await fetch(f"https://html.duckduckgo.com/html/?q={quote_plus(query)}", engine="http", timeout_ms=20000)
    if page.status != 200 or "anomaly" in page.html:
        raise RuntimeError(f"DuckDuckGo refused the search (HTTP {page.status}, bot check); set SEARXNG_URL to your own SearXNG")
    tree = content.parse(page.html, page.url)
    out = []
    for res in tree.xpath("//div[contains(@class,'result') and .//a[contains(@class,'result__a')]]"):
        a = res.xpath(".//a[contains(@class,'result__a')]")[0]
        href = a.get("href", "")
        real = parse_qs(urlsplit(href).query).get("uddg", [href])[0]  # DuckDuckGo wraps every link in a redirect
        if "duckduckgo.com/y.js" in real or not real.startswith("http"):
            continue  # ads
        snippet = res.xpath(".//*[contains(@class,'result__snippet')]")
        out.append({"url": real, "title": " ".join(a.text_content().split()),
                    "description": " ".join(snippet[0].text_content().split()) if snippet else None})
        if len(out) >= limit:
            break
    return out


async def search(query: str, limit: int = 5, lang: str | None = None, scrape_options: dict | None = None) -> list[dict]:
    base = os.environ.get("SEARXNG_URL")
    results = await (_searxng(base, query, limit, lang) if base else _duckduckgo(query, limit))
    if scrape_options and scrape_options.get("formats"):

        async def enrich(r):
            try:
                r.update(await scrape(r["url"], scrape_options))
            except Exception as e:  # noqa: BLE001 - keep the hit, report the scrape failure
                r["error"] = str(e)

        await asyncio.gather(*(enrich(r) for r in results))
    return results
