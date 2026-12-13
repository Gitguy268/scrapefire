"""Benchmark: plain Scrapling HTTP vs Scrapling stealth browser every time vs scrapefire auto.

A page counts as a success when its markdown contains a phrase that only the real content has.
Run: python bench/run.py   (writes bench/results.md and bench/results.json)
"""

import asyncio
import json
import statistics
import sys
import time
from pathlib import Path

from scrapling.fetchers import AsyncFetcher, AsyncStealthySession

from scrapefire.fetch import BROWSER
from scrapefire.scrape import scrape

# url, phrase that proves the real content arrived, kind
URLS = [
    ("https://quotes.toscrape.com/", "Albert Einstein", "static"),
    ("https://books.toscrape.com/", "A Light in the Attic", "static"),
    ("https://www.scrapethissite.com/pages/simple/", "Andorra", "static"),
    ("https://httpbin.org/html", "Herman Melville", "static"),
    ("https://www.python.org/", "Python Software Foundation", "static"),
    ("https://en.wikipedia.org/wiki/Web_scraping", "data scraping", "static"),
    ("https://docs.python.org/3/library/asyncio.html", "asyncio is a library", "docs"),
    ("https://developer.mozilla.org/en-US/docs/Web/HTML", "HyperText Markup Language", "docs"),
    ("https://scrapling.readthedocs.io/en/latest/", "Scrapling", "docs"),
    ("https://docs.firecrawl.dev/introduction", "Firecrawl", "docs"),
    ("https://news.ycombinator.com/", "points", "static"),
    ("https://github.com/D4Vinci/Scrapling", "adaptive", "static"),
    ("https://quotes.toscrape.com/js/", "Albert Einstein", "js"),
    ("https://www.scrapingcourse.com/javascript-rendering", "Chaz Kangeroo Hoodie", "js"),
    ("https://react.dev/", "React", "js"),
    ("https://vuejs.org/", "Vue", "js"),
    ("https://www.scrapingcourse.com/cloudflare-challenge", "You bypassed the Cloudflare challenge", "cloudflare"),
    ("https://nopecha.com/demo/cloudflare", "CAPTCHA Demo", "cloudflare"),
    ("https://www.scrapingcourse.com/antibot-challenge", "You bypassed the Antibot challenge", "antibot"),
]


async def plain(url):
    r = await AsyncFetcher.get(url, impersonate="chrome", timeout=30, retries=1)
    return r.markdown(main_content_only=True)


async def run_all():
    rows = []
    async with AsyncStealthySession(headless=True, max_pages=2, hide_canvas=True) as stealth:

        async def always_browser(url):
            r = await stealth.fetch(url, network_idle=True, solve_cloudflare=True, timeout=60000)
            return r.markdown(main_content_only=True)

        async def auto(url):
            return (await scrape(url, {"timeout": 60000}))["markdown"]

        async def cached(url):
            return (await scrape(url, {"timeout": 60000, "maxAge": 3600_000}))["markdown"]

        tools = {"scrapling-http": plain, "scrapling-stealth": always_browser, "scrapefire": auto, "scrapefire-cached": cached}
        for url, phrase, kind in URLS:
            row = {"url": url, "kind": kind}
            for name, fn in tools.items():
                t = time.perf_counter()
                try:
                    md = await fn(url)
                    err = None
                except Exception as e:  # noqa: BLE001 - a failure is a data point
                    md, err = "", str(e)[:120]
                row[name] = {"ok": phrase.lower() in md.lower(), "s": round(time.perf_counter() - t, 2), "chars": len(md), "error": err}
            print(url, {k: (v["ok"], v["s"]) for k, v in row.items() if isinstance(v, dict)}, file=sys.stderr)
            rows.append(row)
    await BROWSER.close()
    return rows


def report(rows):
    names = [k for k in rows[0] if isinstance(rows[0][k], dict)]
    lines = [
        "| Setup | Success | Median time (s) | Total time (s) |",
        "|---|---|---|---|",
    ]
    for n in names:
        ok = sum(r[n]["ok"] for r in rows)
        times = [r[n]["s"] for r in rows]
        lines.append(f"| {n} | {ok}/{len(rows)} | {statistics.median(times):.2f} | {sum(times):.1f} |")
    lines += ["", "| URL | Kind | " + " | ".join(names) + " |", "|---|---|" + "---|" * len(names)]
    for r in rows:
        cells = [("✓" if r[n]["ok"] else "✗") + f" {r[n]['s']:.1f}s" for n in names]
        lines.append(f"| {r['url']} | {r['kind']} | " + " | ".join(cells) + " |")
    return "\n".join(lines)


if __name__ == "__main__":
    rows = asyncio.run(run_all())
    out = Path(__file__).parent
    (out / "results.json").write_text(json.dumps(rows, indent=1))
    (out / "results.md").write_text(f"Run on {time.strftime('%Y-%m-%d')}\n\n" + report(rows) + "\n")
    print(report(rows))
