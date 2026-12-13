"""MCP server: the same scrape, crawl, map, search and extract tools for AI agents."""

import json

from mcp.server.mcpserver import MCPServer

from . import llm
from .crawl import crawl as _crawl
from .crawl import new_job
from .mapper import map_site
from .scrape import scrape as _scrape
from .search import search as _search

mcp = MCPServer("scrapefire")


@mcp.tool()
async def scrape(url: str, formats: list[str] | None = None, only_main_content: bool = True, engine: str = "auto") -> str:
    """Scrape one URL. Returns markdown by default; formats can add html, links, images, summary, changeTracking.
    engine: auto (escalates on its own), http, browser or stealth (solves Cloudflare)."""
    doc = await _scrape(url, {"formats": formats or ["markdown"], "onlyMainContent": only_main_content, "engine": engine})
    return doc["markdown"] if formats in (None, ["markdown"]) else json.dumps(doc, ensure_ascii=False)


@mcp.tool()
async def map(url: str, search: str | None = None, limit: int = 200) -> list[str]:
    """List the URLs of a site (sitemaps + links), optionally filtered by search words."""
    return [d["url"] for d in await map_site(url, search=search, limit=limit)]


@mcp.tool()
async def crawl(url: str, limit: int = 10, include_paths: list[str] | None = None) -> str:
    """Crawl a site and return each page's markdown. Keep limit small: the result comes back in one piece."""
    job = new_job("crawl")
    await _crawl(job, url, {"limit": limit, "includePaths": include_paths})
    return "\n\n---\n\n".join(f"# {d['metadata']['url']}\n\n{d.get('markdown', '')}" for d in job["data"])


@mcp.tool()
async def search(query: str, limit: int = 5, scrape_results: bool = False) -> str:
    """Search the web without an API key; with scrape_results each hit also gets its page markdown."""
    rows = await _search(query, limit, scrape_options={"formats": ["markdown"]} if scrape_results else None)
    return json.dumps(rows, ensure_ascii=False)


@mcp.tool()
async def extract(url: str, prompt: str | None = None, schema: dict | None = None) -> str:
    """Scrape a page and pull structured JSON out of it with the configured LLM (LLM_BASE_URL)."""
    doc = await _scrape(url, {"formats": ["markdown"]})
    return json.dumps(await llm.extract_json(doc["markdown"], schema, prompt), ensure_ascii=False)


def main():
    mcp.run()
