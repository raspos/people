#!/usr/bin/env python3
"""숫자로 보는 — 정적 사이트 생성기 (파이썬 표준 라이브러리만 사용)

content/published/*.json + images/ + assets/ + site.json  →  _site/

    python build.py                      # _site/ 생성
    python build.py --check              # 데이터 검사만
    python build.py --content 다른폴더    # 다른 발행 폴더로 생성(시험용)

발행 파일 형식은 schemas/person.schema.json (발행 때 image·seq 가 붙음). 초안은 읽지 않는다.
"""
from __future__ import annotations

import datetime as dt
import hashlib
import html
import json
import re
import shutil
import struct
import sys
from pathlib import Path

from scripts import editorial

ROOT = Path(__file__).resolve().parent
OUT = ROOT / "_site"
WEEKDAYS = "월화수목금토일"
CATEGORIES = ("정치", "경제·기업", "스포츠", "문화·연예", "사회", "국제")
REQUIRED = ("slug", "name", "date", "title", "category", "image", "descriptions", "source")
SLUG_RE = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
PAGE_SIZE = 12
POLITE_RE = re.compile(r"(니다|세요|까요|어요|아요|이에요|예요|요)[.?!…]*[\"'’”)]*$")
DETAIL_REL = "../../../../"  # /YYYY/MM/DD/slug/ → 사이트 뿌리

esc = lambda s: html.escape(str(s), quote=True)


# ---------------------------------------------------------------- 데이터 ----
def image_size(path: Path) -> tuple[int, int] | None:
    data = path.read_bytes()
    if data[:8] == b"\x89PNG\r\n\x1a\n":
        return struct.unpack(">II", data[16:24])
    if data[:2] == b"\xff\xd8":  # JPEG: SOF 마커 찾기
        i = 2
        while i < len(data) - 9:
            if data[i] != 0xFF:
                i += 1
                continue
            marker = data[i + 1]
            if marker in (0xC0, 0xC1, 0xC2):
                h, w = struct.unpack(">HH", data[i + 5:i + 9])
                return w, h
            i += 2 + struct.unpack(">H", data[i + 2:i + 4])[0]
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP" and data[12:16] == b"VP8X":
        w = int.from_bytes(data[24:27], "little") + 1
        h = int.from_bytes(data[27:30], "little") + 1
        return w, h
    return None


CATEGORY_KO = {"politics": "정치", "economy": "경제·기업", "sports": "스포츠",
               "culture": "문화·연예", "society": "사회", "international": "국제"}


def content_dir() -> Path:
    if "--content" in sys.argv:
        return Path(sys.argv[sys.argv.index("--content") + 1]).resolve()
    return ROOT / "content" / "published"


def from_record(rec: dict) -> dict:
    """발행 파일(입력 스키마 + image·seq) → 사이트 생성용 항목."""
    names = [x.get("name") for x in rec.get("sources") or [] if x.get("name")]
    portrait = rec.get("portrait") or {}
    return {
        "slug": rec.get("slug"), "name": rec.get("name"), "date": rec.get("published_at"),
        "title": rec.get("article_title"), "subtitle": rec.get("subtitle", ""),
        "category": CATEGORY_KO.get(rec.get("category"), rec.get("category")),
        "image": rec.get("image"), "descriptions": rec.get("description"),
        "discover_image": rec.get("discover_image"),
        "discover_review": rec.get("discover_review"),
        "sources": rec.get("sources") or [],
        "modified": editorial.modified(rec),
        "ai_usage": rec.get("ai_usage"), "verification": rec.get("verification"),
        "keywords": rec.get("keywords") or [],
        "source": rec.get("source_line") or ", ".join(names),
        "photo_source": portrait.get("credit", ""),
        "links": [x for x in rec.get("links") or [] if x.get("name") and str(x.get("url", "")).startswith("https://")],
        "featured": bool(rec.get("featured")), "seq": rec.get("seq", 0),
        "status": rec.get("status"),
    }


