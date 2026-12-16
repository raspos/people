"""가로 이미지와 공개 출처만 초안 폴더에 모아 승인용 지문을 출력한다. 발행하지 않는다."""
from __future__ import annotations

import argparse
import hashlib
import html
import io
import json
from pathlib import Path
import sys

import editorial
from peoplelib import DRAFTS, POSITIONS, ROOT, browser_page, image_name, key_of, read_json, stamp_problem, write_json


def portrait_preview(data, position):
    """기존 1600×900 인물 시안의 배치. 승인 전 로컬 전용, 원본에 없는 숫자나 사진을 넣지 않는다."""
    photo = (ROOT / data["portrait"]["cutout"]).resolve()
    if not photo.is_relative_to((ROOT / "portraits/cutouts").resolve()) or photo.suffix.lower() != ".png":
        raise ValueError("기존 배경 제거 PNG가 필요합니다")
    metric = next(m for m in data["metrics"] if m["position"] == position)
    if not metric.get("source_ids"):
        raise ValueError("선택한 수치에 원문 출처가 없습니다")
    esc = html.escape
    font = (ROOT / "templates/fonts/NotoSansKR-VF.ttf").as_uri()
    # Only local, editor-selected material. Never use object-fit:cover or a central crop.
    doc = f"""<!doctype html><html lang="ko"><meta charset="utf-8">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; img-src file:; font-src file:; style-src 'unsafe-inline'">
<style>@font-face{{font-family:noto;src:url('{font}');font-weight:100 900}}*{{margin:0}}
body{{font-family:noto;color:#062433;background:#f1ebde;overflow:hidden}}
svg{{position:absolute}}img{{position:absolute;left:1164px;bottom:0;transform:translateX(-50%);width:795px;height:866px;object-fit:contain;object-position:center bottom}}
section{{position:absolute;left:102px;top:47.5%;transform:translateY(-50%);width:634px;white-space:nowrap}}
h1{{font-size:88px;font-weight:820;letter-spacing:-.055em}}i{{display:block;width:74px;height:9px;margin:39px 0 35px;background:#80502a}}
p{{font-size:43px;letter-spacing:-.045em;font-weight:620}}b{{display:block;font-weight:810;letter-spacing:-.065em;line-height:1.2;font-size:185px;color:#80502a}}
small{{font-size:.47em;letter-spacing:-.05em;margin-left:12px}}time{{position:absolute;left:102px;bottom:65px;font-size:29px}}</style>
<svg width="1600" height="900"><circle cx="1164" cy="450" r="374" fill="#cba778"/>
<circle cx="1164" cy="450" r="404" stroke="#80502a" stroke-width="2" fill="none"/></svg>
<img alt="" src="{esc(photo.as_uri())}"><section><h1>{esc(data["name"])}</h1><i></i>
<p>{esc(metric["label"])}</p><b>{esc(metric["value"])}<small>{esc(metric["unit"])}</small></b></section>
<time>{esc(data["published_at"].replace("-", "."))}</time></html>"""
    import tempfile
    with tempfile.TemporaryDirectory() as temp, browser_page(1600, 900) as page:
        source = Path(temp) / "preview.html"
        source.write_text(doc, encoding="utf-8")
        page.route("**/*", lambda route: route.continue_() if route.request.url.startswith("file:") else route.abort())
        page.goto(source.as_uri())
        page.evaluate("document.fonts.ready")
        if not page.evaluate("""() => document.images[0].naturalWidth > 0 &&
          document.fonts.check("88px noto") && [...document.querySelectorAll("h1,p,b")].every(e=>e.scrollWidth<=634)
          && document.querySelector("section").getBoundingClientRect().bottom<775"""):
            raise ValueError("가로 이미지의 사진·글꼴이나 글자 넘침을 확인하세요. 별도 이미지를 제공할 수 있습니다")
        return page.screenshot(type="png")


def image_ext(content):
    from PIL import Image
    with Image.open(io.BytesIO(content)) as im:
        if im.format not in ("PNG", "JPEG") or not editorial.valid_size(im.size) or im.n_frames != 1:
            raise ValueError("단일 PNG/JPEG 가로 1200px 이상, 16:9가 필요합니다. 기본 1600×900")
        if im.getexif().get(274, 1) != 1 or im.getexif().get(34853):
            raise ValueError("위치 기록이나 회전 태그가 없는 공개용 파일을 사용하세요")
        ext = "png" if im.format == "PNG" else "jpg"
        im.load()
    return ext


def validate_fields(review):
    required = {"credit", "source_url", "rights", "rights_evidence", "alt"}
    if not isinstance(review, dict) or not required <= review.keys() <= required | {"license_url"}:
        raise ValueError("검수용 공개 항목을 확인하세요. docs/discover.md 참고")
    from urllib.parse import parse_qsl, urlsplit
    sensitive = ("token", "signature", "password", "credential", "auth", "key")
    url = urlsplit(review["source_url"])
    if url.fragment or any(any(s in k.lower() for s in sensitive) for k, _ in parse_qsl(url.query)):
        raise ValueError("원문에 비공개 키나 토큰을 넣지 마세요")
    errors = editorial.credit_errors(review)
    if errors:
        raise ValueError(", ".join(errors))


