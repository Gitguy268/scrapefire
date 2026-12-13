"""scrapefire command line: serve the API, or scrape/crawl/map/search/extract straight from the terminal."""

import argparse
import asyncio
import json
import sys

from . import __version__


def _print(obj):
    print(json.dumps(obj, indent=2, ensure_ascii=False))


async def _run(a):
    from .crawl import crawl, new_job
    from .fetch import BROWSER
    from .mapper import map_site
    from .scrape import scrape
    from .search import search

    try:
        if a.cmd == "scrape":
            formats = a.format or ["markdown"]
            if a.schema or a.prompt:
                formats.append({"type": "json", "schema": json.loads(a.schema) if a.schema else None, "prompt": a.prompt})
            opts = {"formats": formats, "onlyMainContent": not a.full, "engine": a.engine, "waitFor": a.wait, "maxAge": a.max_age}
            if a.select:
                opts["selectors"] = dict(s.split("=", 1) for s in a.select)
            doc = await scrape(a.url, opts)
            if formats == ["markdown"] and not a.json:
                print(doc.get("markdown", ""))
            else:
                _print(doc)
        elif a.cmd == "crawl":
            job = new_job("crawl")
            opts = {"limit": a.limit, "maxDiscoveryDepth": a.depth, "includePaths": a.include, "excludePaths": a.exclude,
                    "scrapeOptions": {"formats": a.format or ["markdown"]}}
            await crawl(job, a.url, opts)
            _print({"completed": job["completed"], "data": job["data"], "errors": job["errors"], "robotsBlocked": job["robotsBlocked"]})
        elif a.cmd == "map":
            for d in await map_site(a.url, search=a.search, limit=a.limit):
                print(d["url"])
        elif a.cmd == "search":
            _print(await search(a.query, a.limit, scrape_options={"formats": ["markdown"]} if a.scrape else None))
    finally:
        await BROWSER.close()


def main(argv=None):
    p = argparse.ArgumentParser(prog="scrapefire", description="Firecrawl-compatible scraper on Scrapling, all local.")
    p.add_argument("--version", action="version", version=__version__)
    sub = p.add_subparsers(dest="cmd", required=True)

    s = sub.add_parser("serve", help="run the Firecrawl-compatible API")
    s.add_argument("--host", default="127.0.0.1")
    s.add_argument("--port", type=int, default=3002)

    s = sub.add_parser("scrape", help="scrape one URL (prints markdown)")
    s.add_argument("url")
    s.add_argument("-f", "--format", action="append", help="markdown, html, rawHtml, links, images, screenshot, summary, changeTracking (repeatable)")
    s.add_argument("--engine", default="auto", choices=["auto", "http", "browser", "stealth"])
    s.add_argument("--full", action="store_true", help="keep nav, header and footer")
    s.add_argument("--wait", type=int, default=0, help="ms to wait after load (uses the browser)")
    s.add_argument("--max-age", type=int, default=0, help="reuse a cached result younger than this many ms")
    s.add_argument("--schema", help="JSON schema: extract JSON with your LLM")
    s.add_argument("--prompt", help="what to extract with your LLM")
    s.add_argument("--select", action="append", help="name=css, adaptive selector that survives redesigns (repeatable)")
    s.add_argument("--json", action="store_true", help="print the whole document as JSON")

    s = sub.add_parser("crawl", help="crawl a site (prints JSON)")
    s.add_argument("url")
    s.add_argument("--limit", type=int, default=20)
    s.add_argument("--depth", type=int)
    s.add_argument("--include", action="append", help="path regex to keep (repeatable)")
    s.add_argument("--exclude", action="append", help="path regex to skip (repeatable)")
    s.add_argument("-f", "--format", action="append")

    s = sub.add_parser("map", help="list a site's URLs")
    s.add_argument("url")
    s.add_argument("--search")
    s.add_argument("--limit", type=int, default=5000)

    s = sub.add_parser("search", help="search the web (SEARXNG_URL or DuckDuckGo)")
    s.add_argument("query")
    s.add_argument("--limit", type=int, default=5)
    s.add_argument("--scrape", action="store_true", help="also scrape each result to markdown")

    sub.add_parser("mcp", help="run the MCP server on stdio (needs scrapefire[mcp])")

    a = p.parse_args(argv)
    if a.cmd == "serve":
        import uvicorn

        uvicorn.run("scrapefire.api:app", host=a.host, port=a.port)
    elif a.cmd == "mcp":
        from .mcp_server import main as mcp_main

        mcp_main()
    else:
        try:
            asyncio.run(_run(a))
        except (RuntimeError, ValueError) as e:
            sys.exit(f"scrapefire: {e}")


if __name__ == "__main__":
    main()
