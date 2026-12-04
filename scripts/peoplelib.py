"""숫자로 보는 — 제작 도구 공용 모듈 (경로 · 브라우저 · 분류)"""
from __future__ import annotations

import glob
import hashlib
import json
import os
from contextlib import contextmanager
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TEMPLATES = ROOT / "templates"
DRAFTS = ROOT / "content" / "drafts"
PUBLISHED = ROOT / "content" / "published"
IMAGES = ROOT / "images"
ORIGINALS = ROOT / "portraits" / "originals"
CUTOUTS = ROOT / "portraits" / "cutouts"
SCHEMA = ROOT / "schemas" / "person.schema.json"

CATEGORY_KO = {
    "politics": "정치", "economy": "경제·기업", "sports": "스포츠",
    "culture": "문화·연예", "society": "사회", "international": "국제",
}
CATEGORY_CODES = {v: k for k, v in CATEGORY_KO.items()}
POSITIONS = ("left-top", "left-middle", "left-bottom", "right-top", "right-middle", "right-bottom")


def category_ko(value: str) -> str:
    return CATEGORY_KO.get(value, value)


def read_json(path: Path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def write_json(path: Path, data) -> None:
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    Path(path).write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def key_of(data: dict) -> str:
    """발행 단위 식별자: YYYYMMDD-slug 와 같은 파일 이름에 쓴다."""
    return f"{data['published_at']}-{data['slug']}"


def image_name(data: dict) -> str:
    return f"{data['slug']}-{data['published_at'].replace('-', '')}.png"


def _chromium_path() -> str | None:
    """설치된 Playwright 브라우저 중 가장 새 것. 파이썬 패키지와 버전이 달라도 쓸 수 있게 직접 고른다."""
    base = os.path.expanduser("~/AppData/Local/ms-playwright")
    pats = ["chromium_headless_shell-*/chrome-headless-shell-win64/chrome-headless-shell.exe",
            "chromium-*/chrome-win64/chrome.exe", "chromium-*/chrome-win/chrome.exe"]
    for pat in pats:
        found = sorted(glob.glob(os.path.join(base, pat)))
        if found:
            return found[-1]
    return None


@contextmanager
def browser_page(width: int, height: int):
    from playwright.sync_api import sync_playwright
    with sync_playwright() as p:
        try:
            b = p.chromium.launch()
        except Exception:
            exe = _chromium_path()
            if not exe:
                raise SystemExit("Playwright 브라우저가 없습니다: python -m playwright install chromium")
            b = p.chromium.launch(executable_path=exe)
        try:
            page = b.new_page(viewport={"width": width, "height": height}, device_scale_factor=1)
            yield page
        finally:
            b.close()


def screenshot_file(html: Path, out: Path, width: int, height: int) -> Path:
    """정적 HTML 한 장을 그대로 PNG 로."""
    with browser_page(width, height) as page:
        page.goto(html.resolve().as_uri())
        page.evaluate("document.fonts.ready")
        out.parent.mkdir(parents=True, exist_ok=True)
        page.locator("#canvas").screenshot(path=str(out))
    return out


# ---------------------------------------------------------------- 승인한 미리보기 = 발행 이미지 ----
def _sha(path: Path) -> str:
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def draft_digest(data: dict) -> str:
    """초안 내용(status 제외) + 배경 제거 사진 파일의 지문. 미리보기 뒤에 바뀌었는지 확인할 때 쓴다."""
    body = {k: v for k, v in data.items() if k != "status"}
    h = hashlib.sha256(json.dumps(body, ensure_ascii=False, sort_keys=True).encode())
    cut = (data.get("portrait") or {}).get("cutout")
    if cut and (ROOT / cut).is_file():
        h.update(_sha(ROOT / cut).encode())
    return h.hexdigest()


def write_stamp(png: Path, data: dict, report: dict | None = None) -> Path:
    stamp = Path(png).with_name("preview.stamp.json")
    write_json(stamp, {"draft": draft_digest(data), "png": _sha(png),
                       "overflow": (report or {}).get("overflow", [])})
    return stamp


def stamp_problem(png: Path, data: dict) -> str | None:
    """미리보기 PNG 가 지금 초안과 같은지. 다르면 이유를 돌려준다."""
    stamp = Path(png).with_name("preview.stamp.json")
    if not Path(png).is_file() or not stamp.is_file():
        return "미리보기 PNG 가 없습니다 — preview 를 먼저 돌려 사용자 확인을 받으세요"
    st = read_json(stamp)
    if st.get("draft") != draft_digest(data):
        return "미리보기 이후 초안(또는 사진)이 바뀌었습니다 — preview 를 다시 돌려 확인받으세요"
    if st.get("png") != _sha(png):
        return "미리보기 PNG 파일이 바뀌었습니다 — preview 를 다시 돌리세요"
    if st.get("overflow"):
        return "미리보기에서 글자 넘침이 있었습니다(빨간 테두리) — 문구를 줄여 다시 미리보기 하세요"
    return None
