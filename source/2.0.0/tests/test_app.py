"""叁拾英语离线回归测试：只用 Flask 测试客户端和临时数据库。"""
from __future__ import annotations

import tempfile
import unittest
from unittest.mock import patch
from pathlib import Path

from app import create_app
from companion import ai, content

ROOT = Path(__file__).resolve().parents[1]
DOMAINS = ["letters", "phonics", "vocabulary", "grammar", "reading"]


class AppTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.app = create_app({"TESTING": True, "DATABASE": str(Path(self.tmp.name) / "test.sqlite3")})
        self.client = self.app.test_client()

    def post(self, path, payload):
        response = self.client.post(path, json=payload)
        self.assertEqual(response.status_code, 200, response.get_data(as_text=True))
        return response.get_json()

    def test_fresh_start_then_zero_based_diagnosis(self):
        home = self.client.get("/api/home").get_json()
        self.assertIsNone(home["today"])
        self.assertIsNone(home["diagnostic"])

        # 全部“暂时不会/先跳过”：不把零基础当已会音标或语法，首日不塞满。
        result = self.post("/api/diagnostic", {"answers": {}, "skipped": DOMAINS})
        self.assertEqual(result["result"]["total"], 0)
        self.assertEqual(result["result"]["track_label"], "起步")
        self.assertTrue(all(d["status"] == "skipped" for d in result["result"]["domains"]))
        today = result["today"]
        self.assertEqual(len(today["blocks"]), 3)
        self.assertEqual({b["type"] for b in today["blocks"]}, {"review", "vocab", "grammar"})
        self.assertLessEqual(today["total_minutes"], 50)
        self.assertTrue(all(b["minutes"] in {10, 15, 20, 25} for b in today["blocks"]))
        index_page = self.client.get("/")
        self.assertEqual(index_page.status_code, 200)
        self.assertIn("叁拾英语", index_page.get_data(as_text=True))
        index_page.close()

        # 调低今日上限后，未分配的块不能被当成“今日未完成”，仍应可进入下一日。
        lowered = self.post("/api/plan/today-target", {"minutes": 30})
        self.assertLess(lowered["today"]["total_minutes"], today["total_minutes"])
        self.assertEqual(len(lowered["today"]["blocks"]), 2)
        first = self.post("/api/block/complete", {"day_no": 1, "block_id": today["blocks"][0]["id"], "done": True})
        self.assertEqual(first["today"]["day_no"], 1)
        second = self.post("/api/block/complete", {"day_no": 1, "block_id": today["blocks"][1]["id"], "done": True})
        # 今日上限只分配了前两块；两块都完成后即可进入下一日，未分配块不挡住进度。
        self.assertEqual(second["today"]["day_no"], 2)

    def test_lessons_hide_answers_until_attempt(self):
        grammar = self.client.get("/api/grammar/g01").get_json()["lesson"]
        for exercise in grammar["exercises"]:
            self.assertNotIn("answer", exercise)
            self.assertNotIn("explanation", exercise)
            self.assertNotIn("accepted", exercise)

        reading = self.client.get("/api/reading/r1").get_json()["item"]
        for question in reading["questions"]:
            self.assertEqual(set(question), {"prompt", "options"})
        cloze = self.client.get("/api/cloze/c1").get_json()["item"]
        for blank in cloze["blanks"]:
            self.assertEqual(set(blank), {"number", "options"})

    def test_vocabulary_error_includes_explanation_and_near_transfer(self):
        wrong = self.post("/api/vocab/check", {"word_id": "day", "mode": "spell", "answer": "wrogn"})
        self.assertFalse(wrong["correct"])
        self.assertEqual(wrong["expected"], "day")
        self.assertIn("____", wrong["near_transfer"])
        self.assertIn("every ____", wrong["near_transfer"])
        self.assertIn("every", wrong["example"])
        right = self.post("/api/vocab/check", {"word_id": "day", "mode": "spell", "answer": wrong["expected"]})
        self.assertTrue(right["correct"])
        self.assertIsNone(right["near_transfer"])

    def test_grammar_error_includes_reason_and_next_similar_task(self):
        response = self.post("/api/grammar/g01/answer", {"exercise_index": 0, "answer": 0})
        self.assertFalse(response["correct"])
        self.assertEqual(response["expected"], "is")
        self.assertIn("is", response["explanation"])
        self.assertTrue(response["near_transfer"])
        self.assertIn("练习", response["near_transfer"])

    def test_reading_error_returns_evidence_and_followup(self):
        response = self.post("/api/reading/r1/answer", {"question_index": 0, "answer": 1})
        self.assertFalse(response["correct"])
        self.assertIn("get up at six", response["evidence"])
        self.assertIn("第 2 题", response["near_transfer"])
        self.assertIn("How does Li Hua go to work?", response["near_transfer"])

    def test_cloze_error_returns_per_blank_feedback_and_followup(self):
        response = self.post("/api/cloze/c1/check", {"answers": [0, 1, 1, 0]})
        self.assertFalse(response["all_correct"])
        self.assertEqual(response["total"], 4)
        self.assertTrue(all({"correct", "expected", "explanation", "clue"} <= set(x) for x in response["results"]))
        self.assertIn("第 3 空", response["near_transfer"])
        self.assertTrue(any(x["correct"] for x in response["results"]))

    def test_translation_error_gives_covered_points_reference_and_target(self):
        response = self.post("/api/translate/check", {"id": "t01", "answer": "hello"})
        self.assertFalse(response["correct"])
        self.assertIn("reference", response)
        self.assertIn("explanation", response)
        self.assertEqual(response["near_transfer_id"], "t02")
        self.assertIn("t02", response["near_transfer"] + response["near_transfer_id"])

    def test_writing_error_praises_first_then_specific_near_task(self):
        text = "i get up at six. i like read book."
        response = self.post("/api/writing/check", {"prompt_id": "w1", "content": text})
        feedback = response["feedback"]
        self.assertTrue(feedback["strengths"])
        self.assertTrue(feedback["issues"])
        self.assertTrue(feedback["revised_text"])
        self.assertIn("另写两句", feedback["next_step"])
        self.assertIsNone(response["ai"])
        self.assertEqual(feedback["source"], "local")

    def test_reading_analysis_uses_curated_structure_or_model_fallback(self):
        local = self.post("/api/reading/r1/analyze", {"sentence_index": 0})
        self.assertTrue(local["matched"])
        self.assertEqual(local["analysis"]["source"], "local")
        self.assertIn("I（主语）", local["analysis"]["structure"])
        self.assertIn("have breakfast", local["analysis"]["grammar_note"])

        reply = {
            "structure": "After work（时间状语）＋ I（主语）＋ read（谓语）＋ for twenty minutes（时间状语）",
            "grammar_note": "for 后接一段时间，表示动作持续多久。",
            "translation": "下班后，我读二十分钟书。",
            "chunks": [
                {"text": "After work", "role": "时间状语", "meaning": "下班后"},
                {"text": "I", "role": "主语", "meaning": "我"},
            ],
            "tip": "twenty minutes 是复数。",
        }
        with patch("companion.ai.chat", return_value=__import__("json").dumps(reply, ensure_ascii=False)):
            expanded = self.post("/api/reading/r1/analyze", {"sentence_index": 2})
        self.assertTrue(expanded["ai"])
        self.assertEqual(expanded["analysis"]["source"], "ai")
        self.assertEqual([x["role"] for x in expanded["analysis"]["chunks"]], ["时间状语", "主语"])
        self.assertTrue(expanded["analysis"]["coverage_complete"])

        with patch("companion.ai.chat", side_effect=ai.AIError("模拟网络超时")):
            fallback = self.post("/api/reading/r1/analyze", {"sentence_index": 2})
        self.assertTrue(fallback["needs_ai"])
        self.assertFalse(fallback["ai_available"])
        self.assertEqual(fallback["analysis"]["source"], "local_reference")
        self.assertFalse(fallback["analysis"]["coverage_complete"])
        self.assertIn("模拟网络超时", fallback["notice"])

        with patch("companion.ai.chat", side_effect=ai.AIError("模拟网络超时")):
            forced = self.post("/api/reading/r1/analyze", {"sentence_index": 0, "ai": True})
        self.assertEqual(forced["analysis"]["source"], "local_reference")

    def test_offline_writing_rules_catch_agreement_and_spacing(self):
        text = "I getup at six every morning. I has a book."
        response = self.post("/api/writing/check", {"prompt_id": "w1", "content": text})
        feedback = response["feedback"]
        originals = [issue["original"] for issue in feedback["issues"]]
        messages = " ".join(issue["message"] for issue in feedback["issues"])
        self.assertIn("getup", originals)
        self.assertIn("I has", originals)
        self.assertIn("get up", feedback["revised_text"])
        self.assertIn("I have a book", feedback["revised_text"])
        self.assertIn("动词原形", messages)
        self.assertNotIn("I 是复数", messages)
        self.assertTrue(feedback["offline_rules"]["offline"])
        self.assertGreaterEqual(feedback["offline_rules"]["count"], 18)

    def test_adaptive_normal_first_day_does_not_pad_before_evidence(self):
        result = self.post("/api/diagnostic", {"answers": {}, "skipped": DOMAINS})
        self.assertEqual(result["today"]["adaptive"]["level"], "normal")
        self.assertEqual(result["today"]["extra_minutes"], 0)
        self.assertEqual(len(result["today"]["blocks"]), 3)

    def test_adaptive_fast_adds_optional_blocks_within_daily_cap(self):
        bank = content.load("diagnostic")
        answers = {}
        for domain in bank["domains"]:
            for question in domain["questions"]:
                answers[question["id"]] = question["answer"] if question["type"] == "choice" else question["accept"][0]
        result = self.post("/api/diagnostic", {"answers": answers, "skipped": []})
        today = result["today"]
        self.assertEqual(today["adaptive"]["level"], "normal")
        required_ids = [b["id"] for b in today["blocks"]]
        self.assertGreaterEqual(len(required_ids), 3)
        with self.app.app_context():
            from companion import db
            conn = db.get_db()
            now = db.now()
            for block in today["blocks"]:
                conn.execute("INSERT INTO study_time(day_no,block_id,kind,seconds,created_at) VALUES (1,?,?,60,?)", (block["id"], block["type"], now))
            for i in range(12):
                conn.execute("INSERT INTO attempts(kind,ref_id,correct,total,day_no,block_id,created_at) VALUES ('grammar',?,1,1,1,?,?)", (f"speed#{i}", required_ids[-1], now))
            conn.commit()
        for block_id in required_ids[:-1]:
            done = self.post("/api/block/complete", {"day_no": 1, "block_id": block_id, "done": True})
            self.assertIsNone(done["evaluation"], "mid-day completion must not change today's checklist")
        final = self.post("/api/block/complete", {"day_no": 1, "block_id": required_ids[-1], "done": True})
        self.assertEqual(final["evaluation"]["decision"]["code"], "stretch")
        tomorrow = final["today"]
        self.assertEqual(tomorrow["day_no"], 2)
        self.assertEqual(tomorrow["adaptive"]["level"], "fast")
        self.assertGreater(tomorrow["extra_minutes"], 0)
        self.assertLessEqual(tomorrow["base_minutes"], tomorrow["target_minutes"])
        self.assertEqual(tomorrow["base_minutes"] + tomorrow["extra_minutes"], tomorrow["total_minutes"] + tomorrow["extra_minutes"])
        self.assertEqual(len(tomorrow["optional_blocks"]), 1)
        self.assertTrue(all(b.get("optional") for b in tomorrow["optional_blocks"]))

    def test_adaptive_slow_reduces_workload_and_skips_enrichment(self):
        bank = content.load("diagnostic")
        answers = {}
        for domain in bank["domains"]:
            for question in domain["questions"]:
                answers[question["id"]] = question["answer"] if question["type"] == "choice" else question["accept"][0]
        result = self.post("/api/diagnostic", {"answers": answers, "skipped": []})
        self.assertEqual(result["today"]["adaptive"]["level"], "normal")
        self.assertGreater(result["today"]["total_minutes"], 50)
        original = result["today"]
        with self.app.app_context():
            from companion import db
            conn = db.get_db(); now = db.now()
            for i in range(8):
                conn.execute("INSERT INTO attempts(kind,ref_id,correct,total,day_no,block_id,created_at) VALUES ('grammar',?,0,1,1,?,?)", (f"wrong#{i}", original["blocks"][-1]["id"], now))
            conn.commit()
        still_today = self.client.get("/api/home").get_json()["today"]
        self.assertEqual([b["id"] for b in still_today["blocks"]], [b["id"] for b in original["blocks"]])
        self.assertEqual(still_today["adaptive"]["level"], "normal")
        self.assertEqual(still_today["extra_minutes"], 0)
        for block in original["blocks"][:-1]:
            self.post("/api/block/complete", {"day_no": 1, "block_id": block["id"], "done": True})
        final = self.post("/api/block/complete", {"day_no": 1, "block_id": original["blocks"][-1]["id"], "done": True})
        self.assertEqual(final["evaluation"]["decision"]["code"], "support")
        tomorrow = final["today"]
        self.assertEqual(tomorrow["day_no"], 2)
        self.assertEqual(tomorrow["adaptive"]["level"], "normal")
        self.assertEqual(tomorrow["adaptive"]["label"], "慢一点，先把错的弄懂")
        self.assertEqual(tomorrow["extra_minutes"], 0)
        self.assertLessEqual(tomorrow["total_minutes"], 115)
        self.assertEqual(tomorrow["word_plan"].get("review_share"), 0.6)

    def test_mistakes_are_answerable_inline_and_scheduling_updates(self):
        self.post("/api/diagnostic", {"answers": {}, "skipped": DOMAINS})
        wrong = self.post("/api/grammar/g03/answer", {"exercise_index": 1, "answer": "is"})
        self.assertFalse(wrong["correct"])
        mistakes = self.client.get("/api/mistakes").get_json()["items"]
        self.assertEqual(len(mistakes), 1)
        item = mistakes[0]
        self.assertEqual(item["retry"]["input"], "text")
        self.assertIn("The shop", item["retry"]["prompt"])
        self.assertIn("词形", item["retry"]["placeholder"])
        correct_answer = content.grammar_by_id()["g03"]["exercises"][1]["accepted"][0]
        retried = self.post(f"/api/mistakes/{item['id']}/check", {"answer": correct_answer})
        self.assertTrue(retried["correct"])
        self.assertEqual(retried["review_count"], 1)
        self.assertFalse(retried["resolved"])
        again = self.post(f"/api/mistakes/{item['id']}/check", {"answer": correct_answer})
        self.assertTrue(again["correct"])
        self.assertEqual(again["review_count"], 2)
        self.assertTrue(again["resolved"])
        self.assertEqual(self.client.get("/api/mistakes").get_json()["items"], [])


if __name__ == "__main__":
    unittest.main(verbosity=2)