def load() -> tuple[dict, list[dict]]:
    site = json.loads((ROOT / "site.json").read_text(encoding="utf-8"))
    site["site_url"] = site["site_url"].rstrip("/")
    files = sorted(content_dir().glob("*.json"))
    # A separate approval register preserves the original publication records and dates.
    register = ROOT / "content" / "discover.json"
    approved = json.loads(register.read_text(encoding="utf-8")) if register.exists() else {}
    raw, errors, warnings, seen = [], [], [], set()
    for f in files:
        rec = json.loads(f.read_text(encoding="utf-8"))
        key = f"{rec.get('published_at')}-{rec.get('slug')}"
        if key in approved:
            extra = approved[key]
            if not isinstance(extra, dict) or set(extra) != {"discover_image", "discover_review"}:
                raise ValueError(f"{key} · 가로 이미지 등록부 형식 오류")
            if any(rec.get(k) and rec[k] != extra[k] for k in extra):
                raise ValueError(f"{key} · 발행 파일과 가로 이미지 등록부 충돌")
            rec.update(extra)
        problems = editorial.review_errors(rec, ROOT)
        if "--content" not in sys.argv and key not in approved:
            problems.extend(editorial.publication_errors(rec, ROOT))
        if problems:
            errors.extend(f"{f.name} · {msg}" for msg in problems)
            rec.pop("discover_image", None)
        raw.append(from_record(rec))
    for n, item in enumerate(raw):
        tag = f"[{files[n].name}] {item.get('name', '?')}"
        if item.get("status") != "published":
            errors.append(f"{tag}: status 가 published 가 아님 — 발행 폴더에는 발행본만 둔다")
        missing = [k for k in REQUIRED if not item.get(k)]
        if missing:
            errors.append(f"{tag}: 빠진 항목 {missing}")
            continue
        if not SLUG_RE.match(item["slug"]):
            errors.append(f"{tag}: slug 는 영문 소문자·숫자·하이픈만")
        try:
            item["_date"] = dt.date.fromisoformat(item["date"])
        except ValueError:
            errors.append(f"{tag}: date 는 YYYY-MM-DD")
            continue
        item["_path"] = f"{item['_date']:%Y/%m/%d}/{item['slug']}/"
        if item["_path"] in seen:
            errors.append(f"{tag}: 같은 날 같은 slug 중복 ({item['_path']})")
        seen.add(item["_path"])
        if item["category"] not in CATEGORIES:
            errors.append(f"{tag}: category 는 {' / '.join(CATEGORIES)} 중 하나")
        if not isinstance(item["descriptions"], list) or len(item["descriptions"]) != 3:
            errors.append(f"{tag}: descriptions 는 문장 3개")
        else:  # 편집 원칙(docs/editorial.md) — 막지는 않고 알려만 준다
            n_chars = len(" ".join(item["descriptions"]))
            if not 90 <= n_chars <= 170:
                warnings.append(f"{tag}: 설명 {n_chars}자 (원칙 100~150자 안팎)")
            for s in item["descriptions"]:
                if not POLITE_RE.search(s):
                    warnings.append(f"{tag}: 존댓말로 끝나지 않는 문장 — {s[-15:]}")
        img = ROOT / item["image"]
        if not img.is_file():
            errors.append(f"{tag}: 이미지 없음 {item['image']}")
        else:
            size = image_size(img)
            item["_size"] = size or (1080, 1080)
            if size and size[0] != size[1]:
                errors.append(f"{tag}: 이미지가 1:1 이 아님 {size}")
        if item.get("discover_image"):
            candidate = ROOT / item["discover_image"]
            if not candidate.resolve().is_relative_to((ROOT / "images").resolve()) or not candidate.is_file():
                errors.append(f"{tag}: discover_image must be a local file under images/")
            else:
                ds = image_size(candidate)
                if not editorial.valid_size(ds):
                    errors.append(f"{tag}: discover_image must be >=1200px and approximately 16:9")
                else:
                    item["_discover_size"] = ds
        item.setdefault("keywords", [])
        item.setdefault("photo_source", "")
        item["_order"] = n
    for w in warnings:
        print("주의:", w)
    if errors:
        sys.exit("데이터 오류\n  " + "\n  ".join(errors))
    # 최신 발행일 먼저. 같은 날이면 대표(featured) 인물 먼저, 그다음 나중에 발행한 순(seq)
    # → api/people.json 의 items[0] 이 허브 '숫자로 보는' 칸에 걸린다
    items = sorted(raw, key=lambda x: (x["_date"], x["featured"], x["seq"]), reverse=True)
    return site, items


