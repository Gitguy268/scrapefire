Run on 2026-12-13

| Setup | Success | Median time (s) | Total time (s) |
|---|---|---|---|
| scrapling-http | 14/19 | 0.43 | 8.7 |
| scrapling-stealth | 19/19 | 6.73 | 256.0 |
| scrapefire | 19/19 | 0.40 | 39.6 |
| scrapefire-cached | 19/19 | 0.00 | 0.0 |

| URL | Kind | scrapling-http | scrapling-stealth | scrapefire | scrapefire-cached |
|---|---|---|---|---|---|
| https://quotes.toscrape.com/ | static | ✓ 0.6s | ✓ 6.7s | ✓ 0.4s | ✓ 0.0s |
| https://books.toscrape.com/ | static | ✓ 0.5s | ✓ 6.5s | ✓ 0.6s | ✓ 0.0s |
| https://www.scrapethissite.com/pages/simple/ | static | ✓ 0.9s | ✓ 7.2s | ✓ 0.9s | ✓ 0.0s |
| https://httpbin.org/html | static | ✓ 0.4s | ✓ 5.9s | ✓ 0.4s | ✓ 0.0s |
| https://www.python.org/ | static | ✓ 0.2s | ✓ 7.0s | ✓ 0.2s | ✓ 0.0s |
| https://en.wikipedia.org/wiki/Web_scraping | static | ✓ 0.7s | ✓ 6.1s | ✓ 0.2s | ✓ 0.0s |
| https://docs.python.org/3/library/asyncio.html | docs | ✓ 0.1s | ✓ 6.3s | ✓ 0.2s | ✓ 0.0s |
| https://developer.mozilla.org/en-US/docs/Web/HTML | docs | ✓ 0.2s | ✓ 7.0s | ✓ 0.2s | ✓ 0.0s |
| https://scrapling.readthedocs.io/en/latest/ | docs | ✓ 0.5s | ✓ 7.2s | ✓ 0.2s | ✓ 0.0s |
| https://docs.firecrawl.dev/introduction | docs | ✓ 0.5s | ✓ 6.8s | ✓ 0.3s | ✓ 0.0s |
| https://news.ycombinator.com/ | static | ✓ 0.7s | ✓ 6.6s | ✓ 0.6s | ✓ 0.0s |
| https://github.com/D4Vinci/Scrapling | static | ✓ 0.8s | ✓ 10.2s | ✓ 0.4s | ✓ 0.0s |
| https://quotes.toscrape.com/js/ | js | ✗ 0.4s | ✓ 6.3s | ✓ 2.4s | ✓ 0.0s |
| https://www.scrapingcourse.com/javascript-rendering | js | ✗ 0.9s | ✓ 8.1s | ✓ 3.1s | ✓ 0.0s |
| https://react.dev/ | js | ✓ 0.3s | ✓ 6.2s | ✓ 0.2s | ✓ 0.0s |
| https://vuejs.org/ | js | ✓ 0.4s | ✓ 6.6s | ✓ 0.2s | ✓ 0.0s |
| https://www.scrapingcourse.com/cloudflare-challenge | cloudflare | ✗ 0.1s | ✓ 73.4s | ✓ 14.9s | ✓ 0.0s |
| https://nopecha.com/demo/cloudflare | cloudflare | ✗ 0.2s | ✓ 66.1s | ✓ 7.5s | ✓ 0.0s |
| https://www.scrapingcourse.com/antibot-challenge | antibot | ✗ 0.2s | ✓ 5.9s | ✓ 6.5s | ✓ 0.0s |
