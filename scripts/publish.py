#!/usr/bin/env python3
"""발행 — 사용자가 '승인. 발행해줘' 라고 명시한 뒤에만 --approve 를 붙여 실행한다.

    python scripts/publish.py content/drafts/<key> --approve --approve-discover <SHA256>
    python scripts/publish.py <key> --approve --approve-discover <SHA256> --local-only   # 커밋·push·운영 확인 생략(시험용)
    python scripts/publish.py <key> --dry-run --approve-discover <SHA256>                # 임시 복사본에서 전 과정 시험(저장소 무변경)

순서: 승인 확인 → 발행 기준 검사 → 승인한 미리보기 PNG → images/ → 발행 파일(content/published/) →
      사이트 생성(상세·아카이브·검색·사이트맵·RSS·OG·허브용 api) → git 커밋·push →
      Actions 배포 완료 대기 → 운영 URL 한 번 확인.
운영 URL 확인에 실패하면 '발행 완료'가 아니다(종료 코드 4).
이미 있는 발행 파일·이미지는 절대 덮어쓰지 않는다.
"""
from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from peoplelib import IMAGES, PUBLISHED, ROOT, image_name, key_of, read_json, stamp_problem, write_json  # noqa: E402
import discover
import validate as validate_mod  # noqa: E402
from preview import resolve_draft  # noqa: E402

REPO = "raspos/people"
UA = {"User-Agent": "people-publish-check"}


def git(*args, check=True):
    r = subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True, encoding="utf-8")
    if check and r.returncode:
        raise SystemExit(f"git {' '.join(args)} 실패\n{r.stdout}{r.stderr}")
    return r.stdout.strip()


def fetch(url, timeout=20):
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.status, r.read()


def wait_deploy(sha: str, limit=900) -> str:
    """해당 커밋의 Pages 배포 워크플로가 끝날 때까지(최대 15분) 기다린다. 공개 API, 30초 간격."""
    url = f"https://api.github.com/repos/{REPO}/actions/runs?head_sha={sha}&per_page=5"
    t0 = time.time()
    while time.time() - t0 < limit:
        try:
            _, body = fetch(url)
            runs = json.loads(body).get("workflow_runs", [])
            if runs and all(r["status"] == "completed" for r in runs):
                return "success" if all(r["conclusion"] == "success" for r in runs) else \
                    ",".join(str(r["conclusion"]) for r in runs)
        except Exception:
            pass
        time.sleep(30)
    return "timeout"


def verify_live(site_url: str, data: dict) -> list[str]:
    from check_articles import build, check_sitemap, read, verify_article
    site, items = build.load()
    stamp = int(time.time())
    def get(path):
        return read(f"{site_url}/{path}?v={stamp}")
    try:
        item = next(i for i in items if i["slug"] == data["slug"] and i["date"] == data["published_at"])
        verify_article(site, item, get)
        check_sitemap(site, [item], get("sitemap.xml"))
        entries = json.loads(get("api/people.json"))["items"]
        expected = json.loads(build.build_api(site, [item]))["items"][0]
        if [e for e in entries if e.get("url") == expected["url"]] != [expected]:
            raise ValueError("발행된 인물과 허브 API의 본문 또는 가로 이미지가 다릅니다")
        print(f"  허브 대표 콘텐츠(items[0]): {entries[0]['name']} — {entries[0]['title']}")
    except Exception as e:
        return [f"운영 발행본 검증 실패 ({e})"]
    return []


def dry_run(draft_arg: str, approval: list[str]) -> int:
    """저장소를 임시 폴더에 복사해 거기서 --local-only 로 전 과정을 돌린다."""
    draft = resolve_draft(draft_arg).resolve()
    with tempfile.TemporaryDirectory() as tmp:
        dst = Path(tmp) / "people"
        shutil.copytree(ROOT, dst, ignore=shutil.ignore_patterns(".git", "_site", "_preview", "__pycache__", "tests"))
        rel = draft.relative_to(ROOT)
        r = subprocess.run([sys.executable, str(dst / "scripts" / "publish.py"), str(dst / rel), "--approve", "--local-only", *approval],
                           text=True, encoding="utf-8")
        print(f"(시험 실행 — 임시 폴더에서만 진행했고 저장소는 그대로입니다: 종료 코드 {r.returncode})")
        return r.returncode