def fmt_date(d: dt.date) -> str:
    return f"{d:%Y.%m.%d} {WEEKDAYS[d.weekday()]}"


def file_hash(p: Path) -> str:
    return hashlib.sha1(p.read_bytes()).hexdigest()[:8]


def abs_url(site, it) -> str:
    return f"{site['site_url']}/{it['_path']}"


def share_title(site, it) -> str:
    return f"{site['title']} {it['name']} — {it['title']}"


def download_name(it) -> str:
    return f"숫자로보는_{it['name']}_{it['_date']:%Y%m%d}{Path(it['image']).suffix}"


# ---------------------------------------------------------------- 조각 ----
def head(site, *, title, desc, url, image, img_size, rel, article=False, extra=""):
    w, h = img_size
    return f"""<!doctype html>
<html lang="{site['lang']}">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{esc(title)}</title>
<meta name="description" content="{esc(desc)}">
<link rel="canonical" href="{esc(url)}">
<meta name="robots" content="index, follow, max-image-preview:large">
<meta property="og:type" content="{'article' if article else 'website'}">
<meta property="og:site_name" content="{esc(site['title'])} | {esc(site['brand'])}">
<meta property="og:locale" content="ko_KR">
<meta property="og:title" content="{esc(title)}">
<meta property="og:description" content="{esc(desc)}">
<meta property="og:url" content="{esc(url)}">
<meta property="og:image" content="{esc(image)}">
<meta property="og:image:width" content="{w}">
<meta property="og:image:height" content="{h}">
<meta name="twitter:card" content="summary_large_image">
<meta name="twitter:title" content="{esc(title)}">
<meta name="twitter:description" content="{esc(desc)}">
<meta name="twitter:image" content="{esc(image)}">
<meta name="theme-color" content="#D6D5D0">
<link rel="icon" href="{rel}assets/favicon.svg" type="image/svg+xml">
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Noto+Sans+KR:wght@400;500;700;800;900&display=swap">
<link rel="stylesheet" href="{rel}assets/style.css?v={file_hash(ROOT / 'assets/style.css')}">
<link rel="alternate" type="application/json" href="{rel}api/people.json">
<link rel="alternate" type="application/rss+xml" title="{esc(site['title'])}" href="{rel}feed.xml">
{extra}</head>
"""


def masthead(site, rel, issue_date, tag="h1"):
    issue = f'<span class="issue">{esc(fmt_date(issue_date))}</span>' if issue_date else ""
    inner = f'<a href="{rel}">{esc(site["title"])}</a>' if rel else esc(site["title"])
    return f"""<header class="masthead">
  {issue}
  <a class="logo" href="{esc(site['hub_url'])}" aria-label="databrew 메인으로"><span class="l1">data</span><span class="l2">brew</span></a>
  <{tag} class="title">{inner}</{tag}>
  <p class="tagline">{esc(site['subtitle'])}</p>
</header>"""


def footer(site):
    return f"""<footer>
  <span>{esc(site['title'])} — {esc(site['subtitle'])}</span>
  {editorial.policies(site)}
  <span>© {dt.date.today().year} <a href="{esc(site['hub_url'])}">{esc(site['brand'])}</a></span>
</footer>"""


def share(site, it, *, save_href=None):
    save = (f'<a class="btn" href="{esc(save_href)}" download="{esc(download_name(it))}">이미지 저장</a>'
            if save_href else "")
    return f"""<div class="actions" data-url="{esc(abs_url(site, it))}" data-title="{esc(share_title(site, it))}">
      {save}<button class="btn" type="button" data-share="native">공유</button>
      <button class="btn" type="button" data-share="x">X</button>
      <button class="btn" type="button" data-share="facebook">페이스북</button>
      <button class="btn" type="button" data-share="copy">링크 복사</button>
    </div>"""


def descs(it):
    return "".join(f"<span>{esc(s)}</span>" for s in it["descriptions"])


