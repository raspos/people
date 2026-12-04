#!/usr/bin/env python3
"""숫자로 보는 — 로컬 제작 화면 (127.0.0.1 전용, 공개 서버 아님)

    python studio/server.py            → http://127.0.0.1:8792/

초안 불러오기·수정·사진 업로드·배경 제거·실시간 미리보기·PNG 출력·발행 전 검사.
발행 기능은 없다. 발행은 Claude Code 에서 사용자 승인 후 scripts/publish.py 로만 한다.
"""
from __future__ import annotations

import json
import mimetypes
import re
import sys
import traceback
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "scripts"))
from peoplelib import CUTOUTS, DRAFTS, ORIGINALS, ROOT, key_of, read_json, write_json  # noqa: E402
import validate as validate_mod  # noqa: E402

PORT = 8792
KEY_RE = re.compile(r"^\d{4}-\d{2}-\d{2}-[a-z0-9]+(?:-[a-z0-9]+)*$")
STATIC_OK = ("studio/", "templates/", "portraits/cutouts/", "content/drafts/", "images/")


def draft_path(key: str) -> Path:
    if not KEY_RE.match(key or ""):
        raise ValueError("잘못된 초안 키")
    return DRAFTS / key / "draft.json"


def blank(date="", slug="") -> dict:
    pos = ["left-top", "left-middle", "left-bottom", "right-top", "right-middle", "right-bottom"]
    return {
        "schema_version": "1.0", "name": "", "slug": slug, "published_at": date, "category": "politics",
        "subtitle": "", "article_title": "", "description": ["", "", ""], "keywords": [],
        "metrics": [{"position": p, **({"type": "tmi"} if p == "right-top" else {}), "label": "", "value": "",
                     "unit": "", "lines": ["", ""], "source_ids": []} for p in pos],
        "portrait": {"original": "", "cutout": "", "credit": "", "source_url": "", "usage_rights": "",
                     "layout": {"scale": 1, "offset_x": 0, "offset_y": 0}},
        "sources": [{"id": "s1", "name": "", "url": "", "as_of": ""}],
        "featured": True, "status": "draft",
    }


class H(BaseHTTPRequestHandler):
    def log_message(self, fmt, *args):
        pass

    def send(self, code, body, ctype="application/json; charset=utf-8"):
        if isinstance(body, (dict, list)):
            body = json.dumps(body, ensure_ascii=False).encode()
        elif isinstance(body, str):
            body = body.encode()
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def body(self) -> bytes:
        n = int(self.headers.get("Content-Length") or 0)
        return self.rfile.read(n) if n else b""

    def do_GET(self):
        u = urlparse(self.path)
        q = parse_qs(u.query)
        try:
            if u.path in ("/", "/studio", "/studio/"):
                return self.static("studio/index.html")
            if u.path == "/api/drafts":
                keys = sorted((p.parent.name for p in DRAFTS.glob("*/draft.json")), reverse=True)
                return self.send(200, keys)
            if u.path == "/api/draft":
                return self.send(200, read_json(draft_path(q["key"][0])))
            if u.path == "/api/blank":
                return self.send(200, blank())
            return self.static(u.path.lstrip("/"))
        except Exception as e:
            return self.send(400, {"error": str(e)})

    def static(self, rel):
        if not rel.startswith(STATIC_OK) or ".." in rel:
            return self.send(404, {"error": "없음"})
        f = (ROOT / rel).resolve()
        if ROOT.resolve() not in f.parents or not f.is_file():
            return self.send(404, {"error": "없음"})
        ctype = mimetypes.guess_type(f.name)[0] or "application/octet-stream"
        if f.suffix == ".ttf":
            ctype = "font/ttf"
        return self.send(200, f.read_bytes(), ctype)

    def do_POST(self):
        u = urlparse(self.path)
        q = parse_qs(u.query)
        try:
            if u.path == "/api/save":
                data = json.loads(self.body())
                if not data.get("slug") or not data.get("published_at"):
                    return self.send(400, {"error": "slug 와 발행일을 먼저 넣어 주세요"})
                data["status"] = "draft"
                key = key_of(data)
                old = q.get("key", [None])[0]
                write_json(draft_path(key), data)
                return self.send(200, {"key": key, "renamed_from": old if old and old != key else None})
            if u.path == "/api/upload":
                key = q["key"][0]
                ext = Path(q["name"][0]).suffix.lower()
                if ext not in (".jpg", ".jpeg", ".png", ".webp"):
                    return self.send(400, {"error": "JPG·PNG·WebP 만"})
                data = read_json(draft_path(key))
                dest = ORIGINALS / f"{data['slug']}-{data['published_at'].replace('-', '')}{ext}"
                dest.parent.mkdir(parents=True, exist_ok=True)
                dest.write_bytes(self.body())
                data["portrait"]["original"] = dest.relative_to(ROOT).as_posix()
                data["portrait"]["cutout"] = ""
                write_json(draft_path(key), data)
                return self.send(200, data)
            if u.path == "/api/cutout":
                import remove_background as rb
                key = q["key"][0]
                data = read_json(draft_path(key))
                if not data["portrait"].get("original"):
                    return self.send(400, {"error": "사진을 먼저 올려 주세요"})
                out = CUTOUTS / f"{data['slug']}-{data['published_at'].replace('-', '')}.png"
                info = rb.cut(ROOT / data["portrait"]["original"], out)
                data["portrait"]["cutout"] = out.relative_to(ROOT).as_posix()
                write_json(draft_path(key), data)
                return self.send(200, {"data": data, "info": info})
            if u.path == "/api/render":
                import render as render_mod
                key = q["key"][0]
                p = draft_path(key)
                from peoplelib import write_stamp
                d = read_json(p)
                report = render_mod.render(d, p.parent / "infographic.png")
                write_stamp(p.parent / "infographic.png", d, report)
                return self.send(200, {"report": report, "url": f"/content/drafts/{key}/infographic.png"})
            if u.path == "/api/check":
                data = json.loads(self.body())
                errors, warns = validate_mod.check(data, for_publish=q.get("publish", ["0"])[0] == "1")
                return self.send(200, {"errors": errors, "warnings": warns})
            return self.send(404, {"error": "없음"})
        except SystemExit as e:
            return self.send(400, {"error": str(e)})
        except Exception as e:
            traceback.print_exc()
            return self.send(500, {"error": str(e)})


def main():
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    port = int(sys.argv[1]) if len(sys.argv) > 1 else PORT
    srv = ThreadingHTTPServer(("127.0.0.1", port), H)
    print(f"제작 화면: http://127.0.0.1:{port}/  (끄려면 Ctrl+C)")
    srv.serve_forever()


if __name__ == "__main__":
    main()
