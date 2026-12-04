#!/usr/bin/env python3
"""ChatGPT 에서 받은 확정 JSON(과 사진)으로 초안 폴더를 만든다. 내용은 고치지 않고 그대로 옮긴다.

    python scripts/new_draft.py 입력.json [--photo 사진.jpg] [--credit "사진: OOO"] [--rights "이용 조건"]

결과: content/drafts/<YYYY-MM-DD>-<slug>/draft.json, 사진 원본은 portraits/originals/ 에 복사.
"""
from __future__ import annotations

import argparse
import shutil
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from peoplelib import DRAFTS, ORIGINALS, ROOT, key_of, read_json, write_json  # noqa: E402

PHOTO_EXT = {".jpg", ".jpeg", ".png", ".webp"}


def create(src_json: Path, photo: Path | None = None, credit: str | None = None,
           rights: str | None = None, source_url: str | None = None, force: bool = False) -> Path:
    data = read_json(src_json)
    for k in ("slug", "published_at"):
        if not data.get(k):
            raise SystemExit(f"입력 JSON 에 {k} 가 없습니다")
    folder = DRAFTS / key_of(data)
    target = folder / "draft.json"
    if target.exists() and not force:
        raise SystemExit(f"이미 초안이 있습니다: {target} (덮어쓰려면 --force)")
    data.setdefault("portrait", {"original": "", "cutout": "", "credit": "", "source_url": "", "usage_rights": ""})
    if photo:
        photo = Path(photo)
        if photo.suffix.lower() not in PHOTO_EXT:
            raise SystemExit(f"지원하지 않는 사진 형식: {photo.suffix} (JPG·PNG·WebP)")
        dest = ORIGINALS / f"{data['slug']}-{data['published_at'].replace('-', '')}{photo.suffix.lower()}"
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(photo, dest)
        data["portrait"]["original"] = dest.relative_to(ROOT).as_posix()
        data["portrait"]["cutout"] = ""
    if credit is not None:
        data["portrait"]["credit"] = credit
    if rights is not None:
        data["portrait"]["usage_rights"] = rights
    if source_url is not None:
        data["portrait"]["source_url"] = source_url
    data["status"] = "draft"   # 승인은 발행 명령에서만
    write_json(target, data)
    return target


def main(argv=None):
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser()
    ap.add_argument("input")
    ap.add_argument("--photo")
    ap.add_argument("--credit")
    ap.add_argument("--rights")
    ap.add_argument("--source-url")
    ap.add_argument("--force", action="store_true")
    a = ap.parse_args(argv)
    t = create(Path(a.input), Path(a.photo) if a.photo else None, a.credit, a.rights, a.source_url, a.force)
    print(f"초안: {t}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