def script(rel):
    sdk_version = hashlib.sha256((ROOT / "assets/databrew-analytics.js").read_bytes()).hexdigest()[:12]
    return f'<script src="{rel}assets/app.js?v={file_hash(ROOT / "assets/app.js")}" defer></script><script src="{rel}assets/databrew-analytics.js?v={sdk_version}" defer></script>'


# ---------------------------------------------------------------- 페이지 ----
def build_index(site, items):
    latest = items[0] if items else None
    cards = []
    for n, it in enumerate(items):
        alt = f"숫자로 보는 {it['name']} 인포그래픽"
        search = " ".join([it["name"], it["title"], it["category"], *it["keywords"], *it["descriptions"]])
        w, h = it["_size"]
        hide = " hidden" if n >= PAGE_SIZE else ""
        cards.append(f"""  <li class="card" data-search="{esc(search)}" data-cat="{esc(it['category'])}" data-ym="{it['_date']:%Y-%m}" data-n="{n}"{hide}>
    <button class="shot" type="button" data-zoom="{esc(it['image'])}" data-alt="{esc(alt)}" data-save="{esc(download_name(it))}" aria-label="{esc(it['name'])} 인포그래픽 크게 보기">
      <img src="{esc(it['image'])}" alt="{esc(alt)}" width="{w}" height="{h}" loading="{'eager' if n < 3 else 'lazy'}" decoding="async">
    </button>
    <div class="body">
      <div class="meta"><time datetime="{it['date']}">{fmt_date(it['_date'])}</time><span class="cat">{esc(it['category'])}</span></div>
      <h2><a href="{esc(it['_path'])}"><span class="nm">{esc(it['name'])}</span><span class="tt">{esc(it['title'])}</span></a></h2>
      <p class="desc">{descs(it)}</p>
      {share(site, it)}
    </div>
  </li>""")

    # 카테고리: 있는 것만 누를 수 있게(0건은 흐리게)
    counts = {c: sum(1 for i in items if i["category"] == c) for c in CATEGORIES}
    chips = [f'<button type="button" class="chip" data-cat="" aria-pressed="true">전체 <b>{len(items)}</b></button>']
    for c in CATEGORIES:
        dis = " disabled" if not counts[c] else ""
        chips.append(f'<button type="button" class="chip" data-cat="{esc(c)}" aria-pressed="false"{dis}>{esc(c)} <b>{counts[c]}</b></button>')

    # 연·월 아카이브
    months: dict[str, int] = {}
    for i in items:
        k = f"{i['_date']:%Y-%m}"
        months[k] = months.get(k, 0) + 1
    opts = ['<option value="">전체 기간</option>']
    year = None
    for k in sorted(months, reverse=True):
        y, m = k.split("-")
        if y != year:
            if year:
                opts.append("</optgroup>")
            opts.append(f'<optgroup label="{y}년">')
            year = y
        opts.append(f'<option value="{k}">{y}년 {int(m)}월 ({months[k]})</option>')
    if year:
        opts.append("</optgroup>")

    names = ", ".join(i["name"] for i in items[:6])
    desc = f"{site['subtitle']}. databrew 인물 인포그래픽 연재" + (f" — {names}" if names else "")
    # 공유 미리보기는 전용 1200×630 이미지(templates/og.html → assets/og.png)
    og = f"{site['site_url']}/assets/og.png?v={file_hash(ROOT / 'assets/og.png')}"
    ld = {
        "@context": "https://schema.org", "@type": "CollectionPage",
        "name": site["title"], "description": desc, "url": site["site_url"] + "/",
        "author": {"@type": "Organization", "name": site["brand"], "url": site["hub_url"].rstrip("/") + "/author/"},
        "publisher": {"@type": "Organization", "name": site["brand"], "url": site["hub_url"]},
        "hasPart": [{"@type": "Article", "headline": share_title(site, i),
                     "url": abs_url(site, i), "datePublished": i["date"]} for i in items[:50]],
    }
    ld_text = json.dumps(ld, ensure_ascii=False).replace("<", "\\u003c")
    extra = '<meta name="naver-site-verification" content="ee0a7b3e9cfeb947d589ad63db5437712b10835c" />\n'
    extra += f'<script type="application/ld+json">{ld_text}</script>\n'
    page = head(site, title=f"{site['title']} | {site['subtitle']}", desc=desc, url=site["site_url"] + "/",
                image=og, img_size=(1200, 630), rel="", extra=extra)
    more_hidden = "" if len(items) > PAGE_SIZE else " hidden"
    page += f"""<body>
<div class="wrap">
{masthead(site, "", latest['_date'] if latest else None)}
<div class="tools" data-page="{PAGE_SIZE}">
  <div class="row">
    <div class="search" role="search">
      <label for="q">검색</label>
      <input id="q" type="search" placeholder="인물 이름·키워드" autocomplete="off" enterkeyhint="search">
    </div>
    <label class="sel"><span class="sr-only">연·월 아카이브</span><select id="ym">{''.join(opts)}</select></label>
    <label class="sel"><span class="sr-only">정렬</span><select id="sort"><option value="new">최신순</option><option value="old">오래된순</option></select></label>
  </div>
  <div class="row cats" role="group" aria-label="카테고리">{''.join(chips)}<span class="count" id="count" aria-live="polite">{len(items)}명</span></div>
</div>
<p class="empty" id="empty">조건에 맞는 인물이 없습니다.</p>
<ul class="grid" id="grid">
{chr(10).join(cards)}
</ul>
<noscript><style>.grid .card[hidden]{{display:flex !important}}.tools{{display:none}}</style></noscript>
<div class="more-wrap"><button class="btn more" type="button" id="more"{more_hidden}>더보기</button></div>
{footer(site)}
</div>
{script("")}
</body>
</html>
"""
    return page


