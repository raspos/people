"""숫자로 보는 인물의 공개 메타데이터와 가로 이미지 승인 기록."""
from __future__ import annotations

import datetime as dt
import hashlib
import html
import re
from pathlib import Path
from urllib.parse import urlsplit

POLICIES = {
    "about": "소개", "author": "작성자", "editorial-policy": "편집 원칙",
    "data-methodology": "데이터 방법론", "ai-policy": "AI 활용 원칙",
    "corrections": "정정", "contact": "문의",
}

# Last recorded changes to published JSON, by git commit. A build or deployment
# date is not a content update. New edits should declare modified_at explicitly.
REVISIONS = {
    "2026-12-07-howard-lutnick": ("2026-12-07", "d8e9a8d"),
    "2026-12-08-an-se-young": ("2026-12-08", "d6fe72c"),
    "2026-12-09-kim-do-young": ("2026-12-10", "ef5c582"),
    "2026-12-09-cho-hee-dae": ("2026-12-10", "d76a831"),
    "2026-12-10-bad-bunny": ("2026-12-10", "d76a831"),
    "2026-12-11-dario-amodei": ("2026-12-11", "07fc452"),
}


def modified(rec):
    key = f"{rec.get('published_at')}-{rec.get('slug')}"
    return rec.get("modified_at") or REVISIONS.get(key, (None,))[0]


def web_link(raw):
    if not isinstance(raw, str):
        return False
    try:
        url = urlsplit(raw)
        return url.scheme in ("https", "http") and bool(url.hostname) and not url.username and not url.password
    except ValueError:
        return False


def valid_size(size):
    # Permit only the half-pixel height rounding needed for widths such as 1201.
    return bool(size and size[0] >= 1200 and size[1] > 0 and abs(size[0] * 9 - size[1] * 16) <= 8)



# These two were already public before mandatory review. No retrospective approvals.
PREVIOUSLY_MISSING = {"2026-12-16-chon-kil-nam", "2026-12-16-chung-kyung-sun"}
# editorial-skip: 2026-12-18 사용자 결정으로 가로 썸네일을 만들지 않는 기본 발행
MISSING_REASONS = ("rights-unconfirmed", "no-suitable-image", "editorial-skip")


def approval_digest(rec: dict, square: bytes) -> str:
    """One review covers the exact article, infographic, landscape hash, alt text and rights."""
    import json
    payload = {k: v for k, v in rec.items() if not k.startswith("_") and k not in
               {"status", "seq", "image", "discover_approval"}}
    if isinstance(payload.get("discover_review"), dict):
        payload["discover_review"] = {k: v for k, v in payload["discover_review"].items()
                                      if k not in {"approved", "relevant", "minimal_text"}}
    payload["_square_sha256"] = hashlib.sha256(square).hexdigest()
    return hashlib.sha256(json.dumps(payload, sort_keys=True, ensure_ascii=False).encode()).hexdigest()


def publication_errors(rec: dict, root: Path) -> list[str]:
    """New public files must retain either the reviewed image or an explicit exception."""
    key = f"{rec.get('published_at')}-{rec.get('slug')}"
    if key in PREVIOUSLY_MISSING and not any(k.startswith("discover_") for k in rec):
        return []
    exception = rec.get("discover_missing")
    if (exception is not None and (exception not in MISSING_REASONS or
                                  "discover_image" in rec or "discover_review" in rec)):
        return ["가로 이미지 미확보 예외 사유와 승인 대상을 확인하세요"]
    if exception is None and not (rec.get("discover_image") and rec.get("discover_review")):
        return ["가로 이미지 검수 및 승인 또는 명시적인 미확보 예외 승인이 필요합니다"]
    square = root / str(rec.get("image", ""))
    if (not square.is_file() or square.resolve().parent != (root / "images").resolve() or
            rec.get("discover_approval") != approval_digest(rec, square.read_bytes())):
        return ["승인한 초안·인포그래픽·가로 이미지·권리 기록과 다릅니다"]
    return []


