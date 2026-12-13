"""Crawl and batch jobs, kept in memory (one process, no queue server)."""

import asyncio
import re
import time
import uuid
from datetime import datetime, timedelta, timezone
from urllib.parse import urlsplit

from .mapper import UA, normalize, robots, same_site, sitemap_urls
from .scrape import scrape

JOBS: dict[str, dict] = {}
KEEP_S = 24 * 3600


def new_job(kind: str) -> dict:
    now = time.time()
    for jid in [j for j, v in JOBS.items() if now - v["created"] > KEEP_S]:
        JOBS.pop(jid)
    job = {
        "id": str(uuid.uuid4()),
        "kind": kind,
        "status": "scraping",
        "total": 0,
        "completed": 0,
        "data": [],
        "errors": [],
        "robotsBlocked": [],
        "created": now,
        "expiresAt": (datetime.now(timezone.utc) + timedelta(seconds=KEEP_S)).isoformat().replace("+00:00", "Z"),
    }
    JOBS[job["id"]] = job
    return job


def start(job: dict, coro) -> dict:
    async def run():
        try:
            await coro
            if job["status"] == "scraping":
                job["status"] = "completed"
        except Exception as e:  # noqa: BLE001 - the job reports it instead of dying silently
            job["status"], job["error"] = "failed", str(e)

    job["task"] = asyncio.create_task(run())
    return job


def status(job: dict) -> dict:
    return {
        "success": True,
        "status": job["status"],
        "total": job["total"],
        "completed": job["completed"],
        "creditsUsed": 0,
        "expiresAt": job["expiresAt"],
        "next": None,
        "data": job["data"],
        **({"error": job["error"]} if job.get("error") else {}),
    }


async def _one(job, url, scrape_opts, keep_links):
    try:
        doc = await scrape(url, scrape_opts)
    except Exception as e:  # noqa: BLE001 - one bad page must not stop the crawl
        job["errors"].append({"id": str(uuid.uuid4()), "url": url, "error": str(e)})
        return []
    links = doc.get("links", [])
    if not keep_links:
        doc.pop("links", None)
    job["data"].append(doc)
    job["completed"] += 1
    return links


async def batch(job: dict, urls: list[str], scrape_opts: dict, concurrency: int = 5):
    job["total"] = len(urls)
    sem = asyncio.Semaphore(concurrency)

    async def go(u):
        async with sem:
            if job["status"] == "scraping":
                await _one(job, u, scrape_opts, True)

    await asyncio.gather(*(go(u) for u in urls))


def _wanted(url: str, start: str, o: dict) -> bool:
    if not same_site(url, start, o.get("allowSubdomains", False)) and not o.get("allowExternalLinks"):
        return False
    target = url if o.get("regexOnFullURL") else (urlsplit(url).path or "/")
    if any(re.search(p, target) for p in o.get("excludePaths") or []):
        return False
    inc = o.get("includePaths") or []
    if inc and not any(re.search(p, target) for p in inc):
        return False
    if not o.get("crawlEntireDomain") and not o.get("allowBackwardLinks"):
        base = urlsplit(start).path.rsplit("/", 1)[0] + "/"
        if not (urlsplit(url).path or "/").startswith(base) and same_site(url, start, True):
            return False
    return True


async def crawl(job: dict, start: str, o: dict):
    """Breadth-first crawl with Firecrawl's options: limit, maxDiscoveryDepth, include/excludePaths, sitemap, robots."""
    limit = int(o.get("limit") or 10000)
    depth_max = o.get("maxDiscoveryDepth", o.get("maxDepth"))
    drop_q = bool(o.get("ignoreQueryParameters"))
    concurrency = 1 if o.get("delay") else int(o.get("maxConcurrency") or 5)
    scrape_opts = dict(o.get("scrapeOptions") or {})
    fmts = scrape_opts.get("formats") or ["markdown"]
    keep_links = "links" in fmts
    scrape_opts["formats"] = fmts if keep_links else [*fmts, "links"]
    rp, listed = (None, []) if o.get("ignoreRobotsTxt") else await robots(start)
    ua = o.get("robotsUserAgent") or UA

    seen = {normalize(start, drop_q)}
    queue = [(start, 0)]
    if o.get("sitemap", "include") != "skip":
        for u in await sitemap_urls(start, listed):
            n = normalize(u, drop_q)
            if n not in seen and _wanted(u, start, o):
                seen.add(n)
                queue.append((u, 1))
    follow = o.get("sitemap") != "only"

    while queue and job["status"] == "scraping" and job["completed"] < limit:
        n = min(concurrency, limit - job["completed"])
        batch_, queue = queue[:n], queue[n:]
        allowed = []
        for u, d in batch_:
            if rp and not rp.can_fetch(ua, u):
                job["robotsBlocked"].append(u)
            else:
                allowed.append((u, d))
        job["total"] = job["completed"] + len(allowed) + len(queue)
        results = await asyncio.gather(*(_one(job, u, scrape_opts, keep_links) for u, _ in allowed))
        for (_u, d), links in zip(allowed, results):
            if not follow or (depth_max is not None and d + 1 > int(depth_max)):
                continue
            for link in links:
                n = normalize(link, drop_q)
                if n not in seen and _wanted(link, start, o):
                    seen.add(n)
                    queue.append((link, d + 1))
        if o.get("delay"):
            await asyncio.sleep(float(o["delay"]))
    job["total"] = job["completed"]