def article_images(site, it):
    """Keep the infographic in the article and add the approved landscape preview first."""
    paths = [it["image"]]
    if it.get("_discover_size"):
        paths.insert(0, it["discover_image"])
    return [f"{site['site_url']}/{path}" for path in paths]


def build_person(site, items, idx):
    it = items[idx]
    rel = DETAIL_REL
    url = abs_url(site, it)
    title = share_title(site, it)
    desc = " ".join(it["descriptions"])
    images = article_images(site, it)
    preview_abs = images[0]
    preview_size = it.get("_discover_size", it["_size"])
    alt = f"숫자로 보는 {it['name']} 인포그래픽"
    w, h = it["_size"]
    ld = {
        "@context": "https://schema.org", "@type": "Article",
        "headline": title, "description": desc, "image": images,
        "mainEntityOfPage": {"@type": "WebPage", "@id": url},
        "datePublished": it["date"], "url": url, "inLanguage": "ko",
        "about": {"@type": "Person", "name": it["name"]},
        "articleSection": it["category"], "keywords": it["keywords"],
        "author": {"@type": "Organization", "name": site["brand"], "url": site["hub_url"].rstrip("/") + "/author/"},
        "publisher": {"@type": "Organization", "name": site["brand"], "url": site["hub_url"]},
        "isPartOf": {"@type": "CollectionPage", "name": site["title"], "url": site["site_url"] + "/"},
    }
    revised = ""
    if it["modified"]:
        ld["dateModified"] = it["modified"]
        revised = f'<meta property="article:modified_time" content="{it["modified"]}">\n'
    citations = [s["url"] for s in it["sources"] if editorial.web_link(s.get("url"))]
    if citations:
        ld["citation"] = citations
    image_alt = it["discover_review"]["alt"] if it.get("_discover_size") else alt
    ld_text = json.dumps(ld, ensure_ascii=False).replace("<", "\\u003c")
    extra = (revised + f'<meta name="author" content="{esc(site["brand"])}">\n'
             f'<meta property="og:image:alt" content="{esc(image_alt)}">\n'
             f'<meta name="twitter:image:alt" content="{esc(image_alt)}">\n'
             f'<meta property="article:published_time" content="{it["date"]}">\n'
             f'<meta property="article:section" content="{esc(it["category"])}">\n'
             f'<script type="application/ld+json">{ld_text}</script>\n')
    newer = items[idx - 1] if idx > 0 else None
    older = items[idx + 1] if idx + 1 < len(items) else None
    pager = '<nav class="pager" aria-label="다른 인물">'
    if older:
        pager += (f'<a class="prev" href="{rel}{esc(older["_path"])}"><small>← 이전 인물</small>'
                  f'{esc(older["name"])} <em>{esc(older["title"])}</em></a>')
    if newer:
        pager += (f'<a class="next" href="{rel}{esc(newer["_path"])}"><small>다음 인물 →</small>'
                  f'{esc(newer["name"])} <em>{esc(newer["title"])}</em></a>')
    pager += "</nav>"
    credits = f'<p class="source">자료: {esc(it["source"])}</p>'
    if it["photo_source"]:
        credits += f'<p class="source">사진: {esc(it["photo_source"])}</p>'
    for ln in it.get("links") or []:
        credits += f'<p class="source">관련: <a href="{esc(ln["url"])}">{esc(ln["name"])}</a></p>'
    img = f"{rel}{esc(it['image'])}"
    page = head(site, title=title, desc=desc, url=url, image=preview_abs, img_size=preview_size,
                rel=rel, article=True, extra=extra)
    page += f"""<body>
<div class="wrap">
{masthead(site, rel, None, tag="p")}
<nav class="crumbs"><a href="{rel}">← 전체 목록</a></nav>
<article class="article">
  <button class="shot" type="button" data-zoom="{img}" data-alt="{esc(alt)}" data-save="{esc(download_name(it))}" aria-label="{esc(it['name'])} 인포그래픽 크게 보기">
    <img src="{img}" alt="{esc(alt)}" width="{w}" height="{h}" decoding="async">
  </button>
  <div class="text">
    <div class="meta"><time datetime="{it['date']}">{fmt_date(it['_date'])}</time><span class="cat">{esc(it['category'])}</span></div>
    <h1><span class="sr-only">숫자로 보는 </span>{esc(it['name'])}</h1>
    <p class="sub">{esc(it['title'])}</p>
    <p class="desc">{descs(it)}</p>
    {credits}
    {editorial.details(site, it)}
    {share(site, it, save_href=img)}
    {pager}
  </div>
</article>
{footer(site)}
</div>
{script(rel)}
</body>
</html>
"""
    return page


