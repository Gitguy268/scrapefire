"""Fetch a page with the cheapest Scrapling engine that works, escalating when the page pushes back."""

import asyncio
import base64
import os
import re
from dataclasses import dataclass, field

import lxml.html
from scrapling.fetchers import AsyncFetcher, AsyncStealthySession

LEVELS = ("http", "browser", "stealth")
BLOCK_STATUS = {401, 403, 429, 503}
CHALLENGE = re.compile(
    r"cf-chl|challenge-platform|cf_chl_opt|<title>\s*(just a moment|attention required|access denied)|"
    r"captcha-delivery|px-captcha|_incapsula_|datadome",
    re.I,
)
MIN_TEXT = 250  # fewer visible characters than this, plus scripts, means a JS shell


@dataclass
class Page:
    url: str
    status: int
    html: str
    headers: dict = field(default_factory=dict)
    engine: str = "http"
    screenshot: str | None = None
    tried: list = field(default_factory=list)
    raw: bytes = b""


def visible_text_len(html: str) -> int:
    try:
        doc = lxml.html.fromstring(html)
    except (ValueError, lxml.etree.ParserError):
        return 0
    for el in doc.xpath("//script|//style|//noscript|//template"):
        el.drop_tree()
    return len(" ".join(doc.text_content().split()))


def verdict(page: Page) -> str | None:
    """Which engine this result calls for: None when it is good, else 'browser' or 'stealth'."""
    if page.status in BLOCK_STATUS or CHALLENGE.search(page.html[:20000]):
        return "stealth"
    if "<script" in page.html.lower() and visible_text_len(page.html) < MIN_TEXT:
        return "browser"
    return None


class Browser:
    """One shared stealth Chromium per event loop: launching per page costs seconds, and sessions cannot cross loops."""

    def __init__(self):
        self.loops = {}

    async def get(self):
        entry = self.loops.setdefault(asyncio.get_running_loop(), {"lock": asyncio.Lock(), "session": None})
        async with entry["lock"]:
            if entry["session"] is None:
                pages = int(os.environ.get("SCRAPEFIRE_BROWSER_PAGES", "4"))
                session = AsyncStealthySession(headless=True, max_pages=pages, hide_canvas=True)
                await session.__aenter__()
                entry["session"] = session
            return entry["session"]

    async def close(self):
        entry = self.loops.pop(asyncio.get_running_loop(), None)
        if entry and entry["session"] is not None:
            await entry["session"].__aexit__(None, None, None)


BROWSER = Browser()


async def _http(url, timeout_ms, headers):
    r = await AsyncFetcher.get(
        url, impersonate="chrome", timeout=timeout_ms / 1000, headers=headers or None, follow_redirects=True, retries=1
    )
    return r


async def _browser(url, timeout_ms, headers, wait_ms, stealth, shot):
    session = await BROWSER.get()
    action = None
    if shot is not None:
        async def action(page):
            shot["png"] = await page.screenshot(full_page=shot["full"], type="png")

    return await session.fetch(
        url,
        timeout=timeout_ms,
        wait=wait_ms,
        network_idle=True,
        disable_resources=shot is None,
        extra_headers=headers or None,
        solve_cloudflare=stealth,
        page_action=action,
    )


async def fetch(
    url: str,
    engine: str = "auto",
    timeout_ms: int = 30000,
    wait_ms: int = 0,
    headers: dict | None = None,
    screenshot: str | None = None,  # None, "viewport" or "full"
) -> Page:
    if engine not in ("auto", *LEVELS):
        raise ValueError(f"unknown engine {engine!r}")
    auto = engine == "auto"
    level = "http" if auto else engine
    if auto and (screenshot or wait_ms):
        level = "browser"  # only a browser can wait or take pictures
    tried, last_error, page = [], None, None
    while True:
        shot = {"full": screenshot == "full"} if screenshot and level != "http" else None
        try:
            if level == "http":
                r = await _http(url, timeout_ms, headers)
            else:
                r = await _browser(url, timeout_ms, headers, wait_ms, level == "stealth", shot)
            page = Page(
                url=str(r.url),
                status=r.status,
                html=r.body.decode(r.encoding or "utf-8", errors="replace"),
                headers=dict(r.headers or {}),
                engine=level,
                raw=r.body,
            )
            if shot and shot.get("png"):
                page.screenshot = "data:image/png;base64," + base64.b64encode(shot["png"]).decode()
            tried.append(level)
            want = verdict(page) if auto else None
        except Exception as e:  # noqa: BLE001 - any engine failure is a reason to try the next one
            last_error, want = e, LEVELS[min(LEVELS.index(level) + 1, 2)]
            tried.append(f"{level}:error")
        # a thin page that is still thin in a real browser is just a small page
        if not auto or want is None or level == "stealth" or (want == "browser" and level == "browser"):
            break
        level = LEVELS[max(LEVELS.index(want), LEVELS.index(level) + 1)]
    if page is None:
        raise RuntimeError(f"all engines failed for {url}: {last_error}") from last_error
    page.tried = tried
    return page
