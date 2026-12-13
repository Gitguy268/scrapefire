"""Firecrawl's REST API (v1 and v2) on localhost, answered by scrapefire."""

import asyncio
import hmac
import os
from contextlib import asynccontextmanager
from urllib.parse import urlsplit

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from . import llm
from .crawl import JOBS, batch, crawl, new_job, start, status
from .fetch import BROWSER
from .mapper import map_site
from .scrape import scrape
from .search import search


@asynccontextmanager
async def lifespan(_app):
    yield
    await BROWSER.close()


app = FastAPI(title="scrapefire", lifespan=lifespan)


def fail(code: int, msg: str) -> JSONResponse:
    return JSONResponse({"success": False, "error": msg}, status_code=code)


def valid_url(u) -> bool:
    return isinstance(u, str) and urlsplit(u).scheme in ("http", "https") and bool(urlsplit(u).netloc)


@app.middleware("http")
async def auth(request: Request, call_next):
    key = os.environ.get("SCRAPEFIRE_API_KEY")
    if key and request.url.path.startswith(("/v1", "/v2")):
        given = request.headers.get("authorization", "").removeprefix("Bearer ").strip()
        if not hmac.compare_digest(given, key):
            return fail(401, "Unauthorized: wrong or missing API key")
    return await call_next(request)


async def body(request: Request) -> dict:
    try:
        b = await request.json()
    except ValueError:
        return {}
    return b if isinstance(b, dict) else {}


@app.get("/")
async def root():
    return {"name": "scrapefire", "firecrawl_compatible": ["v1", "v2"], "docs": "/docs"}


@app.post("/{ver}/scrape")
async def scrape_route(ver: str, request: Request):
    b = await body(request)
    if not valid_url(b.get("url")):
        return fail(400, "url must be an http(s) URL")
    try:
        doc = await scrape(b["url"], b)
    except Exception as e:  # noqa: BLE001 - reported to the caller in Firecrawl's error shape
        return fail(500, f"scrape failed: {e}")
    if ver == "v1" and "extract" in (b.get("formats") or []) and "json" in doc:
        doc["extract"] = doc.pop("json")
    return {"success": True, "data": doc}


@app.post("/{ver}/batch/scrape")
async def batch_route(ver: str, request: Request):
    b = await body(request)
    urls = b.get("urls") or []
    bad = [u for u in urls if not valid_url(u)]
    if not urls or (bad and not b.get("ignoreInvalidURLs")):
        return fail(400, f"urls must be a list of http(s) URLs; invalid: {bad}")
    good = [u for u in urls if valid_url(u)]
    opts = {k: v for k, v in b.items() if k not in ("urls", "ignoreInvalidURLs", "maxConcurrency", "webhook")}
    job = new_job("batch")
    start(job, batch(job, good, opts, int(b.get("maxConcurrency") or 5)))
    return {"success": True, "id": job["id"], "url": f"{request.base_url}{ver}/batch/scrape/{job['id']}", "invalidURLs": bad}


async def _job(job_id: str, kind: str):
    job = JOBS.get(job_id)
    return job if job and job["kind"] == kind else None


@app.get("/{ver}/batch/scrape/{job_id}")
@app.get("/{ver}/crawl/{job_id}")
async def job_status(ver: str, job_id: str, request: Request):
    job = await _job(job_id, "batch" if "/batch/" in request.url.path else "crawl")
    return status(job) if job else fail(404, "job not found")


@app.get("/{ver}/batch/scrape/{job_id}/errors")
@app.get("/{ver}/crawl/{job_id}/errors")
async def job_errors(ver: str, job_id: str, request: Request):
    job = await _job(job_id, "batch" if "/batch/" in request.url.path else "crawl")
    if not job:
        return fail(404, "job not found")
    return {"errors": job["errors"], "robotsBlocked": job["robotsBlocked"]}


@app.delete("/{ver}/batch/scrape/{job_id}")
@app.delete("/{ver}/crawl/{job_id}")
async def job_cancel(ver: str, job_id: str, request: Request):
    job = await _job(job_id, "batch" if "/batch/" in request.url.path else "crawl")
    if not job:
        return fail(404, "job not found")
    if job["status"] == "scraping":
        job["status"] = "cancelled"
    return {"success": True, "status": "cancelled"}