def build_404(site):
    # 어느 깊이에서 열려도 동작하도록 사이트 절대 주소를 쓴다
    base = site["site_url"] + "/"
    return f"""<!doctype html>
<html lang="ko"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>페이지를 찾을 수 없습니다 | {esc(site['title'])}</title><meta name="robots" content="noindex">
<link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Noto+Sans+KR:wght@400;500;700;800;900&display=swap">
<link rel="stylesheet" href="{base}assets/style.css"></head>
<body><div class="wrap">
<header class="masthead"><a class="logo" href="{esc(site['hub_url'])}"><span class="l1">data</span><span class="l2">brew</span></a>
<p class="title"><a href="{base}">{esc(site['title'])}</a></p>
<p class="tagline">{esc(site['subtitle'])}</p></header>
<p class="empty on">찾는 페이지가 없습니다. <a href="{base}">전체 목록 보기</a></p>
</div></body></html>
"""


def build_sitemap(site, items):
    latest = max((it["date"] for it in items), default=None)
    lastmod = f"<lastmod>{latest}</lastmod>" if latest else ""
    rows = [f"  <url><loc>{esc(site['site_url'])}/</loc>{lastmod}</url>"]
    for it in items:
        images = "".join(f"<image:image><image:loc>{esc(url)}</image:loc></image:image>"
                         for url in article_images(site, it))
        rows.append(f"  <url><loc>{esc(abs_url(site, it))}</loc>"
                    f"<lastmod>{it['modified'] or it['date']}</lastmod>{images}</url>")
    return ('<?xml version="1.0" encoding="UTF-8"?>\n'
            '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9" '
            'xmlns:image="http://www.google.com/schemas/sitemap-image/1.1">\n'
            + "\n".join(rows) + "\n</urlset>\n")


