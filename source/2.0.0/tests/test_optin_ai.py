"""Learning artefacts remain local until a separate, explicit AI submission."""
from __future__ import annotations

import json
import tempfile
import unittest
from datetime import date, timedelta
from pathlib import Path
from unittest.mock import patch

from app import create_app
from companion import ai

DOMAINS = ["letters", "phonics", "vocabulary", "grammar", "reading"]
WRITING_AI = {
    "overall": "你能写出真实的事情。",
    "strengths": ["用了一般过去时讲经历。"],
    "issues": [{"category": "语法", "original": "I go", "message": "过去的事情要用过去式。", "suggestion": "改为 I went。"}],
    "next_step": "把 go 改为 went 后再读一遍。",
    "example": "Yesterday I went to the library.",
}
SPEAKING_AI = {
    "overall": "转写基本清楚。",
    "strengths": ["主要内容写出来了。"],
    "issues": [{"point": "漏了冠词。", "suggestion": "可改为 I am a student。"}],
    "next_step": "再听一遍，只核对 a 和 the。",
}
ROLE_AI = {
    "overall": "你能完成回应。",
    "strengths": ["问候自然。"],
    "issues": [{"point": "时态可以更一致。", "original": "I am fine today.", "suggestion": "在问候场景中 I'm fine today 更自然。"}],
    "next_step": "把最后一句换成自己的信息再说一次。",
}


class OptInAIFeedbackTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.app = create_app({"TESTING": True, "DATABASE": str(Path(self.tmp.name) / "optin.sqlite3")})
        self.client = self.app.test_client()
        self.assertEqual(self.client.post("/api/diagnostic", json={"answers": {}, "skipped": DOMAINS}).status_code, 200)

    def writing_with_local_feedback(self):
        p = self.client.post("/api/growth/writing/projects", json={"template": "note"}).get_json()["project"]
        first = "Yesterday i go to library. I read a books."
        self.assertEqual(self.client.post(f"/api/growth/writing/projects/{p['id']}/draft", json={"content": first}).status_code, 200)
        # Even if a model is configured, the normal feedback button must stay offline.
        with patch.object(ai, "config", return_value={"configured": True}), patch.object(ai, "chat", side_effect=AssertionError("local feedback called AI")):
            fb = self.client.post(f"/api/growth/writing/projects/{p['id']}/feedback", json={})
        self.assertEqual(fb.status_code, 200)
        self.assertEqual(fb.get_json()["feedback"]["source"], "local")
        versions = self.client.get(f"/api/growth/writing/projects/{p['id']}").get_json()["versions"]
        return p, versions[-1]

    def test_writing_is_local_first_then_explicit_ai_and_cached(self):
        p, version = self.writing_with_local_feedback()
        path = f"/api/growth/writing/projects/{p['id']}/versions/{version['id']}/ai-feedback"
        with patch.object(ai, "config", return_value={"configured": True}), patch.object(ai, "chat", side_effect=AssertionError("no consent")):
            r = self.client.post(path, json={})
        self.assertEqual(r.status_code, 400)
        model_patcher = patch.object(ai, "config", return_value={"configured": True})
        chat_patcher = patch.object(ai, "chat", return_value=json.dumps(WRITING_AI, ensure_ascii=False))
        with model_patcher as _cfg, chat_patcher as chat:
            r = self.client.post(path, json={"confirm": True})
            self.assertEqual(r.status_code, 200)
            body = r.get_json()
            self.assertEqual(body["ai_review"]["source"], "ai")
            self.assertIn("考试分数", body["ai_review"]["disclaimer"])
            self.assertIn("写作 AI 深评", chat.call_args.kwargs["purpose"])
            self.assertEqual(chat.call_count, 1)
            again = self.client.post(path, json={"confirm": True}).get_json()
            self.assertTrue(again["cached"])
            self.assertEqual(chat.call_count, 1)
            detail = self.client.get(f"/api/growth/writing/projects/{p['id']}").get_json()
            self.assertEqual(detail["versions"][-1]["ai_review"]["strengths"], WRITING_AI["strengths"])
        self.assertEqual(detail["versions"][-1]["feedback"]["source"], "local")
        # A changed draft is a new local version; it cannot inherit the old AI review.
        revised = "Yesterday I went to the library. I read a book."
        new = self.client.post(f"/api/growth/writing/projects/{p['id']}/draft", json={"content": revised}).get_json()
        self.assertEqual(len(new["versions"]), 2)
        self.assertIsNone(new["versions"][-1]["ai_review"])

    def test_failed_ai_keeps_local_and_can_retry_without_automatic_calls(self):
        p, version = self.writing_with_local_feedback()
        path = f"/api/growth/writing/projects/{p['id']}/versions/{version['id']}/ai-feedback"
        with patch.object(ai, "config", return_value={"configured": True}), patch.object(ai, "chat", side_effect=RuntimeError("offline")) as chat:
            r = self.client.post(path, json={"confirm": True})
            self.assertEqual(r.status_code, 503)
            self.assertTrue(r.get_json()["local_saved"])
            self.assertEqual(chat.call_count, 1)
        current = self.client.get(f"/api/growth/writing/projects/{p['id']}").get_json()["versions"][-1]
        self.assertEqual(current["feedback"]["source"], "local")
        self.assertIsNone(current["ai_review"])
        with patch.object(ai, "config", return_value={"configured": False}):
            self.assertFalse(self.client.get(f"/api/growth/writing/projects/{p['id']}").get_json()["ai_configured"])
        with patch.object(ai, "config", return_value={"configured": True}), patch.object(ai, "chat", return_value=json.dumps(WRITING_AI)) as chat2:
            r = self.client.post(path, json={"confirm": True})
            self.assertEqual(r.status_code, 200)
            self.assertEqual(chat2.call_count, 1)
        with patch.object(ai, "config", return_value={"configured": True}), patch.object(ai, "chat", side_effect=AssertionError("must not auto resend")):
            listing = self.client.get(f"/api/growth/writing/projects/{p['id']}").get_json()
        self.assertIsNotNone(listing["versions"][-1]["ai_review"])

    def test_speaking_transcript_is_local_until_confirmed_and_never_claims_audio(self):
        r = self.client.post("/api/growth/speaking/record", data={"token": "a1b2c3d4e5f6a7b8c9d0e1f2", "task_key": "greet", "stage": "repeat", "prompt": "Hello. I am a student.", "mime_type": "audio/webm", "duration": "5"}, content_type="multipart/form-data")
        aid = r.get_json()["attempt"]["id"]
        with patch.object(ai, "config", return_value={"configured": True}), patch.object(ai, "chat", side_effect=AssertionError("local save called AI")):
            local = self.client.post(f"/api/growth/speaking/{aid}/feedback", json={"transcript": "Hello. I am student."})
        self.assertEqual(local.status_code, 200)
        self.assertEqual(local.get_json()["feedback"]["source"], "local")
        path = f"/api/growth/speaking/{aid}/ai-feedback"
        with patch.object(ai, "config", return_value={"configured": True}), patch.object(ai, "chat", side_effect=AssertionError("no consent")):
            self.assertEqual(self.client.post(path, json={}).status_code, 400)
        with patch.object(ai, "config", return_value={"configured": True}), patch.object(ai, "chat", return_value=json.dumps(SPEAKING_AI)) as chat:
            got = self.client.post(path, json={"confirm": True})
            self.assertEqual(got.status_code, 200)
            body = got.get_json()
            self.assertEqual(body["ai_review"]["source"], "ai")
            self.assertIn("没有听到音频", body["ai_review"]["disclaimer"])
            self.assertEqual(chat.call_count, 1)
            self.assertIn("口语转写 AI 批改", chat.call_args.kwargs["purpose"])
        tasks = self.client.get("/api/growth/speaking/tasks").get_json()
        attempts = [a for a in tasks["attempts"] if a["id"] == aid]
        self.assertEqual(attempts[0]["ai_review"]["overall"], SPEAKING_AI["overall"])
        self.assertEqual(attempts[0]["feedback"]["source"], "local")

    def test_roleplay_ai_review_is_optional_after_local_end_and_never_claims_voice(self):
        with patch.object(ai, "config", return_value={"configured": False}):
            sid = self.client.post("/api/growth/roleplay/start", json={"scenario": "greet"}).get_json()["session"]["id"]
            for reply in ["Nice to meet you, Alex.", "I am a student.", "I like reading.", "See you later."]:
                self.assertEqual(self.client.post(f"/api/growth/roleplay/{sid}/turn", json={"text": reply}).status_code, 200)
        ended = self.client.post(f"/api/growth/roleplay/{sid}/end").get_json()
        self.assertIsNone(ended["ai_review"])
        path = f"/api/growth/roleplay/{sid}/ai-review"
        with patch.object(ai, "config", return_value={"configured": True}), patch.object(ai, "chat", return_value=json.dumps(ROLE_AI, ensure_ascii=False)) as chat:
            self.assertEqual(self.client.post(path, json={}).status_code, 400)
            self.assertEqual(chat.call_count, 0)
            got = self.client.post(path, json={"confirm": True})
            self.assertEqual(got.status_code, 200)
            body = got.get_json()
            self.assertIn("没有听到你的声音", body["ai_review"]["disclaimer"])
            self.assertIn("口语角色扮演 AI 复盘", chat.call_args.kwargs["purpose"])
            self.assertEqual(chat.call_count, 1)
            self.assertTrue(self.client.post(path, json={"confirm": True}).get_json()["cached"])
            self.assertEqual(chat.call_count, 1)

    def test_band_expression_local_save_change_invalidates_and_ai_opt_in(self):
        old = (date.today() - timedelta(days=15)).isoformat() + "T08:00:00"
        with patch("companion.assessment._created_at") as created:
            # Keep the endpoint's due-date decision deterministic.
            from datetime import datetime
            created.return_value = datetime.fromisoformat(old)
            started = self.client.post("/api/growth/band-check/start", json={}).get_json()
        self.assertIn("id", started)
        aid = started["id"]
        answers = {q["id"]: 0 for q in started["questions"]}
        submitted = self.client.post(f"/api/growth/band-check/{aid}/submit", json={"answers": answers}).get_json()
        self.assertEqual(submitted["assessment_id"], aid)
        # Saving written or spoken-transcript expression is local only.
        with patch.object(ai, "config", return_value={"configured": True}), patch.object(ai, "chat", side_effect=AssertionError("local save called AI")):
            saved = self.client.post(f"/api/growth/band-check/{aid}/expression", json={"mode": "writing", "response": "Today I read a book. I want to practice English."})
        self.assertEqual(saved.status_code, 200)
        expr = saved.get_json()["expression"]
        self.assertEqual(expr["mode_label"], "写几句（短文表达）")
        self.assertGreaterEqual(expr["word_count"], 8)
        self.assertIsNone(expr["ai_review"])
        path = f"/api/growth/band-check/{aid}/expression/ai-feedback"
        with patch.object(ai, "config", return_value={"configured": True}), patch.object(ai, "chat", return_value=json.dumps(SPEAKING_AI, ensure_ascii=False)) as chat:
            self.assertEqual(self.client.post(path, json={}).status_code, 400)
            self.assertEqual(chat.call_count, 0)
            reviewed = self.client.post(path, json={"confirm": True})
            self.assertEqual(reviewed.status_code, 200)
            self.assertEqual(reviewed.get_json()["ai_review"]["source"], "ai")
            self.assertIn("阶段表达 AI 评估（短文）", chat.call_args.kwargs["purpose"])
            self.assertTrue(self.client.post(path, json={"confirm": True}).get_json()["cached"])
            self.assertEqual(chat.call_count, 1)
        history = self.client.get("/api/growth/band-check").get_json()["history"]
        self.assertEqual(history[0]["expression"]["ai_review"]["overall"], SPEAKING_AI["overall"])
        changed = self.client.post(f"/api/growth/band-check/{aid}/expression", json={"mode": "writing", "response": "Today I read a book. I will practice more."}).get_json()["expression"]
        self.assertIsNone(changed["ai_review"])
        self.assertTrue(changed["local_note"])


