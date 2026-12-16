"""새 초안만 임시 폴더에서 확인한다. 배포나 외부 요청 없음."""
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import discover
import editorial
from peoplelib import read_json, write_json, write_stamp


class DiscoverTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        drafts = self.root / "drafts"
        mocked = patch.object(discover, "DRAFTS", drafts)
        mocked.start()
        self.addCleanup(mocked.stop)
        self.path = drafts / "2026-12-05-example" / "draft.json"
        self.data = {"slug": "example", "published_at": "2026-12-05", "status": "draft"}
        write_json(self.path, self.data)
        self.square = self.path.with_name("infographic.png")
        self.square.write_bytes(b"unchanged square fixture")
        write_stamp(self.square, self.data)
        self.wide = (ROOT / "images/discover-lee-hyunjung-20261205.png").read_bytes()
        self.review = {"credit": "databrew", "source_url": "https://people.databrew.co.kr/",
                       "rights": "owned", "rights_evidence": "test fixture", "alt": "test"}
        self.target = self.root / "images/example.png"
        self.target.parent.mkdir()
        self.target.write_bytes(self.square.read_bytes())

    def test_approval_is_bound_to_the_exact_preview_and_evidence(self):
        digest = discover.prepare(self.path, self.data, self.wide, self.review)
        review_copy = self.path.with_name("discover-preview.json")
        self.assertNotIn("approved", read_json(review_copy)["discover_review"])
        for bad in ("", "0" * 64):
            with self.assertRaises(ValueError):
                discover.approved(self.path, self.data, bad)
        fields, content, square = discover.approved(self.path, self.data, digest)
        self.assertEqual(content, self.wide)
        self.assertEqual(square, self.square.read_bytes())
        rec = dict(self.data, image="images/example.png", status="published", seq=2, **fields)
        self.assertEqual(editorial.publication_errors(rec, self.root), [])
        self.assertTrue(editorial.publication_errors(dict(rec, name="modified"), self.root))
        self.target.write_bytes(b"changed")
        self.assertTrue(editorial.publication_errors(rec, self.root))
        self.path.with_name("discover.png").write_bytes(b"tampered")
        with self.assertRaisesRegex(ValueError, "바뀌었습니다"):
            discover.approved(self.path, self.data, digest)
        discover.prepare(self.path, self.data, self.wide, dict(self.review, alt="changed"))
        with self.assertRaisesRegex(ValueError, "바뀌었습니다"):
            discover.approved(self.path, self.data, digest)

    def test_missing_requires_separate_approval_and_reason(self):
        rec = dict(self.data, image="images/example.png")
        self.assertTrue(editorial.publication_errors(rec, self.root))
        digest = discover.prepare(self.path, self.data, missing="rights-unconfirmed")
        with self.assertRaises(ValueError):
            discover.approved(self.path, self.data, digest)
        fields, content, _ = discover.approved(self.path, self.data, digest, exception=True)
        self.assertIsNone(content)
        self.assertEqual(editorial.publication_errors({**rec, **fields}, self.root), [])
        self.assertTrue(editorial.publication_errors({**rec, **fields, "discover_missing": "other"}, self.root))

    def test_private_fields_and_unsuitable_images_are_blocked(self):
        for fields in ({"rights": ""}, {"private_key": "invalid"}, {"rights_evidence": " "},
                       {"source_url": "file:///a"}, {"license_url": "https://invalid.example"},
                       {"source_url": "https://example.org/a?token=redacted"}):
            with self.assertRaises(ValueError):
                discover.prepare(self.path, self.data, self.wide, dict(self.review, **fields))
        with self.assertRaises(ValueError):
            discover.image_ext((ROOT / "images/lee-hyunjung-20261205.png").read_bytes())
        self.assertFalse(self.path.with_name("discover.png").exists())

    def test_metric_preview_uses_an_existing_cleared_cutout_locally(self):
        data = read_json(ROOT / "content/published/2026-12-15-lee-chang-dong.json")
        if not (ROOT / data["portrait"]["cutout"]).is_file():
            self.skipTest("사진 원본은 공개 저장소에 없음")
        content = discover.portrait_preview(data, "left-middle")
        self.assertEqual(discover.image_ext(content), "png")
        from PIL import Image
        from io import BytesIO
        with Image.open(BytesIO(content)) as img:
            self.assertEqual(img.size, (1600, 900))
