"""숫자로 보는 — 제작 도구 공용 모듈 (경로 · 브라우저 · 분류)"""
from __future__ import annotations

import glob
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
