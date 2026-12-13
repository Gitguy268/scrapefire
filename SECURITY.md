# Security policy

## Reporting a vulnerability

Please report security problems privately, not in a public issue.

Use GitHub's private reporting form: <https://github.com/Gitguy268/scrapefire/security/advisories/new>

Include what you found, how to reproduce it, and your OS and Python version. You should get a reply within a week. Please give the fix time to ship before you publish details.

## Things to know

scrapefire fetches any URL it is given, including addresses on your own network. That is what a local scraper is for, and it is also why the server binds to 127.0.0.1 by default. If you bind it to another address, set `SCRAPEFIRE_API_KEY` first, and don't expose it to people you don't trust.

Page text goes to the LLM you configure (`LLM_BASE_URL`). With a cloud endpoint, the pages you extract from leave your machine.

The most useful reports are about:

- a way past `SCRAPEFIRE_API_KEY`;
- page content that gets scrapefire to fetch, write or run something it wasn't asked to;
- hidden page text that survives cleaning and reaches the markdown or the LLM;
- the GitHub Actions workflows in this repository.

## Supported versions

Only the latest release and the `main` branch are supported.
