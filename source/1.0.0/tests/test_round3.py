"""Regression tests for optional stretch work, review plans and floating AI Q&A."""
from __future__ import annotations

import json
import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from unittest.mock import patch

from app import create_app
from companion import ai, content

DOMAINS = ["letters", "phonics", "vocabulary", "grammar", "reading"]


class RoundThreeTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.db_path = Path(self.tmp.name) / "round3.sqlite3"
        self.app = create_app({"TESTING": True, "DATABASE": str(self.db_path)})
        self.client = self.app.test_client()
        response = self.client.post("/api/diagnostic", json={"answers": {}, "skipped": DOMAINS})
        self.assertEqual(response.status_code, 200)

    def sql(self, query, args=()):
        with closing(sqlite3.connect(self.db_path)) as conn:
            conn.row_factory = sqlite3.Row
            return [dict(row) for row in conn.execute(query, args).fetchall()]

    def test_floating_ai_requires_setup_and_forwards_only_bounded_history(self):
        with patch.object(ai, "config", return_value={"configured": False}):
            response = self.client.post("/api/ai/ask", json={"question": "be 动词是什么？"})
            self.assertEqual(response.status_code, 400)
            self.assertTrue(response.get_json()["needs_setup"])

        long_user = "问" * 1200
        history = [{"role": "user" if i % 2 == 0 else "assistant", "content": long_user} for i in range(7)]
        history += [{"role": "system", "content": "must not be forwarded"}, {"role": "user", "content": ""}]
        with patch.object(ai, "config", return_value={"configured": True}), patch.object(ai, "chat", return_value="“be”通常表示“是”。例：I am a student. 我是学生。") as chat:
            response = self.client.post("/api/ai/ask", json={"question": "be 动词是什么？", "context": "语法页", "history": history})
        self.assertEqual(response.status_code, 200)
        self.assertIn("I am a student", response.get_json()["reply"])
        messages = chat.call_args.args[0]
        self.assertEqual(messages[0]["role"], "system")
        self.assertIn("不编造", messages[0]["content"])
        self.assertEqual(messages[-1], {"role": "user", "content": "be 动词是什么？"})
        self.assertEqual(sum(1 for m in messages if m["role"] == "system"), 2)
        forwarded = messages[2:-1]
        self.assertLessEqual(len(forwarded), 4)
        self.assertTrue(all(m["role"] in {"user", "assistant"} for m in forwarded))
        self.assertTrue(all(len(m["content"]) <= 900 for m in forwarded))
        self.assertEqual(chat.call_args.kwargs["purpose"], "随手答疑")
        self.assertNotIn("must not be forwarded", json.dumps(messages, ensure_ascii=False))

    def test_optional_stretch_is_visible_but_never_counts_as_required(self):
        before = self.client.get("/api/today").get_json()["today"]
        self.assertEqual(before["optional_blocks"], [])
        meta = {"stretch": True}
        with closing(sqlite3.connect(self.db_path)) as conn:
            conn.execute("UPDATE plan_days SET meta_json=? WHERE day_no=1", (json.dumps(meta, ensure_ascii=False),))
            conn.commit()
        today = self.client.get("/api/today").get_json()["today"]
        self.assertEqual(len(today["optional_blocks"]), 1)
        optional = today["optional_blocks"][0]
        self.assertEqual(optional["id"], "d1-b91")
        self.assertTrue(optional["optional"])
        self.assertTrue(optional["title"].startswith("余力选做｜"))
        self.assertGreater(today["optional_minutes"], 0)
        self.assertEqual(today["total_minutes"], today["base_minutes"])
        stored = json.loads(self.sql("SELECT blocks_json FROM plan_days WHERE day_no=1")[0]["blocks_json"])
        self.assertEqual([b["id"] for b in today["blocks"]], [b["id"] for b in stored if not b.get("optional") and not b.get("adaptive")])
        self.assertNotIn(optional["id"], [b["id"] for b in today["blocks"]])

        # Finishing all core work still opens the next day, even with stretch left.
        for block in today["blocks"]:
            response = self.client.post("/api/block/complete", json={"day_no": 1, "block_id": block["id"], "done": True})
            self.assertEqual(response.status_code, 200)
        after = self.client.get("/api/today").get_json()["today"]
        self.assertEqual(after["day_no"], 2)

    def test_review_plan_rebuilds_frozen_vocab_for_review_and_survives_reload(self):
        initial = self.client.get("/api/today").get_json()["today"]
        vocab = next(b for b in initial["blocks"] if b["type"] == "vocab")
        total = int(vocab["word_count"])
        review_target = min(total - 1, max(3, total // 2))
        words = content.words_data()["words"][:review_target]
        with closing(sqlite3.connect(self.db_path)) as conn:
            for w in words:
                conn.execute("INSERT OR REPLACE INTO vocab_progress(word_id, wrong_count, next_review) VALUES(?,?,?)", (w["id"], 2, "2099-01-01"))
            row = conn.execute("SELECT meta_json FROM plan_days WHERE day_no=1").fetchone()
            meta = json.loads(row[0] or "{}")
            meta["word_plan"] = {"total": total, "review_target": review_target, "new_target": total - review_target, "review_share": 0.6}
            conn.execute("UPDATE plan_days SET meta_json=? WHERE day_no=1", (json.dumps(meta, ensure_ascii=False),))
            conn.commit()

        # First call replaces the earlier no-plan cached payload.
        first = self.client.get("/api/today").get_json()["today"]
        vocab = next(b for b in first["blocks"] if b["type"] == "vocab")
        self.assertEqual(vocab["word_count"], total)
        self.assertEqual(vocab["word_plan"]["review_target"], review_target)
        self.assertEqual(vocab["word_plan"]["new_target"], total - review_target)
        self.assertIsNotNone(vocab.get("ref"))
        served = self.client.get("/api/vocab/set/" + vocab["ref"]).get_json()["words"]
        self.assertEqual(len(served), total)
        self.assertTrue(set(w["id"] for w in words).issubset({w["id"] for w in served}))
        # Reload must reuse the same generated ref rather than rotate again.
        second = self.client.get("/api/today").get_json()["today"]
        self.assertEqual(next(b for b in second["blocks"] if b["type"] == "vocab")["ref"], vocab["ref"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
