"""숫자로 보는 제작 시스템 시험.  python -m unittest discover tests  (렌더 시험은 Playwright 필요)

발행본(images/, content/published/)은 건드리지 않는다 — 시험 전후 해시를 비교한다.
"""
from __future__ import annotations

import copy
import hashlib
import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(HERE))

import validate  # noqa: E402
from peoplelib import read_json  # noqa: E402

FIX = {n: read_json(HERE / "fixtures" / f"{n}.json") for n in ("koo-jawook", "han-junho")}
OUT = HERE / "output"


def tree_hash(*dirs):
    h = hashlib.sha1()
    for d in dirs:
        for f in sorted((ROOT / d).glob("*")):
            h.update(f.name.encode()); h.update(f.read_bytes())
    return h.hexdigest()


def errs(data, **kw):
    return validate.check(data, allow_existing=True, **kw)[0]


class Validate(unittest.TestCase):
    def test_fixtures_pass(self):
        for n, d in FIX.items():
            self.assertEqual(errs(d), [], n)

    def test_published_conflict(self):
        e = validate.check(FIX["koo-jawook"])[0]
        self.assertTrue(any("이미" in x for x in e))

    def test_duplicate_position(self):
        d = copy.deepcopy(FIX["koo-jawook"]); d["metrics"][1]["position"] = "left-top"
        e = errs(d)
        self.assertTrue(any("중복" in x for x in e) and any("빠짐" in x for x in e))

    def test_tmi_only_right_top(self):
        d = copy.deepcopy(FIX["koo-jawook"])
        for m in d["metrics"]:
            m.pop("type", None)
        self.assertTrue(any("TMI" in x for x in errs(d)))
        d["metrics"][0]["type"] = "tmi"
        self.assertTrue(any("오른쪽 위에만" in x for x in errs(d)))

    def test_source_link(self):
        d = copy.deepcopy(FIX["han-junho"]); d["metrics"][2]["source_ids"] = ["nope"]
        self.assertTrue(any("없는 출처" in x for x in errs(d)))

    def test_bad_date_and_missing(self):
        d = copy.deepcopy(FIX["han-junho"]); d["published_at"] = "2026-02-30"
        self.assertTrue(any("실제 날짜" in x for x in errs(d)))
        d = copy.deepcopy(FIX["han-junho"]); del d["subtitle"]
        self.assertTrue(any("subtitle" in x for x in errs(d)))

    def test_publish_requires_approval_and_photo_rights(self):
        d = copy.deepcopy(FIX["han-junho"])
        e = errs(d, for_publish=True)
        self.assertTrue(any("approved" in x for x in e))
        self.assertTrue(any("사진 출처" in x for x in e))


