"""AI response compatibility tests; no network, real key, or learner data is used."""
from __future__ import annotations

import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from app import create_app
from companion import ai


class FakeResponse:
    def __init__(self, payload: dict):
        self.payload = payload

    def __enter__(self):
        return self

    def __exit__(self, *_args):
        return False

    def read(self, _limit: int) -> bytes:
        return json.dumps(self.payload, ensure_ascii=False).encode("utf-8")


def api_body(content: str, finish_reason: str = "stop", reasoning: str = "") -> dict:
    message = {"role": "assistant", "content": content}
    if reasoning:
        message["reasoning_content"] = reasoning
    return {"choices": [{"message": message, "finish_reason": finish_reason}]}


class AITests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.app = create_app({"TESTING": True, "DATABASE": str(Path(self.tmp.name) / "test.sqlite3")})
        self.env = patch.dict(os.environ, {
            ai.ENV_BASE: "https://api.example.invalid",
            ai.ENV_MODEL: "deepseek-v4-pro",
            ai.ENV_KEY: "unit-test-placeholder",
        })
        self.env.start()
        self.addCleanup(self.env.stop)

    def test_reasoning_model_test_connection_gets_enough_output_budget(self):
        # The same envelope that previously returned empty content with max_tokens=20.
        body = api_body("连接正常", reasoning="这是一段不会展示给用户的思考过程。")
        with patch("companion.ai.urllib.request.urlopen", return_value=FakeResponse(body)) as call:
            with self.app.app_context():
                result = ai.test_connection()
        sent = json.loads(call.call_args.args[0].data)
        self.assertEqual(result["reply"], "连接正常")
        self.assertEqual(sent["model"], "deepseek-v4-pro")
        self.assertGreaterEqual(sent["max_tokens"], 512)
        self.assertEqual(sent["temperature"], 0)
        self.assertFalse(sent["stream"])
        # The hidden reasoning is never returned as the tutor's final answer.
        self.assertNotIn("不会展示", result["reply"])

    def test_budget_spent_on_reasoning_is_explained_not_called_malformed_json(self):
        body = api_body("", finish_reason="length", reasoning="still thinking")
        with patch("companion.ai.urllib.request.urlopen", return_value=FakeResponse(body)):
            with self.app.app_context(), self.assertRaises(ai.AIError) as caught:
                ai.chat([{"role": "user", "content": "连接正常"}], max_tokens=20)
        self.assertIn("思考", str(caught.exception))
        self.assertIn("重试", str(caught.exception))
        self.assertNotIn("deepseek-flash", str(caught.exception))
        self.assertNotIn("格式不符合预期", str(caught.exception))
        self.assertNotIn("still thinking", str(caught.exception))

    def test_truncated_final_answer_is_not_treated_as_complete_json(self):
        body = api_body('{"explanation":"回答到一半', finish_reason="length", reasoning="brief thought")
        with patch("companion.ai.urllib.request.urlopen", return_value=FakeResponse(body)):
            with self.app.app_context(), self.assertRaises(ai.AIError) as caught:
                ai.chat([{"role": "user", "content": "请输出 JSON"}], max_tokens=500)
        self.assertIn("长度上限", str(caught.exception))
        self.assertIn("不完整", str(caught.exception))

    def test_normal_non_reasoning_reply_still_works(self):
        body = api_body('{"explanation":"讲解","exercises":[]}')
        with patch("companion.ai.urllib.request.urlopen", return_value=FakeResponse(body)):
            with self.app.app_context():
                parsed = ai.parse_json(ai.chat([{"role": "user", "content": "请输出 JSON"}]))
        self.assertEqual(parsed["explanation"], "讲解")

    def test_official_deepseek_feedback_disables_thinking_and_keeps_visible_answer(self):
        body = api_body("先肯定：你写出了完整句子。再把 go 改成 went。", reasoning="内部思考不应展示。")
        env = {ai.ENV_BASE: "https://api.deepseek.com", ai.ENV_MODEL: "deepseek-flash"}
        with patch.dict(os.environ, env), patch("companion.ai.urllib.request.urlopen", return_value=FakeResponse(body)) as call:
            with self.app.app_context():
                reply = ai.chat([{"role": "user", "content": "请点评这段英语"}], max_tokens=1800, purpose="translation_ai")
        sent = json.loads(call.call_args.args[0].data)
        self.assertEqual(sent["thinking"], {"type": "disabled"})
        self.assertEqual(sent["max_tokens"], 1800)
        self.assertIn("went", reply)
        self.assertNotIn("内部思考", reply)

    def test_non_official_service_does_not_receive_deepseek_only_field(self):
        body = api_body("讲解")
        with patch("companion.ai.urllib.request.urlopen", return_value=FakeResponse(body)) as call:
            with self.app.app_context():
                ai.chat([{"role": "user", "content": "你好"}])
        sent = json.loads(call.call_args.args[0].data)
        self.assertNotIn("thinking", sent)

    def test_explicit_reasoner_keeps_its_configured_thinking_mode(self):
        body = api_body("思考后的可见答案", reasoning="内部推理")
        env = {ai.ENV_BASE: "https://api.deepseek.com", ai.ENV_MODEL: "deepseek-reasoner"}
        with patch.dict(os.environ, env), patch("companion.ai.urllib.request.urlopen", return_value=FakeResponse(body)) as call:
            with self.app.app_context():
                reply = ai.chat([{"role": "user", "content": "你好"}], max_tokens=1800)
        sent = json.loads(call.call_args.args[0].data)
        self.assertNotIn("thinking", sent)
        self.assertEqual(reply, "思考后的可见答案")


if __name__ == "__main__":
    unittest.main(verbosity=2)