def build_rss(site, items):
    from email.utils import format_datetime
    def pub(it):
        return format_datetime(dt.datetime.combine(it["_date"], dt.time(6, 0), tzinfo=dt.timezone(dt.timedelta(hours=9))))
    rows = []
    for it in items[:50]:
        img = f"{site['site_url']}/{it['image']}"
        body = "".join(f"<p>{esc(x)}</p>" for x in it["descriptions"])
        rows.append(f"""  <item>
    <title>{esc(share_title(site, it))}</title>
    <link>{esc(abs_url(site, it))}</link>
    <guid isPermaLink="true">{esc(abs_url(site, it))}</guid>
    <pubDate>{pub(it)}</pubDate>
    <category>{esc(it['category'])}</category>
    <description>{esc(f'<p><img src="{img}" alt="{it["name"]}" width="1080" height="1080"></p>' + body)}</description>
    <enclosure url="{esc(img)}" type="image/png" length="{(ROOT / it['image']).stat().st_size}"/>
  </item>""")
    last = pub(items[0]) if items else ""
    return f"""<?xml version="1.0" encoding="UTF-8"?>
<rss version="2.0" xmlns:atom="http://www.w3.org/2005/Atom">
<channel>
  <title>{esc(site['title'])} | {esc(site['brand'])}</title>
  <link>{esc(site['site_url'])}/</link>
  <description>{esc(site['subtitle'])}</description>
  <language>ko</language>
  <lastBuildDate>{last}</lastBuildDate>
  <atom:link href="{esc(site['site_url'])}/feed.xml" rel="self" type="application/rss+xml"/>
{chr(10).join(rows)}
</channel>
</rss>
"""


def build_api(site, items):
    """databrew 메인 페이지 연동용: 최신순, 절대 주소."""
    return json.dumps({
        "title": site["title"], "subtitle": site["subtitle"], "url": site["site_url"] + "/",
        "updated": items[0]["date"] if items else None,
        # 허브는 items[0] 을 쓴다(최신 날짜의 대표 인물). featured 는 같은 값을 이름으로 가리킨다
        "featured": items[0]["slug"] if items else None,
        "items": [{
            "slug": i["slug"], "name": i["name"], "date": i["date"], "title": i["title"],
            "category": i["category"], "descriptions": i["descriptions"], "keywords": i["keywords"],
            "featured": i["featured"],
            "source": i["source"], "photo_source": i["photo_source"],
            "modified_at": i["modified"],
            "discover_image": f"{site['site_url']}/{i['discover_image']}" if i.get("_discover_size") else None,
            "url": abs_url(site, i), "image": f"{site['site_url']}/{i['image']}",
        } for i in items],
    }, ensure_ascii=False, indent=2)


# ---------------------------------------------------------------- 실행 ----
def main():
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    site, items = load()
    if "--check" in sys.argv:
        print(f"OK: {len(items)}건")
        return
    OUT = Path(sys.argv[sys.argv.index("--out") + 1]).resolve() if "--out" in sys.argv else ROOT / "_site"
    if OUT.exists():
        shutil.rmtree(OUT)
    OUT.mkdir()
    shutil.copytree(ROOT / "assets", OUT / "assets")
    shutil.copytree(ROOT / "images", OUT / "images")  # 원본 그대로 복사(변환 없음)
    for it in items:  # 미리보기: images/ 밖(초안 폴더)의 그림도 같은 상대 경로로
        dest = OUT / it["image"]
        if not dest.exists():
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(ROOT / it["image"], dest)
    w = lambda rel, text: ((OUT / rel).parent.mkdir(parents=True, exist_ok=True), (OUT / rel).write_text(text, encoding="utf-8"))
    w("index.html", build_index(site, items))
    for i, it in enumerate(items):
        w(f"{it['_path']}index.html", build_person(site, items, i))
    w("404.html", build_404(site))
    w("sitemap.xml", build_sitemap(site, items))
    w("robots.txt", f"User-agent: *\nAllow: /\n\nSitemap: {site['site_url']}/sitemap.xml\n")
    w("api/people.json", build_api(site, items))
    w("feed.xml", build_rss(site, items))
    w(".nojekyll", "")
    if site.get("cname"):
        w("CNAME", site["cname"].strip() + "\n")
    if "--content" not in sys.argv:
        from scripts.check_articles import verify_output
        verify_output(site, items, OUT)
    print(f"_site/ 생성: 인물 {len(items)}건, 최신 {items[0]['date'] if items else '-'}")


if __name__ == "__main__":
    main()
