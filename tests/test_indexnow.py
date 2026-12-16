import json
import unittest
from unittest.mock import MagicMock

from scripts import indexnow as ix


class NaverTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.site, cls.items = ix.build.load()
        cls.item = cls.items[0]

    def test_no_history_drafts_or_infrastructure(self):
        item = self.item
        path = f"content/published/{item['date']}-{item['slug']}.json"
        row = json.loads((ix.ROOT / path).read_text(encoding="utf-8"))
        self.assertEqual(ix.changed(self.items, {"assets/app.js", "content/drafts/preview.json"}, None), [])
        self.assertEqual(ix.changed(self.items, {path}, lambda _: dict(row, seq=0)), [])
        self.assertEqual(ix.changed(self.items, {path}, lambda _: None), [item])
        self.assertEqual(ix.changed(self.items, {path}, lambda _: dict(row, article_title="before")), [item])
        self.assertEqual(ix.changed([dict(item, status="draft")], {path}, lambda _: None), [])
        with self.assertRaises(ValueError):
            ix.from_push(self.items, "0"*40)

    def test_publish_checks_and_no_redirects(self):
        item = self.item
        fixture = {"proof.txt": b"proof", "robots.txt": b"User-agent: *\nAllow: /",
                   "sitemap.xml": ix.build.build_sitemap(self.site, self.items).encode(),
                   item["_path"]: ix.build.build_person(self.site, self.items, 0).encode()}
        for image in ix.build.article_images(self.site, item):
            path = image.removeprefix(ix.BASE)
            fixture[path] = (ix.ROOT / path).read_bytes()

        def verify(**overrides):
            return ix.verify(self.site, self.items, [item], "proof", {**fixture, **overrides}.__getitem__)

        self.assertEqual(verify(), [ix.BASE + item["_path"]])
        for error in [{"proof.txt": b"another"}, {"robots.txt": b"User-agent: Yeti\nDisallow: /"},
                      {item["_path"]: b"outdated"}, {item["image"]: b"old image"}]:
            with self.assertRaises(ValueError):
                verify(**error)

    def test_one_request_for_current_domain_only(self):
        opener = MagicMock()
        url = ix.BASE + self.item["_path"]
        ix.submit([], "proof", opener)
        with self.assertRaises(ValueError):
            ix.submit(["https://example.org/"], "proof", opener)
        opener.open.assert_not_called()
        opener.open.return_value.__enter__.return_value.status = 202
        self.assertIn("proof pending", ix.submit([url], "proof", opener))
        req = opener.open.call_args.args[0]
        self.assertEqual(req.full_url, "https://searchadvisor.naver.com/indexnow")
        self.assertEqual(json.loads(req.data), {"key": "proof", "urlList": [url], "host": ix.HOST})
        opener.open.return_value.__enter__.return_value.status = 429
        with self.assertRaises(ValueError):
            ix.submit([url], "proof", opener)
        self.assertEqual(opener.open.call_count, 2)
