"""Automatic, zero-token connection checks. No real network or key is used."""
from __future__ import annotations

import os
import tempfile
import unittest
import urllib.error
from pathlib import Path
from unittest.mock import patch

from app import create_app
from companion import ai


class ModelsResponse:
    status = 200

    def __enter__(self):
        return self

    def __exit__(self, *_args):
        return False


class LiveConnectionTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.env = patch.dict(os.environ, {
            ai.ENV_BASE: "https://api.example.invalid/v1",
            ai.ENV_MODEL: "deepseek-flash",
            ai.ENV_KEY: "unit-test-placeholder",
        })
        self.env.start()
        self.addCleanup(self.env.stop)
        ai._LIVE_PROBE_CACHE.update(fingerprint=None, at=0.0, connection=None)
        self.app = create_app({"TESTING": True, "DATABASE": str(Path(self.tmp.name) / "test.sqlite3")})
        self.client = self.app.test_client()

    def test_settings_get_auto_connects_without_chat_or_manual_test(self):
        with patch("companion.ai.urllib.request.urlopen", return_value=ModelsResponse()) as call:
            first = self.client.get("/api/settings/ai").get_json()
            again = self.client.get("/api/settings/ai").get_json()
            topbar = self.client.get("/api/settings/ai/live").get_json()
        self.assertEqual(first["ai"]["connection"]["status"], "connected")
        self.assertIn("自动检查", first["ai"]["connection"]["message"])
        self.assertEqual(again["ai"]["connection"]["status"], "connected")
        self.assertEqual(topbar["connection"]["status"], "connected")
        self.assertEqual(topbar["model"], "deepseek-flash")
        self.assertNotIn("api_key", topbar)
        self.assertEqual(call.call_count, 1)  # second view uses the short-lived probe cache
        self.assertTrue(call.call_args.args[0].full_url.endswith("/v1/models"))
        self.assertEqual(first["usage"]["calls"], 0)
        self.assertEqual(first["usage"]["today"]["total_tokens"], 0)
        # Credentials never leak into the status payload.
        self.assertNotIn("unit-test-placeholder", str(first))

    def test_rejected_key_is_shown_and_refresh_reprobes(self):
        error = urllib.error.HTTPError("https://api.example.invalid/v1/models", 401, "Unauthorized", {}, None)
        with patch("companion.ai.urllib.request.urlopen", side_effect=error) as call:
            first = self.client.get("/api/settings/ai").get_json()
            refreshed = self.client.get("/api/settings/ai?refresh=1").get_json()
        self.assertEqual(first["ai"]["connection"]["status"], "failed")
        self.assertIn("密钥被服务拒绝", first["ai"]["connection"]["message"])
        self.assertEqual(refreshed["ai"]["connection"]["status"], "failed")
        self.assertEqual(call.call_count, 2)


if __name__ == "__main__":
    unittest.main()
