"""Audit article metadata offline or fetch only the production HTML and image bytes."""
from __future__ import annotations

import argparse
import concurrent.futures
from html.parser import HTMLParser
import json
from pathlib import Path
import sys
import urllib.request
from xml.etree import ElementTree as ET

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import build
from scripts import editorial


class Metadata(HTMLParser):
    def __init__(self):
        super().__init__()
        self.tags, self.links, self.scripts, self.ld = {}, [], [], []
        self.in_ld = self.in_title = False
        self.title = ""

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag == "title":
            self.in_title = True
        if tag == "meta":
            self.tags[a.get("property", a.get("name"))] = a.get("content")
        if tag == "link" and a.get("rel") == "canonical":
            if "canonical" in self.tags:
                raise ValueError("duplicate canonical")
            self.tags["canonical"] = a.get("href")
        if tag == "a":
            self.links.append(a.get("href"))
        if tag == "script":
            self.in_ld = a.get("type") == "application/ld+json"
            if "src" in a:
                self.scripts.append(a["src"].split("?")[0])

    def handle_endtag(self, tag):
        if tag == "title":
            self.in_title = False
        if tag == "script":
            self.in_ld = False

    def handle_data(self, data):
        if self.in_title:
            self.title += data
        if self.in_ld:
            self.ld.append(json.loads(data))


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None


def read(url):
    if not url.startswith("https://people.databrew.co.kr/"):
        raise ValueError("unexpected production host")
    req = urllib.request.Request(url, headers={"User-Agent": "databrew-static-audit/1.0"})
    with urllib.request.build_opener(NoRedirect).open(req, timeout=25) as res:
        if res.status != 200:
            raise ValueError(f"HTTP {res.status}")
        return res.read()


def check(site, item, page):
    html = Metadata()
    html.feed(page)
    if len(html.ld) != 1:
        raise ValueError("expected one structured article")
    ld = html.ld[0]
    url = build.abs_url(site, item)
    images = build.article_images(site, item)
    image = images[0]
    width, height = item.get("_discover_size", item["_size"])
    alt = item["discover_review"]["alt"] if item.get("_discover_size") else f"숫자로 보는 {item['name']} 인포그래픽"
    tags = html.tags
    expected = {
        "canonical": url, "og:url": url, "og:type": "article",
        "og:title": build.share_title(site, item), "description": " ".join(item["descriptions"]),
        "article:published_time": item["date"], "article:modified_time": item["modified"],
        "og:image": image, "twitter:image": image, "author": "databrew",
        "robots": "index, follow, max-image-preview:large",
        "og:image:width": str(width), "og:image:height": str(height),
        "og:image:alt": alt, "twitter:image:alt": alt,
    }
    problems = [k for k, v in expected.items() if tags.get(k) != v]
    if html.title != expected["og:title"] or "width=device-width" not in (tags.get("viewport") or ""):
        problems.append("title/viewport")
    if (ld.get("@type") != "Article" or ld.get("datePublished") != item["date"]
            or ld.get("dateModified") != item["modified"] or ld.get("image") != images or ld.get("url") != url
            or ld.get("headline") != expected["og:title"] or ld.get("description") != expected["description"]
            or ld.get("mainEntityOfPage", {}).get("@id") != url
            or any(ld.get(key, {}).get("name") != "databrew" for key in ["author", "publisher"])):
        problems.append("Article")
    if any(site["hub_url"].rstrip("/") + "/" + p + "/" not in html.links for p in editorial.POLICIES):
        problems.append("policy links")
    if sum(path.endswith("/databrew-analytics.js") for path in html.scripts) != 1:
        problems.append("SDK")
    if any(x not in page for x in ["출처·기준일", "AI ·", "검증 ·", item["image"]]):
        problems.append("article credits")
    if problems:
        raise ValueError(", ".join(problems))
    return image


def check_sitemap(site, items, xml):
    namespace = "{http://www.sitemaps.org/schemas/sitemap/0.9}"
    image = "{http://www.google.com/schemas/sitemap-image/1.1}"
    urls = ET.fromstring(xml).findall(namespace + "url")
    entries = {node.findtext(namespace + "loc"): node for node in urls}
    if len(entries) != len(urls) or site["site_url"] + "/" not in entries:
        raise ValueError("duplicate sitemap URL or missing homepage")
    for item in items:
        url = build.abs_url(site, item)
        node = entries.get(url)
        if node is None or node.findtext(namespace + "lastmod") != (item["modified"] or item["date"]):
            raise ValueError(f"sitemap URL/date mismatch {url}")
        links = [n.findtext(image + "loc") for n in node.findall(image + "image")]
        if links != build.article_images(site, item):
            raise ValueError(f"sitemap images mismatch {url}")


def verify_article(site, item, get):
    check(site, item, get(item["_path"]).decode("utf-8"))
    for image in build.article_images(site, item):
        path = image.removeprefix(site["site_url"] + "/")
        if get(path) != (ROOT / path).read_bytes():
            raise ValueError(f"image bytes mismatch {path}")


def verify_output(site, items, out):
    check_sitemap(site, items, (out / "sitemap.xml").read_bytes())
    def get(path):
        file = out / path
        return (file / "index.html" if path.endswith("/") else file).read_bytes()
    for item in items:
        verify_article(site, item, get)


def audit(live=False):
    site, items = build.load()
    def get(path):
        return read(site["site_url"] + "/" + path)

    check_sitemap(site, items, get("sitemap.xml") if live else build.build_sitemap(site, items))
    def one(idx):
        item = items[idx]
        try:
            if live:
                verify_article(site, item, get)
            else:
                check(site, item, build.build_person(site, items, idx))
        except Exception as exc:
            return item["slug"] + " " + str(exc)
        return None

    with concurrent.futures.ThreadPoolExecutor(max_workers=3) as pool:
        failures = list(filter(None, pool.map(one, range(len(items)))))
    print(json.dumps({"mode":"live" if live else "offline", "total":len(items),
                      "verified":len(items) - len(failures), "errors":failures,
                      "with_modified_date":sum(bool(i["modified"]) for i in items),
                      "with_source_records":sum(bool(i["sources"]) for i in items),
                      "wide_approved":sum(bool(i.get("_discover_size")) for i in items),
                      "wide_missing":[i["slug"] for i in items if not i.get("_discover_size")]}))
    return not failures and bool(items)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--live", action="store_true")
    sys.exit(0 if audit(parser.parse_args().live) else 1)
