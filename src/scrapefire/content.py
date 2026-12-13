"""Turn fetched HTML into Firecrawl-style document fields."""

import re

import lxml.html
from lxml.etree import ParserError
from markdownify import markdownify

DROP = "//script|//style|//noscript|//template|//iframe|//svg|//canvas|//link|//meta|//object|//embed"
HIDDEN = (
    "//*[@hidden] | //*[@aria-hidden='true'] | //input[@type='hidden'] | "
    "//*[contains(translate(@style,' ',''),'display:none') or contains(translate(@style,' ',''),'visibility:hidden')]"
)
BOILER_TAGS = ".//nav|.//footer|.//aside|.//form|.//dialog"
JUNK = re.compile(
    r"(^|[\s_-])(nav|navbar|navigation|menu|footer|header|sidebar|breadcrumbs?|cookies?|consent|gdpr|"
    r"banner|advert|ads?|social|share|sharing|related|newsletter|subscribe|popup|modal|skip-link|toc)([\s_-]|$)",
    re.I,
)


def parse(html: str, base: str):
    try:
        doc = lxml.html.fromstring(html or "<html></html>")
    except (ParserError, ValueError):
        doc = lxml.html.fromstring("<html></html>")
    try:
        doc.make_links_absolute(base, resolve_base_href=True)
    except ValueError:
        pass  # a malformed href somewhere; keep the links as they are
    return doc


def _text_len(el) -> int:
    return len(" ".join(el.text_content().split()))


def _drop(els):
    for el in els:
        if el.getparent() is not None:
            el.drop_tree()


def clean(doc, only_main: bool = True, include=(), exclude=()):
    """Return the element that holds the readable content, with noise removed. Mutates doc."""
    _drop(doc.xpath(DROP))
    _drop(doc.xpath(HIDDEN))  # hidden text is where prompt injections hide
    for sel in exclude or ():
        _drop(doc.cssselect(sel))
    if include:
        root = lxml.html.Element("div")
        for sel in include:
            for el in doc.cssselect(sel):
                root.append(el)
        return root
    body = (doc.xpath("//body") or [doc])[0]
    if not only_main:
        return body
    total = _text_len(body) or 1
    in_main = False
    for xp in ("//main", "//*[@role='main']", "//article"):
        found = doc.xpath(xp)
        if len(found) == 1 and _text_len(found[0]) > 0.3 * total:
            body, in_main = found[0], True
            break
    total = _text_len(body) or 1

    def is_junk(el):
        m = JUNK.search(f"{el.get('class', '')} {el.get('id', '')}")
        # inside <main> or <article> a "header" is the article's own title block
        return m and not (in_main and m.group(2).lower() == "header")

    junk = body.xpath(BOILER_TAGS + ("" if in_main else "|.//header"))
    junk += [el for el in body.iter() if isinstance(el.tag, str) and is_junk(el)]
    # never drop a block that holds most of the page: that is the content, whatever its class says
    _drop([el for el in junk if el is not body and _text_len(el) < 0.5 * total])
    return body


def to_markdown(el) -> str:
    for img in el.xpath(".//img[starts-with(@src,'data:')]"):
        img.set("src", "")  # base64 blobs drown the text
    md = markdownify(lxml.html.tostring(el, encoding="unicode"), heading_style="ATX", bullets="-")
    md = re.sub(r"[ \t]+\n", "\n", md)
    return re.sub(r"\n{3,}", "\n\n", md).strip()


def links(doc) -> list[str]:
    out = dict.fromkeys(h.split("#")[0] for h in doc.xpath("//a/@href") if h.startswith(("http://", "https://")))
    return [u for u in out if u]


def images(doc) -> list[str]:
    return list(dict.fromkeys(s for s in doc.xpath("//img/@src") if s.startswith(("http://", "https://"))))


def metadata(doc) -> dict:
    md = {}
    title = doc.xpath("string(//title)").strip()
    if title:
        md["title"] = title
    lang = doc.xpath("string(//html/@lang)").strip()
    if lang:
        md["language"] = lang
    for m in doc.xpath("//meta[@content]"):
        name = (m.get("name") or m.get("property") or m.get("itemprop") or "").strip()
        if not name or name.startswith("http"):
            continue
        parts = re.split(r"[:._-]", name)
        key = parts[0].lower() + "".join(p[:1].upper() + p[1:] for p in parts[1:])
        md.setdefault(key, m.get("content"))
    return md
