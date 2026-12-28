"""The start screen must survive older generated records and expose real durations."""
from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from app import create_app
from companion import content, studio

DOMAINS = ["letters", "phonics", "vocabulary", "grammar", "reading"]


class CatalogResilienceTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.app = create_app({"TESTING": True, "DATABASE": str(Path(self.tmp.name) / "catalog.sqlite3")})
        self.client = self.app.test_client()
        self.assertEqual(self.client.post("/api/diagnostic", json={"answers": {}, "skipped": DOMAINS}).status_code, 200)

    def test_legacy_generated_translation_without_minutes_does_not_break_catalog(self):
        legacy = {
            "id": "gen-t-legacy-no-minutes", "short_title": "旧版翻译", "type": "zh-en",
            "prompt_zh": "我每天学习英语。", "reference": "I study English every day.",
        }
        content.register_generated("translation", legacy)
        self.addCleanup(self._remove_generated, content.translations, legacy)
        response = self.client.get("/api/catalog")
        self.assertEqual(response.status_code, 200)
        entry = next(x for x in response.get_json()["translations"] if x["id"] == legacy["id"])
        self.assertEqual(entry["title"], "旧版翻译")
        self.assertEqual(entry["minutes"], 15)
        self.assertEqual(entry["level"], 1)
        self.assertEqual(entry["type"], "zh-en")

    def test_new_generated_translation_always_has_minutes(self):
        for pace in range(1, 6):
            item = studio._build_translation(7, pace)
            self.assertIn("minutes", item, f"pace {pace} generated no duration")
            self.assertGreater(item["minutes"], 0)
            self.assertTrue(item["id"].startswith("gen-t-d7-p"))

    def test_home_and_catalog_still_work_with_opaque_generated_metadata(self):
        legacy = {"id": "gen-g-legacy-no-minutes", "title": "旧语法", "exercises": []}
        content.register_generated("grammar", legacy)
        self.addCleanup(self._remove_generated, content.grammar_lessons, legacy)
        self.assertEqual(self.client.get("/api/home").status_code, 200)
        self.assertEqual(self.client.get("/api/catalog").status_code, 200)

    @staticmethod
    def _remove_generated(loader, item):
        items = loader()
        if item in items:
            items.remove(item)


if __name__ == "__main__":
    unittest.main()
