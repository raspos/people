"""Notify Naver only after a reviewed publication reaches the production Pages site."""
from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import time
import urllib.request
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.robotparser import RobotFileParser

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import build
from scripts.check_articles import NoRedirect, check_sitemap, verify_article

HOST = "people.databrew.co.kr"
BASE = "https://" + HOST + "/"
ENDPOINT = "https://searchadvisor.naver.com/indexnow"
FIELDS = ("name", "article_title", "subtitle", "description", "image", "discover_image",
          "category", "links", "source_line", "sources", "verification", "ai_usage")


def changed(items, paths, previous):
    """Ignore drafts, reformatting, date-only edits and changes to the site template."""
    selected = []
    for item in items:
        if item.get("status") != "published":
            continue
        path = f"content/published/{item['date']}-{item['slug']}.json"
        if path in paths:
            old = previous(path)
            new = json.loads((ROOT / path).read_text(encoding="utf-8"))
            if old is None or any(old.get(k) != new.get(k) for k in FIELDS):
                selected.append(item)
                continue
        if item["image"] in paths or item.get("discover_image") in paths:
            selected.append(item)
    return selected


def from_push(items, before):
    if not re.fullmatch(r"[a-f0-9]{40}", before) or before == "0" * 40:
        raise ValueError("No safe push baseline; historical articles will not be submitted")

    def git(*args):
        return subprocess.check_output(["git", *args], cwd=ROOT).decode("utf-8")

    git("merge-base", "--is-ancestor", before, "HEAD")
    paths = set(git("diff", "--no-renames", "--name-only", "--diff-filter=AM",
                    before, "HEAD", "--", "content/published", "images").splitlines())
    existing = set(git("ls-tree", "-r", "--name-only", before, "--", "content/published").splitlines())
    return changed(items, paths, lambda p: json.loads(git("show", before + ":" + p)) if p in existing else None)


def key():
    token = os.environ.get("NAVER_INDEXNOW_KEY", "").strip()
    if not re.fullmatch(r"[0-9a-f]{48}", token):
        raise ValueError("NAVER_INDEXNOW_KEY missing or invalid")
    return token


def fetch(path):
    if not re.fullmatch(r"[A-Za-z0-9/_.-]+", path) or ".." in path or path.startswith("/"):
        raise ValueError("unexpected public path")
    request = urllib.request.Request(BASE + path, headers={"User-Agent": "databrew-publish-check/1.0"})
    with urllib.request.build_opener(NoRedirect).open(request, timeout=20) as res:
        if res.status != 200 or any(re.search(r"\b(noindex|none)\b", v, re.I)
                                    for v in res.headers.get_all("X-Robots-Tag", [])):
            raise ValueError("production content is inaccessible or not indexable")
        return res.read()


def verify(site, items, selected, token, get=fetch):
    if site["site_url"] + "/" != BASE:
        raise ValueError("unexpected site")
    if get(token + ".txt") != token.encode("ascii"):
        raise ValueError("ownership proof mismatch")
    if not selected:
        return []
    rules = RobotFileParser()
    rules.parse(get("robots.txt").decode("utf-8").splitlines())
    check_sitemap(site, items, get("sitemap.xml"))
    urls = set()
    for item in selected:
        path = item["_path"]
        if not re.fullmatch(r"\d{4}/\d{2}/\d{2}/[a-z0-9-]+/", path) or not rules.can_fetch("Yeti", BASE + path):
            raise ValueError("disallowed path")
        page = get(path)
        expected = build.build_person(site, items, items.index(item))
        if page.decode("utf-8").replace("\r\n", "\n") != expected.replace("\r\n", "\n"):
            raise ValueError("published HTML differs from this release")
        verify_article(site, item, lambda p: page if p == path else get(p))
        urls.add(BASE + path)
    return sorted(urls)


def submit(urls, token, opener=None):
    if not urls:
        return "IndexNow · proof verified, no editorial changes, no request"
    if len(urls) > 10000 or not all(re.fullmatch(re.escape(BASE) + r"\d{4}/\d{2}/\d{2}/[a-z0-9-]+/", u) for u in urls):
        raise ValueError("invalid URL batch")
    data = json.dumps({"host": HOST, "key": token, "urlList": urls}).encode("utf-8")
    req = urllib.request.Request(ENDPOINT, data=data, headers={"Content-Type": "application/json; charset=utf-8"})
    with (opener or urllib.request.build_opener(NoRedirect)).open(req, timeout=20) as res:
        if res.status not in (200, 202):
            raise ValueError(f"IndexNow HTTP {res.status}")
        state = "received" if res.status == 200 else "proof pending"
        return f"IndexNow · HTTP {res.status} · {state} · {len(urls)} URL(s) · indexing unconfirmed"


def run():
    token = key()
    if sys.argv[1:] == ["--proof"]:
        (ROOT / "_site" / (token + ".txt")).write_text(token, encoding="ascii")
        return
    if (sys.argv[1:] != ["--notify"] or os.getenv("GITHUB_EVENT_NAME") != "push"
            or os.getenv("GITHUB_REF") != "refs/heads/main" or os.getenv("GITHUB_REPOSITORY") != "raspos/people"):
        raise ValueError("restricted to published main pushes")
    site, items = build.load()
    selected = from_push(items, os.getenv("BEFORE", ""))
    # Retry static reads only while the Pages CDN is updating. Never retry an ambiguous POST.
    for attempt in range(4):
        try:
            urls = verify(site, items, selected, token)
            break
        except (ValueError, URLError, TimeoutError) as exc:
            if attempt == 3 or getattr(exc, "code", None) in (401, 403, 429):
                raise
            time.sleep(15)
    print(submit(urls, token))
    for url in urls:
        print(url)


if __name__ == "__main__":
    try:
        run()
    except HTTPError as exc:
        raise SystemExit(f"IndexNow HTTP {exc.code}, no automatic resubmission") from None
    except (OSError, ValueError, subprocess.CalledProcessError) as exc:
        # No proof URL, submission body or credential in diagnostic output.
        raise SystemExit(f"IndexNow · {type(exc).__name__} · {str(exc) if isinstance(exc, ValueError) else 'check release and connectivity'}") from None
