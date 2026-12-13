# Contributing

Thanks for helping with scrapefire.

By taking part you agree to the [Code of Conduct](CODE_OF_CONDUCT.md).

## Reporting a bug or asking for a feature

Open an [issue](https://github.com/Gitguy268/scrapefire/issues/new/choose) and use the template. For a bug, include the URL (if it is public), the options you sent and `metadata.enginesTried` from the result.

Report security problems privately: see [SECURITY.md](SECURITY.md).

## Making a change

1. Fork the repository and create a branch from `main`.
2. Set it up. You need Python 3.10 or newer.

   ```sh
   python -m venv .venv && . .venv/bin/activate
   pip install -e ".[dev]"
   python -m patchright install chromium
   ```

3. Make your change. Keep commits small, each with a clear message.
4. Run the checks below. If you changed options or output, update README.md.
5. Open a pull request and fill in the template.

## Checks

```sh
ruff check .
pytest -q
python bench/run.py      # optional: hits about 20 public sites, takes about 5 minutes
```

The tests need no internet: they serve a small site, a fake SearXNG and a fake LLM on 127.0.0.1, and run the real firecrawl-py SDK against scrapefire.

## Layout

| Path | What |
| --- | --- |
| `src/scrapefire/fetch.py` | Picks the Scrapling engine and escalates: HTTP, then browser, then stealth |
| `src/scrapefire/content.py` | Main-content cleaning, markdown, links, metadata |
| `src/scrapefire/scrape.py` | One URL to one document: formats, cache, LLM, adaptive selectors |
| `src/scrapefire/cache.py` | SQLite cache and change tracking |
| `src/scrapefire/mapper.py` | robots.txt, sitemaps, `/map` |
| `src/scrapefire/crawl.py` | Crawl and batch jobs |
| `src/scrapefire/search.py` | SearXNG or DuckDuckGo |
| `src/scrapefire/llm.py` | OpenAI-compatible JSON extraction and summaries |
| `src/scrapefire/api.py` | The Firecrawl-compatible REST API |
| `src/scrapefire/cli.py`, `mcp_server.py` | Command line and MCP server |
| `bench/` | The benchmark in the README |
