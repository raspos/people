#!/usr/bin/env python3
"""실제 인물 사진의 배경을 지워 투명 PNG(인물만, 여백 제거)를 만든다. 사진을 새로 그리지 않는다.

    python scripts/remove_background.py 원본.jpg --out portraits/cutouts/hong-gildong-20261205.png
    python scripts/remove_background.py content/drafts/<key>/draft.json   # portrait.original → portrait.cutout

- JPG·PNG·WebP. 로컬 rembg(u2net 계열 모델, 무료) 사용. 처음 한 번 모델을 내려받는다.
- 원본은 그대로 두고 결과만 따로 저장한다(원본/배경 제거본 분리 보관).
- 전신이 아니어도 된다(허리·허벅지 위 사진 허용, 2026-12-06). 잘린 몸을 만들어 붙이지 않는다.
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from peoplelib import CUTOUTS, ROOT, read_json, write_json  # noqa: E402

MODEL = "isnet-general-use"   # 사람 윤곽이 깔끔한 편. 안 되면 u2net_human_seg
PAD = 4


def clean_floor(img, band=0.06) -> int:
    """발 아래에 함께 잘려 나온 무대·바닥 조각을 지운다(사진을 새로 그리지 않음).
    아래쪽 band 비율 안을 위에서부터 훑어, 불투명 픽셀 평균색이 밝고 푸른 줄이 처음 나오면
    그 줄부터 아래를 모두 투명하게 한다. 신발·바지는 어두워서 걸리지 않는다. 지운 픽셀 수를 돌려준다."""
    import numpy as np
    from PIL import Image
    a = np.array(img)
    h = a.shape[0]
    y0 = int(h * (1 - band))
    cut_at = None
    for y in range(y0, h):
        row = a[y].astype(int)
        m = row[:, 3] > 0
        if m.sum() < 8:
            continue
        r, g, b = row[m][:, :3].mean(axis=0)
        luma = 0.299 * r + 0.587 * g + 0.114 * b
        if luma > 90 and b - r > 55:   # 밝고 푸른 무대 바닥(회색 광택은 신발일 수 있어 제외)
            cut_at = y
            break
    if cut_at is None:
        return 0
    n = int((a[cut_at:, :, 3] > 0).sum())
    a[cut_at:, :, 3] = 0
    img.paste(Image.fromarray(a))
    return n


def cut(src: Path, out: Path, model: str = MODEL) -> dict:
    from PIL import Image, ImageOps
    from rembg import new_session, remove

    src, out = Path(src), Path(out)
    if src.resolve() == out.resolve():
        raise SystemExit("원본을 덮어쓰지 않습니다. --out 을 다른 경로로 주세요.")
    with Image.open(src) as im:
        im = ImageOps.exif_transpose(im).convert("RGB")
        w0, h0 = im.size
        res = remove(im, session=new_session(model), post_process_mask=True)
    floor_px = clean_floor(res)
    alpha = res.getchannel("A")
    # 반투명 잡티를 걷어 내고 인물 영역만 남긴다
    mask = alpha.point(lambda v: 255 if v > 24 else 0)
    bbox = mask.getbbox()
    if not bbox:
        raise SystemExit("인물을 찾지 못했습니다. 다른 사진이 필요합니다.")
    x0, y0, x1, y1 = bbox
    x0, y0 = max(0, x0 - PAD), max(0, y0 - PAD)
    x1, y1 = min(w0, x1 + PAD), min(h0, y1 + PAD)
    res = res.crop((x0, y0, x1, y1))
    out.parent.mkdir(parents=True, exist_ok=True)
    res.save(out)
    w, h = res.size
    info = {"out": str(out), "size": [w, h], "source_size": [w0, h0], "bbox": [x0, y0, x1, y1],
            "aspect": round(w / h, 3), "floor_removed_px": floor_px, "warnings": []}
    # 반신 사진은 허용. 너무 넓으면 숫자·설명을 가리기 쉬우니 렌더 결과를 보고 scale 을 줄인다
    if h < w * 1.2:
        info["warnings"].append("인물 영역이 가로로 넓습니다 — 숫자·설명을 가리지 않는지 렌더에서 확인하고 필요하면 portrait.layout.scale 을 줄이세요.")
    if h < 800:
        info["warnings"].append(f"인물 높이 {h}px — 1080 인포그래픽에서 828px 로 키우면 흐려질 수 있습니다.")
    if y1 >= h0 - 2:
        info["warnings"].append("인물 영역이 사진 아래 끝까지 닿습니다 — 발이 잘렸거나 바닥이 함께 남았는지 확인하세요.")
    if floor_px:
        info["warnings"].append(f"발 아래 바닥 조각 {floor_px}px 를 지웠습니다 — 미리보기로 발 모양을 확인하세요.")
    return info


def main(argv=None):
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser()
    ap.add_argument("input", help="원본 사진 또는 draft.json")
    ap.add_argument("--out")
    ap.add_argument("--model", default=MODEL)
    a = ap.parse_args(argv)
    inp = Path(a.input)
    draft = None
    if inp.suffix.lower() == ".json":
        draft = read_json(inp)
        p = draft.get("portrait") or {}
        if not p.get("original"):
            raise SystemExit("draft.json 의 portrait.original 이 비어 있습니다. 사진을 먼저 넣어 주세요.")
        src = ROOT / p["original"]
        out = Path(a.out) if a.out else CUTOUTS / f"{draft['slug']}-{draft['published_at'].replace('-', '')}.png"
    else:
        src = inp
        out = Path(a.out) if a.out else CUTOUTS / (inp.stem + ".png")
    if not src.is_file():
        raise SystemExit(f"사진 파일이 없습니다: {src}")
    info = cut(src, out, a.model)
    if draft is not None:
        draft["portrait"]["cutout"] = Path(out).resolve().relative_to(ROOT).as_posix()
        write_json(inp, draft)
    print(f"배경 제거: {info['out']} {info['size'][0]}×{info['size'][1]} (원본 {info['source_size'][0]}×{info['source_size'][1]})")
    for w in info["warnings"]:
        print("  주의:", w)
    return 0


if __name__ == "__main__":
    sys.exit(main())
