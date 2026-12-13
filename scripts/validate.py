#!/usr/bin/env python3
"""입력 JSON 검사 — 스키마 + 위치·출처·발행 중복·편집 원칙.

    python scripts/validate.py content/drafts/<key>/draft.json
    python scripts/validate.py draft.json --publish      # 발행 직전 기준(사진 출처·이용 조건 필수)

오류가 있으면 종료 코드 1. 주의는 막지 않는다.
"""
from __future__ import annotations

import argparse
import datetime as dt
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import editorial
from peoplelib import IMAGES, POSITIONS, PUBLISHED, ROOT, SCHEMA, image_name, key_of, read_json  # noqa: E402

POLITE_RE = re.compile(r"(니다|세요|까요|어요|아요|이에요|예요|요)[.?!…]*[\"'’”)]*$")
CLICHE_RE = re.compile(r"여섯\s*개의\s*숫자로\s*(살펴|돌아|정리)")


def check(data: dict, *, for_publish: bool = False, allow_existing: bool = False) -> tuple[list[str], list[str]]:
    errors: list[str] = []
    warns: list[str] = []

    # 1) 스키마
    try:
        import jsonschema
        v = jsonschema.Draft202012Validator(read_json(SCHEMA))
        for e in sorted(v.iter_errors(data), key=lambda e: list(e.path)):
            where = "/".join(str(p) for p in e.path) or "(최상위)"
            errors.append(f"스키마 {where}: {e.message}")
    except ImportError:
        warns.append("jsonschema 패키지가 없어 스키마 검사를 건너뜀 (pip install jsonschema)")
    if errors:
        return errors, warns

    # 2) 날짜
    try:
        dt.date.fromisoformat(data["published_at"])
    except ValueError:
        errors.append(f"published_at 이 실제 날짜가 아님: {data['published_at']}")

    errors.extend(editorial.review_errors(data, ROOT))

    # 3) 숫자 위치: 여섯 자리 모두 한 번씩, TMI 는 오른쪽 위 하나뿐
    pos = [m["position"] for m in data["metrics"]]
    dup = sorted({p for p in pos if pos.count(p) > 1})
    if dup:
        errors.append(f"숫자 위치 중복: {', '.join(dup)}")
    missing = [p for p in POSITIONS if p not in pos]
    if missing:
        errors.append(f"숫자 위치 빠짐: {', '.join(missing)}")
    for m in data["metrics"]:
        is_tmi = m.get("type") == "tmi"
        if m["position"] == "right-top" and not is_tmi:
            errors.append("오른쪽 위(right-top)는 TMI 여야 합니다: \"type\": \"tmi\"")
        if m["position"] != "right-top" and is_tmi:
            errors.append(f"TMI 는 오른쪽 위에만 둘 수 있습니다: {m['position']}")
        if m["label"].startswith("TMI"):
            warns.append(f"{m['position']}: label 에 'TMI' 를 넣지 마세요. 템플릿이 'TMI : ' 를 붙입니다")
        if len(m["lines"]) != 2:
            warns.append(f"{m['position']}: 설명이 {len(m['lines'])}줄 (기존 디자인은 2줄)")

    # 4) 출처 연결
    ids = [s["id"] for s in data["sources"]]
    dup_ids = sorted({i for i in ids if ids.count(i) > 1})
    if dup_ids:
        errors.append(f"출처 id 중복: {', '.join(dup_ids)}")
    used = set()
    for m in data["metrics"]:
        for sid in m["source_ids"]:
            used.add(sid)
            if sid not in ids:
                errors.append(f"{m['position']}: 없는 출처 id '{sid}'")
    for sid in ids:
        if sid not in used:
            warns.append(f"어느 숫자에도 연결되지 않은 출처: {sid}")

    # 5) 발행 중복 (같은 날짜+slug, 같은 이미지 파일)
    if not allow_existing:
        if (PUBLISHED / f"{key_of(data)}.json").exists():
            errors.append(f"이미 발행된 콘텐츠와 같은 날짜·slug: {key_of(data)}")
        if (IMAGES / image_name(data)).exists():
            errors.append(f"이미 있는 발행 이미지와 파일 이름이 같음: images/{image_name(data)}")

    # 6) 사진
    p = data["portrait"]
    if p.get("original") and not (ROOT / p["original"]).is_file():
        errors.append(f"원본 사진 파일 없음: {p['original']}")
    if p.get("cutout") and not (ROOT / p["cutout"]).is_file():
        errors.append(f"배경 제거 사진 파일 없음: {p['cutout']}")
    need = errors if for_publish else warns
    if not p.get("cutout"):
        need.append("인물 사진(배경 제거본)이 없습니다")
    if not p.get("credit"):
        need.append("사진 출처(portrait.credit)가 비어 있습니다")
    if not p.get("usage_rights"):
        need.append("사진 이용 조건(portrait.usage_rights)이 비어 있습니다")

    # 7) 편집 원칙 (docs/editorial.md) — 알려만 준다
    desc = data["description"]
    n = len(" ".join(desc))
    if not 90 <= n <= 170:
        warns.append(f"설명 {n}자 (원칙 100~150자 안팎)")
    for s in desc:
        if not POLITE_RE.search(s):
            warns.append(f"존댓말로 끝나지 않는 문장: …{s[-15:]}")
    if CLICHE_RE.search(desc[-1]):
        warns.append("마지막 문장이 '여섯 개의 숫자로 살펴봤습니다' 류 — 반복되지 않는지 확인")
    joined = " ".join(desc)
    repeated = [m["value"] + m["unit"] for m in data["metrics"] if (m["value"] + m["unit"]) in joined]
    if len(repeated) >= 4:
        warns.append(f"설명이 인포그래픽 숫자를 많이 되풀이함: {', '.join(repeated)} (인포그래픽은 팩트, 설명은 스토리)")

    if for_publish and data.get("status") != "approved":
        errors.append(f"status 가 'approved' 가 아닙니다(현재 '{data.get('status')}'). 사용자 승인 후에만 발행합니다")
    return errors, warns


def main(argv=None):
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser()
    ap.add_argument("files", nargs="+")
    ap.add_argument("--publish", action="store_true")
    ap.add_argument("--allow-existing", action="store_true", help="시험용: 발행 중복 검사 생략")
    a = ap.parse_args(argv)
    bad = 0
    for f in a.files:
        data = read_json(Path(f))
        errors, warns = check(data, for_publish=a.publish, allow_existing=a.allow_existing)
        print(f"[{'오류' if errors else 'OK'}] {f}")
        for e in errors:
            print("  오류:", e)
        for w in warns:
            print("  주의:", w)
        bad += bool(errors)
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
