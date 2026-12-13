import hashlib
from pathlib import Path
import tempfile
import unittest

import build
from scripts import check_articles, editorial


class EditorialTest(unittest.TestCase):
    def test_every_published_article(self):
        self.assertTrue(check_articles.audit())

    def test_wide_size_limits(self):
        for size in ((1600,900), (1200,675)):
            self.assertTrue(editorial.valid_size(size))
        for size in ((1080,1080), (1200,630), (1199,674), None):
            self.assertFalse(editorial.valid_size(size))

    def test_no_invented_dates(self):
        self.assertIsNone(editorial.modified({"published_at":"2024-11-12","slug":"unmodified"}))
        self.assertTrue(editorial.review_errors({"published_at":"2024-11-12","modified_at":"2024-11-11"},Path(".")))
        self.assertEqual(editorial.modified({"published_at":"2026-12-09","slug":"cho-hee-dae"}),"2026-12-10")

    def test_landscape_requires_evidence_matching_the_exact_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            path = root / "images" / "approved.jpg"
            path.parent.mkdir()
            path.write_bytes(b"test bytes for digest validation")
            record = {"discover_image":"images/approved.jpg"}
            self.assertTrue(editorial.review_errors(record,root))
            record["discover_review"] = {
                "credit":"test", "source_url":"https://example.org/photos/1", "alt":"test",
                "rights":"licensed", "rights_evidence":"test record",
                "sha256":hashlib.sha256(path.read_bytes()).hexdigest(),
                "approved":True, "relevant":True, "minimal_text":True,
            }
            self.assertFalse(editorial.review_errors(record,root))
            record["discover_review"]["relevant"] = False
            self.assertTrue(editorial.review_errors(record,root))
            record["discover_review"]["relevant"] = True
            path.write_bytes(b"changed")
            self.assertTrue(editorial.review_errors(record,root))
            record["discover_image"] = "images/../approved.jpg"
            self.assertTrue(editorial.review_errors(record,root))

    def test_preview_is_independent_of_body_and_hub_image(self):
        site, items = build.load()
        item = dict(items[0], discover_image="images/approved.jpg", _discover_size=(1600,900),
                    discover_review={"source_url":"https://example.org/photos/1","credit":"test","alt":"test"})
        page = build.build_person(site,[item],0)
        self.assertTrue(check_articles.check(site,item,page).endswith("/approved.jpg"))
        self.assertIn('property="og:image:width" content="1600"',page)
        self.assertIn('src="../../../../'+item["image"]+'"',page)
        self.assertIn('"image": "'+site["site_url"]+"/"+item["image"]+'"',build.build_api(site,[item]))