def context(path, data):
    folder = path.resolve().parent
    if path.name != "draft.json" or folder.parent != DRAFTS.resolve() or folder.name != key_of(data):
        raise ValueError("content/drafts/<key>/draft.json만 지원합니다")
    if any(k.startswith("discover_") for k in data):
        raise ValueError("초안에 승인 필드를 미리 넣지 마세요. 별도 가로 이미지 검수 절차를 사용하세요")
    if any((folder / name).is_symlink() for name in ("discover.jpg", "discover.png", "discover-preview.json")):
        raise ValueError("가로 이미지 또는 승인 기록에 심볼릭 링크를 사용할 수 없습니다")
    square = folder / "infographic.png"
    problem = stamp_problem(square, data)
    if problem:
        raise ValueError(problem)
    return folder, square.read_bytes()


def receipt(data, square, fields):
    return editorial.approval_digest({**data, **fields}, square)


def prepare(path, data, content=None, review=None, missing=None):
    folder, square = context(path, data)
    if missing:
        if missing not in editorial.MISSING_REASONS or content is not None or review is not None:
            raise ValueError("미확보 예외와 가로 이미지 등록은 함께 사용할 수 없습니다")
        fields = {"discover_missing": missing}
    else:
        validate_fields(review)
        ext = image_ext(content)
        fields = {"discover_image": "images/discover-" + Path(image_name(data)).stem + "." + ext,
                  "discover_review": {**review, "sha256": hashlib.sha256(content).hexdigest()}}
        (folder / ("discover." + ext)).write_bytes(content)
    write_json(folder / "discover-preview.json", fields)
    return receipt(data, square, fields)


def approved(path, data, digest, exception=False):
    folder, square = context(path, data)
    entry = folder / "discover-preview.json"
    if not entry.is_file() or not digest:
        raise ValueError("가로 이미지 미리보기와 별도 승인 지문이 필요합니다. scripts/discover.py 사용")
    fields = read_json(entry)
    if receipt(data, square, fields) != digest:
        raise ValueError("초안·미리보기·가로 이미지·권리 정보가 승인 이후 바뀌었습니다")
    content = None
    if exception:
        if set(fields) != {"discover_missing"} or fields["discover_missing"] not in editorial.MISSING_REASONS:
            raise ValueError("미확보 예외 승인 대상이 아닙니다")
    else:
        if set(fields) != {"discover_image", "discover_review"}:
            raise ValueError("가로 이미지와 출처가 필요합니다")
        review = fields["discover_review"]
        validate_fields({k: v for k, v in review.items() if k != "sha256"})
        ext = Path(fields["discover_image"]).suffix
        if ext not in (".png", ".jpg") or fields["discover_image"] != "images/discover-" + Path(image_name(data)).stem + ext:
            raise ValueError("가로 이미지 경로 오류")
        content = (folder / ("discover" + ext)).read_bytes()
        if hashlib.sha256(content).hexdigest() != review["sha256"] or "." + image_ext(content) != ext:
            raise ValueError("가로 이미지가 바뀌었습니다. 새 미리보기와 승인이 필요합니다")
        review.update(approved=True, relevant=True, minimal_text=True)
    return {**fields, "discover_approval": digest}, content, square


def main():
    from preview import resolve_draft
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("draft")
    mode = ap.add_mutually_exclusive_group(required=True)
    mode.add_argument("--image", type=Path, help="기존 PNG/JPEG 그대로 사용")
    mode.add_argument("--metric", choices=POSITIONS, help="이용 범위 확인을 마친 초안 사진과 해당 수치로 가로 시안 제작")
    mode.add_argument("--missing", choices=editorial.MISSING_REASONS, help="가로 이미지 미확보 예외 검토")
    ap.add_argument("--review", type=Path, help="공개 출처와 권리 근거 JSON")
    args = ap.parse_args()
    if bool(args.review) == bool(args.missing):
        ap.error("이미지를 준비할 때만 --review 출처 기록을 함께 지정하세요")
    path = resolve_draft(args.draft)
    data = read_json(path)
    folder, _ = context(path, data)
    review = read_json(args.review) if args.review else None
    if review:
        validate_fields(review)
    content = args.image.read_bytes() if args.image else portrait_preview(data, args.metric) if args.metric else None
    digest = prepare(path, data, content, review, args.missing)
    if content:
        print("인물·수치·잘림·문구·로고·출처·권리 검토", folder / ("discover." + image_ext(content)))
    else:
        print("미확보 예외 검토", args.missing)
    print("검수 기록", folder / "discover-preview.json")
    print("미승인·비공개. 편집 승인 후에만 사용할 지문", digest)


if __name__ == "__main__":
    try:
        main()
    except (ValueError, OSError, KeyError) as error:
        sys.exit(str(error))
