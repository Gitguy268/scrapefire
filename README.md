<div align="center">

# scrapefire

Firecrawl's API on your own machine, powered by Scrapling. No key, no Docker, no Redis.

[Install](#install) · [Use it](#use-it) · [Benchmark](#benchmark) · [Options](#options) · [Tested](#tested)

[![CI](https://github.com/Gitguy268/scrapefire/actions/workflows/ci.yml/badge.svg)](https://github.com/Gitguy268/scrapefire/actions/workflows/ci.yml)
![Python 3.10+](https://img.shields.io/badge/python-3.10%2B-3776ab)
![License MIT](https://img.shields.io/badge/license-MIT-green)
![Firecrawl API v1 + v2](https://img.shields.io/badge/Firecrawl%20API-v1%20%2B%20v2-orange)

</div>

[Scrapling](https://github.com/D4Vinci/Scrapling) is a very good scraping engine with no server around it. [Firecrawl](https://github.com/firecrawl/firecrawl) is the API that most tools already speak, but self-hosting it means Docker, Redis, Postgres and a separate Playwright service, and the cloud version is paid. I wanted both at once, so scrapefire answers Firecrawl's REST API with Scrapling underneath. Install it with pip and point any Firecrawl SDK or integration at `http://localhost:3002`.

What it adds on top of the two:

| | What it does |
| --- | --- |
| Auto engine | Tries plain HTTP with a Chrome TLS fingerprint first. Pages that come back as an empty JavaScript shell go to a real browser. 403/429/503 answers and Cloudflare or other bot walls go to Scrapling's stealth browser, which solves Turnstile. Each result says which engines it tried. |
| Firecrawl API | `/scrape`, `/batch/scrape`, `/crawl`, `/map`, `/search`, `/extract`, v1 and v2 shapes. The tests run the real `firecrawl-py` SDK against it. |
| Your own LLM | The `json` and `summary` formats and `/extract` call any OpenAI-compatible endpoint: Ollama by default, or llama.cpp, omni.cpp or a cloud key. |
| Cache and change tracking | `maxAge` and `changeTracking` (with a diff) in one SQLite file. |
| Adaptive selectors | Send `"selectors": {"price": "#price"}` and get the text back. When the site is redesigned and `#price` is gone, Scrapling finds the element again by its shape. |
| Clean markdown | Main content only by default. Navigation, cookie banners, footers and hidden text are dropped, so text hidden to inject prompts never reaches your LLM. |
| CLI and MCP | `scrapefire scrape URL` in a terminal, `scrapefire mcp` for AI agents. |

## Install

```sh
pip install "scrapefire[mcp] @ git+https://github.com/Gitguy268/scrapefire"
python -m patchright install chromium     # the browser for JavaScript and protected pages
```

Python 3.10 or newer. Drop `[mcp]` if you don't need the MCP server.

## Use it

### As a Firecrawl server

```sh
scrapefire serve                    # http://127.0.0.1:3002
```

```python
from firecrawl import Firecrawl

fc = Firecrawl(api_key="anything", api_url="http://127.0.0.1:3002")
doc = fc.scrape("https://quotes.toscrape.com/js/", formats=["markdown", "links"])
print(doc.markdown[:200])

job = fc.crawl("https://books.toscrape.com/", limit=20)
```

The same with curl:

```sh
curl -s localhost:3002/v2/scrape -H 'content-type: application/json' \
  -d '{"url": "https://quotes.toscrape.com/js/", "formats": ["markdown"]}'
```

Integrations that let you set a Firecrawl base URL (LangChain's `FireCrawlLoader`, n8n, Dify and others) should work the same way: set the URL to `http://127.0.0.1:3002` and the key to anything. I have only run the Python SDK, see [Tested](#tested).

### From the terminal

```sh
scrapefire scrape https://quotes.toscrape.com/js/            # prints markdown
scrapefire scrape https://quotes.toscrape.com/ -f links -f html --json
scrapefire scrape https://books.toscrape.com/catalogue/a-light-in-the-attic_1000/index.html \
  --schema '{"type":"object","properties":{"title":{"type":"string"},"price":{"type":"string"}}}'
scrapefire scrape https://shop.example/item --select price='#price'
scrapefire crawl https://books.toscrape.com/ --limit 20 --include '^/catalogue/category'
scrapefire map https://docs.firecrawl.dev --search scrape
scrapefire search "scrapling python" --scrape
```

### As an MCP server

```json
{ "mcpServers": { "scrapefire": { "command": "scrapefire", "args": ["mcp"] } } }
```

Tools: `scrape`, `map`, `crawl`, `search`, `extract`.

### Settings

All optional, as environment variables. `.env.example` lists them with comments.

| Variable | Default | What |
| --- | --- | --- |
| `LLM_BASE_URL` | `http://127.0.0.1:11434/v1` | OpenAI-compatible endpoint for `json`, `summary`, `/extract` |
| `LLM_MODEL` | first model the endpoint lists | Model name |
| `LLM_API_KEY` | none | Only for cloud endpoints |
| `SEARXNG_URL` | none | Your SearXNG for `/search` (needs `format=json` on) |
| `SCRAPEFIRE_API_KEY` | none | Require `Authorization: Bearer <key>` |
| `SCRAPEFIRE_CACHE` | `~/.cache/scrapefire/cache.sqlite3` | Cache file |
| `SCRAPEFIRE_BROWSER_PAGES` | `4` | Browser tabs open at once |

## Benchmark

`bench/run.py` scrapes 19 public pages: static sites, docs, JavaScript-rendered pages and three bot walls. A page counts as a success only when its markdown contains a phrase from the real content. I ran it on 2026-12-13 on my Mac on home broadband.

| Setup | Success | Median time | Total time |
| --- | --- | --- | --- |
| Scrapling `Fetcher` (HTTP only) | 14/19 | 0.43 s | 8.7 s |
| Scrapling stealth browser for every page | 19/19 | 6.73 s | 256.0 s |
| scrapefire, auto engine | 19/19 | 0.40 s | 39.6 s |
| scrapefire, repeat within `maxAge` | 19/19 | 0.00 s | 0.0 s |

scrapefire gets every page the stealth browser gets, at the speed of plain HTTP on pages that don't need more. The per-page table is in [bench/results.md](bench/results.md).

<details>
<summary>What the benchmark does not show</summary>

- Firecrawl itself is not in the table. Its cloud needs a paid key and its self-hosted stack needs Docker, so I compared against Scrapling, the engine scrapefire is built on.
- 19 pages is a small sample, and bot walls change often. Run it yourself: `python bench/run.py`.
- The Cloudflare pages took 7 to 15 seconds with scrapefire and over a minute with the always-stealth setup. I have not dug into why the gap is that big, so don't read much into those two numbers.

</details>

## Options

scrapefire reads Firecrawl's request bodies. The parts it answers:

| Endpoint | Supported | Not yet |
| --- | --- | --- |
| `POST /v2/scrape` | `formats` (markdown, html, rawHtml, links, images, screenshot, `screenshot@fullPage`, json, summary, changeTracking), `onlyMainContent`, `includeTags`, `excludeTags`, `waitFor`, `timeout`, `headers`, `maxAge`, `proxy: "stealth"` | `actions`, `location`, `mobile`, PDFs and other files |
| `POST /v2/crawl` | `limit`, `maxDiscoveryDepth`, `includePaths`, `excludePaths`, `regexOnFullURL`, `crawlEntireDomain`, `allowSubdomains`, `allowExternalLinks`, `ignoreRobotsTxt`, `robotsUserAgent`, `sitemap`, `ignoreQueryParameters`, `delay`, `maxConcurrency`, `scrapeOptions` | `webhook`, `prompt` |
| `POST /v2/batch/scrape` | `urls`, `ignoreInvalidURLs`, `maxConcurrency`, scrape options | `webhook` |
| `POST /v2/map` | `search`, `limit`, `includeSubdomains`, `sitemap`, `ignoreQueryParameters` | |
| `POST /v2/search` | `query`, `limit`, `lang`, `scrapeOptions` | news and image sources |
| `POST /v2/extract` | `urls` (with `/*` wildcards), `prompt`, `schema`, `systemPrompt`, `scrapeOptions` | `enableWebSearch`, per-field `sources` |

The `/v1/...` paths take the same bodies and answer in v1 shapes. scrapefire's own additions to the scrape body are `"engine": "auto" | "http" | "browser" | "stealth"` and `"selectors": {"name": "css"}`. Every document's metadata has `engine` and `enginesTried`.

Jobs live in memory for 24 hours and are lost on restart. Results come back in one page (`next` is always null).

## Tested

| What | How | Result |
| --- | --- | --- |
| Unit and API tests | `pytest` with a local site, a fake SearXNG and a fake LLM | 22 pass |
| Firecrawl SDK | firecrawl-py 4.61 against scrapefire: scrape, crawl, batch, map, search, extract | pass |
| JavaScript pages | quotes.toscrape.com/js, scrapingcourse.com | escalated to the browser, content found |
| Cloudflare | scrapingcourse.com challenge, nopecha.com demo | solved by the stealth browser |
| LLM extraction | Ollama, Llama 3.2 3B Q4_K_M, a books.toscrape.com product page | correct title, price and stock in 4 s |
| Search | a local SearXNG | pass |
| MCP | stdio client: list tools, call scrape | pass |

| Not tested | Why |
| --- | --- |
| LangChain, n8n, Dify | Only the Python SDK was run |
| Windows by hand | CI runs the tests on Ubuntu, I use macOS |
| DuckDuckGo search fallback | It answered with a bot check during testing. scrapefire reports that and does not try to get around it, so use SearXNG |
| Large crawls (thousands of pages) | The biggest run was a few dozen pages |

## Licence

MIT, see [LICENSE](LICENSE). Scrapling is BSD 3-Clause. No Firecrawl engine code is in this repository: it answers the same API, which I took from Firecrawl's MIT-licensed SDKs and public docs. [NOTICE](NOTICE) has the details. scrapefire is not affiliated with Firecrawl or Scrapling.

Please scrape politely. Crawls respect robots.txt unless you turn that off, and you are responsible for following each site's terms.