@app.post("/{ver}/crawl")
async def crawl_route(ver: str, request: Request):
    b = await body(request)
    if not valid_url(b.get("url")):
        return fail(400, "url must be an http(s) URL")
    job = new_job("crawl")
    start(job, crawl(job, b["url"], b))
    return {"success": True, "id": job["id"], "url": f"{request.base_url}{ver}/crawl/{job['id']}"}


@app.post("/{ver}/map")
async def map_route(ver: str, request: Request):
    b = await body(request)
    if not valid_url(b.get("url")):
        return fail(400, "url must be an http(s) URL")
    try:
        links = await map_site(
            b["url"],
            search=b.get("search"),
            limit=int(b.get("limit") or 5000),
            include_subdomains=b.get("includeSubdomains", True),
            sitemap="skip" if b.get("ignoreSitemap") else b.get("sitemap", "include"),
            ignore_query=b.get("ignoreQueryParameters", True),
        )
    except Exception as e:  # noqa: BLE001
        return fail(500, f"map failed: {e}")
    return {"success": True, "links": [d["url"] for d in links] if ver == "v1" else links}


@app.post("/{ver}/search")
async def search_route(ver: str, request: Request):
    b = await body(request)
    if not isinstance(b.get("query"), str) or not b["query"].strip():
        return fail(400, "query is required")
    try:
        rows = await search(b["query"], int(b.get("limit") or 5), b.get("lang"), b.get("scrapeOptions"))
    except Exception as e:  # noqa: BLE001
        return fail(500, f"search failed: {e}")
    return {"success": True, "data": rows if ver == "v1" else {"web": rows}}


async def _extract(job: dict, b: dict):
    urls = []
    for u in b["urls"]:
        if u.endswith("/*"):  # a wildcard means: the pages of this site section
            base = u[:-2]
            pages = await map_site(base, limit=int(os.environ.get("EXTRACT_MAX_PAGES", "10")))
            urls += [d["url"] for d in pages if d["url"].startswith(base)] or [base]
        else:
            urls.append(u)
    opts = dict(b.get("scrapeOptions") or {})
    opts["formats"] = ["markdown"]
    docs = await asyncio.gather(*(scrape(u, opts) for u in urls), return_exceptions=True)
    good = [(u, d) for u, d in zip(urls, docs) if isinstance(d, dict)]
    if not good:
        raise RuntimeError(f"no page could be scraped: {docs}")
    text = "\n\n".join(f"## Source: {u}\n\n{d.get('markdown', '')}" for u, d in good)
    job["data"] = await llm.extract_json(text, b.get("schema"), b.get("prompt"), b.get("systemPrompt"))
    job["sources"] = [u for u, _ in good]
    job["completed"] = job["total"] = len(good)


@app.post("/{ver}/extract")
async def extract_route(ver: str, request: Request):
    b = await body(request)
    urls = b.get("urls") or []
    if not urls or not all(valid_url(u.removesuffix("/*")) for u in urls if isinstance(u, str)):
        return fail(400, "urls must be a list of http(s) URLs")
    if not b.get("prompt") and not b.get("schema"):
        return fail(400, "give a prompt or a schema")
    job = new_job("extract")
    start(job, _extract(job, b))
    return {"success": True, "id": job["id"], "urlTrace": []}


@app.get("/{ver}/extract/{job_id}")
async def extract_status(ver: str, job_id: str):
    job = await _job(job_id, "extract")
    if not job:
        return fail(404, "job not found")
    status_ = "processing" if job["status"] == "scraping" else job["status"]
    out = {"success": True, "id": job_id, "status": status_, "data": job["data"] or None, "expiresAt": job["expiresAt"]}
    if job.get("error"):
        out["error"] = job["error"]
    if job.get("sources"):
        out["sources"] = {"*": job["sources"]}  # Firecrawl maps fields to pages; one LLM pass over all pages can only say "all of them"
    return out
