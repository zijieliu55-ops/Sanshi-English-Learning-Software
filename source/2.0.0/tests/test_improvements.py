"""Regression tests for the pacing, module timing, usage and pause-friendly timer APIs."""
from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from app import create_app
from companion import ai

DOMAINS = ["letters", "phonics", "vocabulary", "grammar", "reading"]


class ImprovementTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.app = create_app({"TESTING": True, "DATABASE": str(Path(self.tmp.name) / "test.sqlite3")})
        self.client = self.app.test_client()

    def post(self, path, payload):
        response = self.client.post(path, json=payload)
        self.assertEqual(response.status_code, 200, response.get_data(as_text=True))
        return response.get_json()

    def test_learning_settings_can_change_pace_and_module_lengths(self):
        self.post("/api/diagnostic", {"answers": {}, "skipped": DOMAINS})
        learning = self.client.get("/api/settings/learning").get_json()
        self.assertIn("pace_level", learning)
        self.assertEqual(set(learning["modules"]), {"vocabulary", "grammar", "reading", "cloze", "translation", "writing"})
        changed = self.post("/api/settings/pace", {"level": 1})
        self.assertEqual(changed["settings"]["pace_level"], 1)
        self.assertEqual(changed["today"]["adaptive"]["level"], "normal")
        mods = self.post("/api/settings/modules", {"minutes": {"vocabulary": 15, "grammar": 15, "reading": 15, "cloze": 15, "translation": 15, "writing": 20}})
        self.assertEqual(mods["settings"]["modules"]["vocabulary"], 15)
        for block in mods["today"]["blocks"]:
            if block["type"] == "vocabulary":
                self.assertEqual(block["minutes"], 15)
            if block["type"] == "grammar":
                self.assertEqual(block["minutes"], 15)
        bad = self.client.post("/api/settings/modules", json={"minutes": {"grammar": 12}})
        self.assertEqual(bad.status_code, 400)
        self.assertIn("15", bad.get_json()["error"])

    def test_daily_limit_rebuild_preserves_custom_module_minutes(self):
        self.post("/api/diagnostic", {"answers": {}, "skipped": DOMAINS})
        self.post("/api/settings/modules", {"minutes": {"vocabulary": 15, "grammar": 15, "reading": 15, "cloze": 15, "translation": 15, "writing": 20}})
        result = self.post("/api/plan/rebuild", {"minutes": 50, "track": "auto"})
        self.assertEqual(result["profile"]["daily_minutes"], 50)
        learning = self.client.get("/api/settings/learning").get_json()
        self.assertEqual(learning["modules"]["grammar"], 15)
        self.assertEqual(learning["daily_minutes"], 50)

    def test_study_timer_keeps_block_and_kind_for_breakdown(self):
        self.post("/api/diagnostic", {"answers": {}, "skipped": DOMAINS})
        response = self.post("/api/time", {"seconds": 37, "block_id": "d1-b2", "kind": "vocabulary", "day_no": 1})
        self.assertEqual(response["block_id"], "d1-b2")
        stats = self.client.get("/api/progress").get_json()["stats"]
        self.assertGreaterEqual(stats["total_seconds"], 37)
        vocab = next(x for x in stats["by_kind"] if x["key"] == "vocabulary")
        self.assertGreaterEqual(vocab["seconds"], 37)
        self.assertIsNone(vocab["accuracy"])
        bad = self.client.post("/api/time", json={"seconds": 0, "kind": "vocabulary"})
        self.assertEqual(bad.status_code, 400)

    def test_ai_usage_is_real_local_accounting_without_fabricated_balance(self):
        body = self.client.get("/api/settings/ai").get_json()
        for key in ("usage", "balance", "ai"):
            self.assertIn(key, body)
        for key in ("calls", "total_tokens", "today", "by_purpose", "daily", "note"):
            self.assertIn(key, body["usage"])
        self.assertFalse(body["balance"]["available"])
        self.assertIn("reason", body["balance"])
        # The recorder consumes only usage reported by the provider response.
        with self.app.app_context():
            ai._record_usage({"prompt_tokens": 11, "completion_tokens": 7, "total_tokens": 18}, "翻译精评", {"model": "demo", "base_url": "https://example.invalid/v1"})
            summary = ai.usage_summary()
        self.assertEqual(summary["total_tokens"], 18)
        self.assertEqual(summary["by_purpose"][0]["label"], "翻译精评")
        self.assertEqual(summary["by_purpose"][0]["tokens"], 18)


if __name__ == "__main__":
    unittest.main()
