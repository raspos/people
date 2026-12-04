#!/usr/bin/env python3
"""고정 템플릿으로 인포그래픽 PNG(1080×1080)를 만든다.

    python scripts/render.py content/drafts/2026-12-05-hong-gildong/draft.json
    python scripts/render.py draft.json --out 다른경로.png

출력 기본값: 초안 폴더의 infographic.png. 이미 발행된 images/ 파일에는 절대 쓰지 않는다.
넘침·글자 축소 보고를 함께 출력하고, 넘침이 있으면 종료 코드 2.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from peoplelib import IMAGES, ROOT, TEMPLATES, browser_page, read_json  # noqa: E402

SIZE = 1080


def render(data: dict, out: Path) -> dict:
    out = Path(out).resolve()
    if out.parent == IMAGES.resolve():
        raise SystemExit(f"발행 이미지 폴더(images/)에는 render 로 쓰지 않습니다: {out}")
    with browser_page(SIZE, SIZE) as page:
        page.goto((TEMPLATES / "infographic.html").resolve().as_uri())
        base = ROOT.resolve().as_uri() + "/"
        report = page.evaluate("([d, b]) => renderInfographic(d, {base: b})", [data, base])
        page.evaluate("infographicReady()")
        report["portrait_loaded"] = page.evaluate(
            "(() => { const i = document.querySelector('.portrait img'); return i ? i.naturalWidth > 0 : null })()")
        out.parent.mkdir(parents=True, exist_ok=True)
        page.locator("#canvas").screenshot(path=str(out))
    from PIL import Image
    with Image.open(out) as im:
        report["size"] = list(im.size)
    report["out"] = str(out)
    return report


def describe(report: dict) -> str:
    rows = [f"PNG: {report['out']} {report['size'][0]}×{report['size'][1]}"]
    for s in report.get("shrunk", []):
        rows.append(f"  글자 축소: {s['key']} {s['from']}→{s['to']}px")
    for o in report.get("overflow", []):
        rows.append(f"  넘침: {o}")
    for w in report.get("warnings", []):
        rows.append(f"  주의: {w}")
    if report.get("portrait") and not report.get("portrait_loaded"):
        rows.append("  주의: 인물 사진 파일을 불러오지 못함")
    return "\n".join(rows)


def main(argv=None):
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser()
    ap.add_argument("draft")
    ap.add_argument("--out")
    ap.add_argument("--json", action="store_true", help="보고를 JSON 으로")
    a = ap.parse_args(argv)
    draft = Path(a.draft)
    out = Path(a.out) if a.out else draft.parent / "infographic.png"
    report = render(read_json(draft), out)
    print(json.dumps(report, ensure_ascii=False, indent=2) if a.json else describe(report))
    return 2 if report.get("overflow") else 0


if __name__ == "__main__":
    sys.exit(main())