class FrontendOptInContractTests(unittest.TestCase):
    """Guard the visible two-step handshake for every growth AI surface."""

    @classmethod
    def setUpClass(cls):
        cls.js = (Path(__file__).resolve().parents[1] / "static" / "growth.js").read_text(encoding="utf-8")

    def test_all_four_surfaces_use_the_manual_review_entry(self):
        for kind in ("writing", "speaking", "roleplay", "band"):
            self.assertIn(f"aiEntryHTML('{kind}'", self.js)
        self.assertIn('data-kind="${esc(kind)}"', self.js)

    def test_first_click_only_opens_consent_and_second_click_sends(self):
        self.assertIn("G.aiPending = { kind: el.dataset.kind, id: el.dataset.id }", self.js)
        self.assertIn("data-g=\"ai-confirm\"", self.js)
        self.assertIn("只在你确认后才发送给 AI", self.js)
        self.assertIn("确认发送给 AI →", self.js)
        self.assertIn("data-g=\"ai-cancel\"", self.js)
        self.assertIn("aiBusy", self.js)

    def test_local_feedback_comes_before_the_optional_ai_entry(self):
        writing = self.js.index('id="write-feedback"')
        self.assertLess(writing, self.js.index('id="write-ai"'))
        self.assertLess(self.js.index("本地转写检查"), self.js.index("aiEntryHTML('speaking'"))
        self.assertLess(self.js.index("本地对话复盘"), self.js.index("aiEntryHTML('roleplay'"))
        self.assertIn("不会自动运行", self.js)

    def test_saved_band_expression_is_visible_in_history(self):
        self.assertIn("savedExpressionHTML", self.js)
        self.assertIn("查看那次保存的表达", self.js)
        self.assertIn("G.quizExpression = r.expression", self.js)
        self.assertIn("expr-response", self.js)


if __name__ == "__main__":
    unittest.main()
