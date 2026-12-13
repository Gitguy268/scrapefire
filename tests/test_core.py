from conftest import PAGES, run

from scrapefire.crawl import crawl, new_job
from scrapefire.fetch import Page, verdict
from scrapefire.llm import parse_json
from scrapefire.mapper import map_site
from scrapefire.scrape import scrape


def test_verdict():
    assert verdict(Page("u", 200, "<p>" + "text " * 100 + "</p>")) is None
    assert verdict(Page("u", 200, "<div id=app></div><script src=x.js></script>")) == "browser"
    assert verdict(Page("u", 403, "<p>no</p>")) == "stealth"
    assert verdict(Page("u", 200, "<title>Just a moment...</title>" + "x " * 300)) == "stealth"


def test_parse_json():
    assert parse_json('<think>a</think>```json\n{"a": 1}\n```') == {"a": 1}
    assert parse_json('Sure! Here it is: {"a": [1, 2]} hope that helps') == {"a": [1, 2]}


def test_static_page_stays_on_http(site):
    doc = run(scrape(site + "/", {"formats": ["markdown", "links", "html"]}))
    md, meta = doc["markdown"], doc["metadata"]
    assert meta["engine"] == "http" and meta["enginesTried"] == ["http"]
    assert meta["title"] == "Home" and meta["description"] == "Fixture home" and meta["ogTitle"] == "OG Home"
    assert meta["language"] == "en" and meta["statusCode"] == 200
    assert "# Welcome" in md and "real content" in md
    for junk in ("NAVJUNK", "COOKIEJUNK", "FOOTERJUNK", "HIDDENJUNK"):
        assert junk not in md
    assert f"]({site}/a)" in md  # links made absolute
    assert site + "/b" in doc["links"] and "https://elsewhere.example/" in doc["links"]
    assert "<script" not in doc["html"]


def test_header_inside_main_is_content(site):
    md = run(scrape(site + "/article", {}))["markdown"]
    assert "# Article Title" in md and "Intro line." in md and "SITEHEADERJUNK" not in md


def test_full_page_keeps_nav(site):
    md = run(scrape(site + "/", {"onlyMainContent": False}))["markdown"]
    assert "NAVJUNK" in md and "FOOTERJUNK" in md and "HIDDENJUNK" not in md


def test_js_page_escalates_to_browser(site):
    doc = run(scrape(site + "/js", {}))
    assert doc["metadata"]["enginesTried"] == ["http", "browser"]
    assert "Rendered by JS" in doc["markdown"]


def test_screenshot(site):
    doc = run(scrape(site + "/b", {"formats": ["screenshot"]}))
    assert doc["screenshot"].startswith("data:image/png;base64,")


def test_cache_and_change_tracking(site):
    url = site + "/changing"
    assert run(scrape(url, {"maxAge": 60000}))["metadata"]["cacheState"] == "miss"
    assert run(scrape(url, {"maxAge": 60000}))["metadata"]["cacheState"] == "hit"
    assert run(scrape(url, {"formats": ["markdown", "changeTracking"]}))["changeTracking"]["changeStatus"] == "new"
    assert run(scrape(url, {"formats": ["markdown", "changeTracking"]}))["changeTracking"]["changeStatus"] == "same"
    PAGES["/changing"] = "<html><body><p>version two</p></body></html>"
    ct = run(scrape(url, {"formats": ["markdown", "changeTracking"]}))["changeTracking"]
    assert ct["changeStatus"] == "changed" and "+version two" in ct["diff"]["text"]
    # a cached result is still served until maxAge runs out
    assert "version one" in run(scrape(url, {"maxAge": 60000}))["markdown"]


def test_adaptive_selectors_survive_redesign(site):
    url = site + "/product"
    assert run(scrape(url, {"selectors": {"price": "#price"}}))["selectors"]["price"] == ["$10"]
    PAGES["/product"] = "<html><body><section class='price-box'><span class='cost'>$12</span></section></body></html>"
    assert run(scrape(url, {"selectors": {"price": "#price"}}))["selectors"]["price"] == ["$12"]


def test_map(site):
    urls = [d["url"] for d in run(map_site(site + "/"))]
    assert site + "/only-in-sitemap" in urls and site + "/js" in urls
    assert "https://elsewhere.example/" not in urls
    found = run(map_site(site + "/", search="sitemap"))
    assert found[0]["url"] == site + "/only-in-sitemap"


def test_crawl_robots_paths_depth(site):
    job = new_job("crawl")
    run(crawl(job, site + "/", {"excludePaths": ["^/js"], "maxDiscoveryDepth": 1, "sitemap": "skip"}))
    got = {d["metadata"]["sourceURL"] for d in job["data"]}
    assert got == {site + "/", site + "/a", site + "/b"}  # /a/deep is depth 2, /js excluded, /private blocked
    assert site + "/private/x" in job["robotsBlocked"]
    assert all("links" not in d for d in job["data"])

    job = new_job("crawl")
    run(crawl(job, site + "/", {"limit": 2}))
    assert job["completed"] == 2


def test_crawl_ignore_robots(site):
    job = new_job("crawl")
    run(crawl(job, site + "/", {"ignoreRobotsTxt": True, "includePaths": ["^/private", "^/$"], "sitemap": "skip"}))
    assert site + "/private/x" in {d["metadata"]["sourceURL"] for d in job["data"]}


def test_json_format_with_llm_fallback(site, llm):
    llm.calls.clear()
    doc = run(scrape(site + "/a", {"formats": ["markdown", {"type": "json", "schema": {"type": "object"}}]}))
    assert doc["json"] == {"title": "Page A", "has_welcome": False}
    assert [c.get("response_format", {}).get("type") for c in llm.calls] == ["json_schema", "json_object"]