class Render(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import render
        cls.render = render
        OUT.mkdir(exist_ok=True)
        cls.koo = render.render(FIX["koo-jawook"], OUT / "koo.png")

    def test_size_and_no_overflow(self):
        self.assertEqual(self.koo["size"], [1080, 1080])
        self.assertEqual(self.koo["overflow"], [])

    def test_matches_published_layout(self):
        import measure
        ref, got = measure.boxes(ROOT / "images/koo-jawook-20261204.png"), measure.boxes(OUT / "koo.png")
        worst = max(abs(int(g[i]) - int(r[i])) for k in ref for r, g in [(ref[k], got[k])] if r and g for i in range(4))
        self.assertLessEqual(worst, 12, "발행본과 요소 위치가 12px 넘게 다름")

    def test_bands_and_tmi_dots(self):
        from PIL import Image
        im = Image.open(OUT / "koo.png").convert("RGB")
        band = (196, 196, 191)
        near = lambda c, t: all(abs(a - b) <= 4 for a, b in zip(c, t))
        self.assertTrue(near(im.getpixel((300, 315)), band), "왼쪽 위 띠")
        self.assertFalse(near(im.getpixel((700, 315)), band), "TMI 쪽에는 띠가 없어야 함")
        dots = [x for x in range(545, 840) if im.getpixel((x, 330))[0] < 120]
        self.assertGreater(len(dots), 40, "TMI 점선")
        self.assertGreaterEqual(min(dots), 593, "점선은 595px 근처에서 시작(발행본과 같게)")
        self.assertLessEqual(min(dots), 600)
        for y in (540, 765):   # 둘째·셋째 줄 띠는 가운데를 지나 이어진다(사진 없을 때 보임)
            self.assertTrue(near(im.getpixel((540, y)), band), f"y={y} 띠 연결")

    def test_long_text_autofit(self):
        d = copy.deepcopy(FIX["koo-jawook"])
        d["metrics"][0]["value"] = "1,234,567"; d["metrics"][0]["unit"] = "억원"
        d["metrics"][1]["label"] = "아주 길게 늘어진 소제목이 들어오면 줄어들어야 한다"
        d["metrics"][4]["lines"] = ["설명 줄이 길어서 기본 폭을 넘어가는 경우를 시험합니다", "둘째 줄"]
        d["name"] = "가나다라마바사아자차"
        d["portrait"] = copy.deepcopy(FIX["han-junho"]["portrait"])   # 사진이 있을 때 글자가 가운데를 덮지 않는지
        r = self.render.render(d, OUT / "long.png")
        keys = {s["key"] for s in r["shrunk"]}
        self.assertIn("left-top.value", keys)
        self.assertIn("left-middle.label", keys)
        self.assertEqual(r["size"], [1080, 1080])
        # 최소 글자 크기로도 못 넣는 문구는 '넘침'으로 보고된다(→ preview 종료 코드 2, 발행 기준 미달)
        self.assertEqual({o["key"] for o in r["overflow"]} - {"left-middle.label", "right-middle.lines"}, set())
        self.assertIn("left-middle.label", {o["key"] for o in r["overflow"]})

    def test_refuses_published_folder(self):
        with self.assertRaises(SystemExit):
            self.render.render(FIX["koo-jawook"], ROOT / "images" / "x.png")

    def test_portrait_composite(self):
        p = FIX["han-junho"]["portrait"]["cutout"]
        if not (ROOT / p).exists():
            self.skipTest("배경 제거본 없음(portraits/ 는 저장소 제외)")
        r = self.render.render(FIX["han-junho"], OUT / "han.png")
        self.assertTrue(r["portrait_loaded"])
        from PIL import Image
        im = Image.open(OUT / "han.png").convert("RGB")
        self.assertNotEqual(im.getpixel((540, 700)), (217, 215, 211))  # 가운데에 사람


class Pipeline(unittest.TestCase):
    def setUp(self):
        self.before = tree_hash("images", "content/published")

    def tearDown(self):
        self.assertEqual(self.before, tree_hash("images", "content/published"), "발행본이 바뀌었음")

    def run_py(self, *args):
        return subprocess.run([sys.executable, *map(str, args)], cwd=ROOT, capture_output=True, text=True, encoding="utf-8")

    def test_publish_blocked_without_approval(self):
        r = self.run_py("scripts/publish.py", "2026-12-04-koo-jawook")
        self.assertNotEqual(r.returncode, 0)

    def test_dry_run_publish(self):
        cut = ROOT / FIX["han-junho"]["portrait"]["cutout"]
        if not cut.exists():
            self.skipTest("배경 제거본 없음")
        key = "2099-12-31-unittest-person"
        d = copy.deepcopy(FIX["han-junho"])
        d.update(slug="unittest-person", published_at="2099-12-31")
        d["portrait"].update(credit="시험", usage_rights="시험")
        folder = ROOT / "content" / "drafts" / key
        try:
            folder.mkdir(parents=True, exist_ok=True)
            (folder / "draft.json").write_text(json.dumps(d, ensure_ascii=False), encoding="utf-8")
            r = self.run_py("scripts/publish.py", key, "--dry-run")          # 미리보기 전 → 거부
            self.assertNotEqual(r.returncode, 0)
            self.assertIn("미리보기", r.stdout)
            r = self.run_py("scripts/preview.py", key, "--no-site")
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
            r = self.run_py("scripts/publish.py", key, "--dry-run")          # 가로 승인 누락 거부
            self.assertNotEqual(r.returncode, 0)
            self.assertIn("가로 이미지", r.stdout)
            review = {"credit":"databrew", "rights":"owned", "rights_evidence":"test fixture",
                      "source_url":"https://people.databrew.co.kr/", "alt":"test fixture"}
            source = folder / "review.json"
            source.write_text(json.dumps(review), encoding="utf-8")
            r = self.run_py("scripts/discover.py", key, "--image", "images/discover-lee-hyunjung-20261205.png",
                            "--review", source)
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
            digest = r.stdout.strip().split()[-1]
            self.assertRegex(digest, r"^[a-f0-9]{64}$")
            r = self.run_py("scripts/publish.py", key, "--dry-run", "--approve-discover", digest)
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
            n = len(list((ROOT / "content/published").glob("*.json"))) + 1
            self.assertIn(f"인물 {n}건", r.stdout)
            d["metrics"][3]["value"] = "155"                                  # 미리보기 뒤 수정 → 거부
            (folder / "draft.json").write_text(json.dumps(d, ensure_ascii=False), encoding="utf-8")
            r = self.run_py("scripts/publish.py", key, "--dry-run")
            self.assertNotEqual(r.returncode, 0)
            self.assertIn("바뀌었습니다", r.stdout)
        finally:
            shutil.rmtree(folder, ignore_errors=True)


class Build(unittest.TestCase):
    def test_build_from_published(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "site"
            r = subprocess.run([sys.executable, "build.py", "--out", str(out)], cwd=ROOT, capture_output=True, text=True, encoding="utf-8")
            self.assertEqual(r.returncode, 0, r.stderr)
            api = json.loads((out / "api/people.json").read_text(encoding="utf-8"))
            self.assertEqual(api["items"][0]["slug"], api["featured"])
            for k in ("name", "title", "date", "url", "image"):   # 허브가 읽는 키
                self.assertIn(k, api["items"][0])
            import xml.dom.minidom
            xml.dom.minidom.parse(str(out / "feed.xml"))
            self.assertTrue((out / "assets/og.png").exists())
            self.assertFalse((out / "content").exists(), "초안이 사이트에 섞임")

    def test_featured_ordering(self):
        with tempfile.TemporaryDirectory() as tmp:
            src = Path(tmp) / "pub"; src.mkdir()
            for f in (ROOT / "content/published").glob("2026-12-04-*.json"):   # 같은 날짜 두 사람으로 순서만 시험
                d = read_json(f); d["featured"] = d["slug"] == "koo-jawook"
                (src / f.name).write_text(json.dumps(d, ensure_ascii=False), encoding="utf-8")
            out = Path(tmp) / "site"
            r = subprocess.run([sys.executable, "build.py", "--content", str(src), "--out", str(out)], cwd=ROOT,
                               capture_output=True, text=True, encoding="utf-8")
            self.assertEqual(r.returncode, 0, r.stderr)
            api = json.loads((out / "api/people.json").read_text(encoding="utf-8"))
            self.assertEqual(api["items"][0]["slug"], "koo-jawook")


if __name__ == "__main__":
    unittest.main()
