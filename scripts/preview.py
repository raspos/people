#!/usr/bin/env python3
"""초안 미리보기: 검사 → (필요하면) 배경 제거 → 인포그래픽 렌더 → 사이트 미리보기.

    python scripts/preview.py content/drafts/<key>          # 폴더나 draft.json
    python scripts/preview.py <key> --no-cutout              # 배경 제거 건너뜀

결과
- content/drafts/<key>/infographic.png   (1080×1080)
- _preview/                               (발행본 + 이 초안을 넣은 사이트. 공개 저장소와 무관)
  python -m http.server 8791 -d _preview  → http://localhost:8791/
발행은 하지 않는다.
"""
from __future__ import annotations

import argparse
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from peoplelib import DRAFTS, PUBLISHED, ROOT, read_json, write_json, write_stamp  # noqa: E402
import render as render_mod  # noqa: E402
import validate as validate_mod  # noqa: E402

PREVIEW = ROOT / "_preview"


def resolve_draft(arg: str) -> Path:
    p = Path(arg)
    if p.is_dir():
        p = p / "draft.json"
    elif not p.exists() and (DRAFTS / arg / "draft.json").exists():
        p = DRAFTS / arg / "draft.json"
    if not p.is_file():
        raise SystemExit(f"초안을 찾지 못했습니다: {arg}")
    return p


def build_preview_site(draft_path: Path, data: dict, png: Path) -> Path:
    """발행 폴더 + 이 초안(가발행)으로 _preview/ 를 만든다. 원래 _site/ 는 건드리지 않는다."""
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        for f in PUBLISHED.glob("*.json"):
            shutil.copy2(f, tmp / f.name)
        rec = dict(data)
        rec["image"] = png.resolve().relative_to(ROOT).as_posix()
        rec["status"] = "published"
        rec["seq"] = 10 ** 9
        write_json(tmp / f"{data['published_at']}-{data['slug']}.json", rec)
        r = subprocess.run([sys.executable, str(ROOT / "build.py"), "--content", str(tmp), "--out", str(PREVIEW)],
                           capture_output=True, text=True, encoding="utf-8")
        if r.returncode:
            raise SystemExit("미리보기 사이트 생성 실패\n" + r.stdout + r.stderr)
    return PREVIEW


def main(argv=None):
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser()
    ap.add_argument("draft")
    ap.add_argument("--no-cutout", action="store_true")
    ap.add_argument("--no-site", action="store_true")
    a = ap.parse_args(argv)
    path = resolve_draft(a.draft)
    data = read_json(path)

    print("1) 검사")
    errors, warns = validate_mod.check(data)
    for e in errors:
        print("  오류:", e)
    for w in warns:
        print("  주의:", w)
    if errors:
        print("오류를 고친 뒤 다시 실행하세요.")
        return 1

    p = data["portrait"]
    if p.get("original") and not p.get("cutout") and not a.no_cutout:
        print("2) 배경 제거")
        import remove_background as rb
        out = ROOT / "portraits" / "cutouts" / f"{data['slug']}-{data['published_at'].replace('-', '')}.png"
        info = rb.cut(ROOT / p["original"], out)
        p["cutout"] = out.relative_to(ROOT).as_posix()
        write_json(path, data)
        print(f"  {p['cutout']} {info['size'][0]}×{info['size'][1]}")
        for w in info["warnings"]:
            print("  주의:", w)
    else:
        print("2) 배경 제거 — 건너뜀" + ("(이미 있음)" if p.get("cutout") else "(사진 없음)"))

    print("3) 인포그래픽 렌더")
    png = path.parent / "infographic.png"
    report = render_mod.render(data, png)
    write_stamp(png, data, report)   # 발행은 이 PNG 를 그대로 쓴다(이후 초안이 바뀌면 발행 거부)
    print("  " + render_mod.describe(report).replace("\n", "\n  "))

    if not a.no_site:
        print("4) 사이트 미리보기")
        site = build_preview_site(path, data, png)
        print(f"  {site}  (python -m http.server 8791 -d _preview)")
        print(f"  상세: http://localhost:8791/{data['published_at'].replace('-', '/')}/{data['slug']}/")
    print("\n제목:", data["article_title"])
    for s in data["description"]:
        print("  ", s)
    print("\n비공개 초안입니다. scripts/discover.py로 가로 이미지와 공개 출처를 준비한 뒤 함께 검토하세요.")
    return 2 if report.get("overflow") else 0


if __name__ == "__main__":
    sys.exit(main())