def main(argv=None):
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser()
    ap.add_argument("draft")
    ap.add_argument("--approve", action="store_true", help="사용자가 '승인. 발행해줘' 라고 했을 때만")
    ap.add_argument("--local-only", action="store_true")
    ap.add_argument("--dry-run", action="store_true")
    decision = ap.add_mutually_exclusive_group()
    decision.add_argument("--approve-discover", metavar="SHA256", help="사용자가 가로 시안·출처·권리를 승인한 지문")
    decision.add_argument("--approve-missing", metavar="SHA256", help="사용자가 명시적으로 승인한 미확보 예외 지문")
    decision.add_argument("--skip-discover", action="store_true", help="가로 썸네일 없이 정사각형만 발행(2026-12-18 기본 방식)")
    a = ap.parse_args(argv)
    if a.dry_run:
        args = (["--approve-discover", a.approve_discover] if a.approve_discover else
                ["--approve-missing", a.approve_missing] if a.approve_missing else
                ["--skip-discover"] if a.skip_discover else [])
        return dry_run(a.draft, args)
    if not a.approve:
        print("발행하지 않았습니다: 사용자 승인('승인. 발행해줘') 확인 표시 --approve 가 없습니다.")
        return 3

    path = resolve_draft(a.draft)
    data = read_json(path)
    data["status"] = "approved"

    print("1) 발행 기준 검사")
    errors, warns = validate_mod.check(data, for_publish=True)
    for w in warns:
        print("  주의:", w)
    if errors:
        for e in errors:
            print("  오류:", e)
        return 1

    key, name = key_of(data), image_name(data)
    rec_path, img_path = PUBLISHED / f"{key}.json", IMAGES / name
    if rec_path.exists() or img_path.exists():
        print(f"  오류: 이미 발행된 파일이 있습니다 — 덮어쓰지 않습니다 ({rec_path.name}, {name})")
        return 1

    print("2) 최종 PNG — 사용자가 확인한 미리보기 PNG 를 그대로 쓴다")
    preview_png = path.parent / "infographic.png"
    problem = stamp_problem(preview_png, data)
    if problem:
        print("  오류:", problem)
        return 1
    from PIL import Image
    with Image.open(preview_png) as im:
        if im.size != (1080, 1080):
            print("  오류: 크기가 1080×1080 이 아님", im.size)
            return 1
    try:
        if a.skip_discover:
            a.approve_missing = discover.prepare(path, data, missing="editorial-skip")
        fields, wide, square = discover.approved(path, data, a.approve_discover or a.approve_missing,
                                                 exception=bool(a.approve_missing))
    except (OSError, ValueError, KeyError) as exc:
        print(f"  발행 보류 — {exc}")
        return 1

    print("3) 발행 파일")
    seqs = [read_json(f).get("seq", 0) for f in PUBLISHED.glob("*.json")]
    rec = {k: v for k, v in data.items() if not k.startswith("_")}
    rec.update({"image": f"images/{name}", "seq": max(seqs, default=0) + 1, "status": "published"})
    rec.update(fields)
    outputs = {img_path: square}
    if wide is not None:
        outputs[ROOT / rec["discover_image"]] = wide
    outputs[rec_path] = (json.dumps(rec, ensure_ascii=False, indent=2) + "\n").encode()
    created = []
    try:
        for target, body in outputs.items():
            with target.open("xb") as stream:
                created.append(target)
                stream.write(body)
            print(" ", target.relative_to(ROOT))
        print("4) 사이트 생성 및 기사·이미지·사이트맵 검사")
        r = subprocess.run([sys.executable, str(ROOT / "build.py")], capture_output=True, text=True, encoding="utf-8")
        if r.returncode:
            raise ValueError(r.stdout + r.stderr)
    except (OSError, ValueError) as exc:
        for target in reversed(created):
            target.unlink(missing_ok=True)
        print(f"  오류: 이번 발행에서 만든 파일만 되돌렸습니다. {exc}")
        return 1
    print("  " + r.stdout.strip().splitlines()[-1])
    data["status"] = "published"
    write_json(path, data)

    if a.local_only:
        print("5) 커밋·push·운영 확인 — 건너뜀(--local-only). 공개되지 않았습니다.")
        return 0

    print("5) 커밋·push")
    git("fetch", "-q", "origin", "main")
    ahead = git("rev-list", "--count", "origin/main..HEAD")
    staged = git("diff", "--cached", "--name-only")
    if ahead != "0" or staged:
        print(f"  멈춤: 발행과 무관한 미반영 커밋 {ahead}개 / 스테이징된 파일이 있어 함께 공개되지 않도록 커밋·push 하지 않았습니다.")
        print("  발행 파일은 만들어 두었습니다(images/, content/published/). 사용자 확인 뒤 push 하세요.")
        return 5
    paths = [target.relative_to(ROOT).as_posix() for target in outputs]
    git("add", "--", *paths)
    git("commit", "-m", f"발행: {data['name']} — {data['article_title']} ({data['published_at']})", "--", *paths)
    git("push", "origin", "main")
    sha = git("rev-parse", "HEAD")
    print(f"  {sha[:7]} push 완료")

    print("6) 배포 대기 → 운영 확인")
    state = wait_deploy(sha)
    site_url = read_json(ROOT / "site.json")["site_url"].rstrip("/")
    if state != "success":
        print(f"  배포 상태: {state} — 발행 완료로 보지 않습니다. Actions 를 확인하세요.")
        return 4
    problems = verify_live(site_url, data)
    if problems:
        for p in problems:
            print("  문제:", p)
        print("  운영 확인 실패 — 발행 완료로 보지 않습니다.")
        return 4
    print(f"  확인: {site_url}/{data['published_at'].replace('-', '/')}/{data['slug']}/")
    print("발행 완료")
    return 0


if __name__ == "__main__":
    sys.exit(main())