def credit_errors(review):
    errors = []
    if not web_link(review.get("source_url")) or not all(
            isinstance(review.get(k), str) and review[k].strip() for k in ("credit", "rights_evidence", "alt")):
        errors.append("가로 사진 출처, 표기, 권리 근거 및 대체 텍스트가 필요합니다")
    if review.get("rights") not in ("owned", "licensed", "permission", "public-domain"):
        errors.append("가로 사진 이용 권한 미확인")
    if review.get("license_url") and not re.fullmatch(
            r"https://creativecommons\.org/licenses/by(?:-sa)?/[234]\.0/", str(review["license_url"])):
        errors.append("가로 이미지 라이선스 URL을 확인하세요")
    return errors


def review_errors(rec: dict, root: Path) -> list[str]:
    errors = []
    changed = modified(rec)
    if changed:
        try:
            day = dt.date.fromisoformat(changed)
            if changed != day.isoformat() or changed < rec["published_at"] or day > dt.datetime.now(dt.timezone(dt.timedelta(hours=9))).date():
                errors.append("수정일은 실제 발행일부터 오늘 사이의 날짜여야 합니다")
        except (ValueError, TypeError):
            errors.append("modified_at 날짜 형식 오류")
    image, review = rec.get("discover_image"), rec.get("discover_review")
    if not image and not review:
        return errors
    if not isinstance(image, str) or not re.fullmatch(r"images/[a-z0-9][a-z0-9_-]*\.(?:png|jpe?g)", image):
        return errors + ["가로 이미지는 images/ 안의 별도 PNG 또는 JPEG여야 합니다"]
    path = root / image
    if image == rec.get("image") or path.is_symlink() or not path.is_file() or path.resolve().parent != (root / "images").resolve():
        return errors + ["가로 이미지 파일 또는 경로를 확인하세요"]
    if not isinstance(review, dict):
        return errors + ["discover_review 누락"]
    errors.extend(credit_errors(review))
    if not all(review.get(k) is True for k in ("approved", "relevant", "minimal_text")):
        errors.append("기사 관련성과 과도한 글자·로고 여부를 확인하고 승인하세요")
    if hashlib.sha256(path.read_bytes()).hexdigest() != review.get("sha256"):
        errors.append("승인된 가로 사진과 파일이 일치하지 않습니다")
    return errors


def details(site, it):
    esc = html.escape
    records = it["sources"]
    lines = []
    for source in records:
        title = esc(source.get("name") or "자료")
        url = source.get("url")
        if web_link(url):
            title = f'<a href="{esc(url)}" rel="noreferrer">{title}</a>'
        lines.append(f'<li>{title} · 기준일 {esc(source.get("as_of") or "미기록")}</li>')
    if not records:
        lines.append("<li>초기 발행본으로 개별 원문 링크와 기준일 기록이 없습니다.</li>")
    if it.get("_discover_size"):
        review = it["discover_review"]
        terms = ""
        if review.get("license_url"):
            terms = f' · <a href="{esc(review["license_url"])}" rel="license noreferrer">라이선스</a>'
        credit = esc(review["credit"])
        if review["source_url"] != site["site_url"] + "/" + it["_path"]:
            credit = f'<a href="{esc(review["source_url"])}" rel="noreferrer">{credit}</a>'
        lines.append(f'<li>가로 이미지 · {credit}{terms} · {esc(review.get("rights_evidence", ""))}</li>')
    else:
        lines.append("<li>Discover·SNS 가로 이미지 미확보</li>")
    verification = it.get("verification") or "별도 검증 기록 없음"
    usage = it.get("ai_usage") or "사용 내역 미기록"
    lines.append(f'<li>검증 · {esc(verification)}</li><li>AI · {esc(usage)}</li>')
    hub = esc(site["hub_url"].rstrip("/"))
    change = f' · 수정 <time datetime="{it["modified"]}">{it["modified"]}</time>' if it["modified"] else ""
    return (f'<p class="source">작성·발행 <a href="{hub}/author/">databrew</a>{change}</p>'
            '<details class="source"><summary>출처·기준일 및 제작 정보</summary><ul>'
            + "".join(lines) + "</ul></details>")


def policies(site):
    hub = html.escape(site["hub_url"].rstrip("/"))
    links = "".join(f'<a href="{hub}/{path}/">{title}</a>' for path, title in POLICIES.items())
    return f'<nav class="policy-links" aria-label="databrew 안내">{links}</nav>'
