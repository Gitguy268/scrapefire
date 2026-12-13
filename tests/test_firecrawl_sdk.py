"""The real Firecrawl Python SDK, pointed at scrapefire, must work unchanged."""

import httpx
import pytest
from firecrawl import Firecrawl


@pytest.fixture(scope="module")
def fc(api):
    return Firecrawl(api_key="fc-anything", api_url=api)


def test_scrape(fc, site):
    doc = fc.scrape(site + "/", formats=["markdown", "links"])
    assert "# Welcome" in doc.markdown and site + "/a" in doc.links
    assert doc.metadata.title == "Home" and doc.metadata.status_code == 200


def test_crawl(fc, site):
    job = fc.crawl(site + "/", limit=3, poll_interval=1)
    assert job.status == "completed" and len(job.data) == 3
    assert all(d.markdown for d in job.data)


def test_batch_scrape(fc, site):
    job = fc.batch_scrape([site + "/a", site + "/b"], formats=["markdown"], poll_interval=1)
    assert job.status == "completed"
    assert sorted(d.metadata.title for d in job.data) == ["A", "B"]


def test_map(fc, site):
    links = [link.url for link in fc.map(site + "/").links]
    assert site + "/only-in-sitemap" in links


def test_search(fc, site):
    res = fc.search("fixture", limit=2)
    assert [r.url for r in res.web] == [site + "/a", site + "/b"]
    assert res.web[0].title == "A about fixture"


def test_extract(fc, site):
    res = fc.extract(urls=[site + "/a"], prompt="Get the title", schema={"type": "object"}, poll_interval=1)
    assert res.status == "completed" and res.data == {"title": "Page A", "has_welcome": False}


def test_v1_shapes(api, site):
    r = httpx.post(api + "/v1/map", json={"url": site + "/"}).json()
    assert r["success"] and isinstance(r["links"][0], str)
    r = httpx.post(api + "/v1/search", json={"query": "x"}).json()
    assert isinstance(r["data"], list)


def test_bad_input(api):
    r = httpx.post(api + "/v2/scrape", json={"url": "file:///etc/passwd"})
    assert r.status_code == 400 and r.json()["success"] is False
    assert httpx.get(api + "/v2/crawl/nope").status_code == 404


def test_api_key(api, monkeypatch):
    monkeypatch.setenv("SCRAPEFIRE_API_KEY", "secret")
    assert httpx.post(api + "/v2/map", json={"url": "http://x"}).status_code == 401
    ok = httpx.post(api + "/v2/scrape", json={"url": "bad"}, headers={"Authorization": "Bearer secret"})
    assert ok.status_code == 400  # got past auth
