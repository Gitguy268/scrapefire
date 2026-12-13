"""One URL in, one Firecrawl-shaped document out."""

import hashlib
import json
import os
import uuid
from functools import cache
from pathlib import Path

import lxml.html
from scrapling.parser import Selector

from . import content, llm
from .cache import Store
from .fetch import fetch


@cache
def store() -> Store:
    return Store()


def norm_formats(formats) -> dict:
    """['markdown', {'type': 'json', 'schema': ...}] -> {'markdown': {}, 'json': {...}}; v1 names too."""
    out = {}
    for f in formats or ["markdown"]:
        name, opts = (f, {}) if isinstance(f, str) else (f.get("type"), f)
        if name == "screenshot@fullPage":
            name, opts = "screenshot", {"fullPage": True}
        if name == "extract":
            name = "json"
        out[name] = opts
    return out


def adaptive(html: str, url: str, selectors: dict) -> dict:
    """CSS selectors that survive redesigns: Scrapling remembers each match and relocates it when the selector breaks."""
    db = Path(os.environ.get("SCRAPEFIRE_CACHE", Path.home() / ".cache/scrapefire/cache.sqlite3")).with_name("adaptive.sqlite3")
    db.parent.mkdir(parents=True, exist_ok=True)
    page = Selector(html, url=url, adaptive=True, storage_args={"storage_file": str(db), "url": url})
    return {
        name: [el.get_all_text(strip=True) for el in page.css(css, identifier=name, adaptive=True, auto_save=True)]
        for name, css in selectors.items()
    }


async def scrape(url: str, opts: dict | None = None) -> dict:
    opts = opts or {}
    fmts = norm_formats(opts.get("formats"))
    key = hashlib.sha256(json.dumps([url, {k: v for k, v in opts.items() if k != "maxAge"}], sort_keys=True, default=str).encode()).hexdigest()
    if "changeTracking" not in fmts:
        hit = store().get(key, int(opts.get("maxAge") or 0))
        if hit:
            return hit
    shot = fmts.get("screenshot")
    engine = opts.get("engine") or {"stealth": "stealth", "enhanced": "stealth"}.get(opts.get("proxy"), "auto")
    page = await fetch(
        url,
        engine=engine,
        timeout_ms=int(opts.get("timeout") or 30000),
        wait_ms=int(opts.get("waitFor") or 0),
        headers=opts.get("headers"),
        screenshot=None if shot is None else ("full" if shot.get("fullPage") else "viewport"),
    )
    tree = content.parse(page.html, page.url)
    meta = content.metadata(tree)
    meta.update(
        sourceURL=url,
        url=page.url,
        statusCode=page.status,
        contentType=page.headers.get("content-type"),
        scrapeId=str(uuid.uuid4()),
        proxyUsed="stealth" if page.engine == "stealth" else "basic",
        cacheState="miss",
        engine=page.engine,
        enginesTried=page.tried,
    )
    if page.status >= 400:
        meta["error"] = f"HTTP {page.status}"
    doc = {"metadata": meta}
    if "links" in fmts:
        doc["links"] = content.links(tree)
    if "images" in fmts:
        doc["images"] = content.images(tree)
    if "rawHtml" in fmts:
        doc["rawHtml"] = page.html
    if opts.get("selectors"):
        doc["selectors"] = adaptive(page.html, page.url, opts["selectors"])
    main = content.clean(tree, opts.get("onlyMainContent", True), opts.get("includeTags"), opts.get("excludeTags"))
    if "html" in fmts:
        doc["html"] = lxml.html.tostring(main, encoding="unicode")
    md = content.to_markdown(main)
    if "markdown" in fmts:
        doc["markdown"] = md
    if "summary" in fmts:
        doc["summary"] = await llm.summarize(md)
    if "json" in fmts:
        j = {**(opts.get("jsonOptions") or opts.get("extract") or {}), **fmts["json"]}
        doc["json"] = await llm.extract_json(md, j.get("schema"), j.get("prompt"), j.get("systemPrompt"))
    if "changeTracking" in fmts:
        doc["changeTracking"] = store().track(url, md, diff="git-diff" in (fmts["changeTracking"].get("modes") or ["git-diff"]))
    if page.screenshot:
        doc["screenshot"] = page.screenshot
    store().put(key, doc)
    return doc
