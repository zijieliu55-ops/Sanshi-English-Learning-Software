"""Growth workspace: goals, speaking archive, writing revisions, evidence and check gating."""
from __future__ import annotations

import io
import json
import sqlite3
import tempfile
import unittest
from contextlib import closing
from datetime import date, timedelta
from pathlib import Path
from unittest.mock import patch

from app import create_app
from companion import ai

DOMAINS = ["letters", "phonics", "vocabulary", "grammar", "reading"]


class GrowthTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.db_path = Path(self.tmp.name) / "growth.sqlite3"
        self.app = create_app({"TESTING": True, "DATABASE": str(self.db_path)})
        self.client = self.app.test_client()
        response = self.client.post("/api/diagnostic", json={"answers": {}, "skipped": DOMAINS})
        self.assertEqual(response.status_code, 200)

    def goal_payload(self, **extra):
        return {"goal_type": "cet4", "title": "十二个月准备四级", "description": "先补基础，每周留出加班后的恢复时间。", "target_date": (date.today() + timedelta(days=60)).isoformat(), "exam_date": (date.today() + timedelta(days=365)).isoformat(), "target_score": "425", "daily_minutes": 50, "current_level": "零基础，尚未掌握音标", "use_ai": True, **extra}

    def test_goals_local_proposal_save_toggle_archive_and_ai_fallback(self):
        with patch.object(ai, "config", return_value={"configured": False}):
            r = self.client.post("/api/growth/goals/propose", json=self.goal_payload())
        self.assertEqual(r.status_code, 200)
        p = r.get_json()["proposal"]
        self.assertEqual(p["source"], "local")
        self.assertGreaterEqual(len(p["milestones"]), 4)
        self.assertEqual(p["estimate"]["level"], "需要分阶段")
        self.assertIn("不是成绩预测", p["estimate"]["disclaimer"])

        g = self.goal_payload(milestones=p["milestones"], rationale=p["rationale"])
        r = self.client.post("/api/growth/goals", json=g)
        self.assertEqual(r.status_code, 200)
        goal = r.get_json()["goal"]
        self.assertEqual(goal["status"], "active")
        self.assertGreaterEqual(len(goal["milestones"]), 4)
        # Saving the goal alone must not silently rewrite today's plan.
        self.assertEqual(self.client.get("/api/today").get_json()["today"]["total_minutes"], 50)

        r = self.client.post(f"/api/growth/goals/{goal['id']}/milestones/0", json={"done": True})
        self.assertTrue(r.get_json()["goal"]["milestones"][0]["done"])
        self.assertEqual(self.client.post("/api/growth/goals/9999/archive").status_code, 200)

        with patch.object(ai, "config", return_value={"configured": True}), patch.object(ai, "chat", side_effect=RuntimeError("network down")):
            r = self.client.post("/api/growth/goals/propose", json=self.goal_payload())
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.get_json()["proposal"]["source"], "local")
        self.assertIn("已保留本地", r.get_json()["proposal"]["ai_note"])

        second = self.client.post("/api/growth/goals", json=g).get_json()["goal"]
        self.client.post(f"/api/growth/goals/{second['id']}/archive", json={})
        listing = self.client.get("/api/growth/goals").get_json()
        self.assertIsNone(listing["active"])
        self.assertEqual(len(listing["history"]), 2)
        self.assertEqual(listing["history"][0]["status"], "archived")

    def test_two_goals_never_both_active_after_save(self):
        g = self.goal_payload()
        first = self.client.post("/api/growth/goals", json=g).get_json()["goal"]
        second = self.client.post("/api/growth/goals", json=g).get_json()["goal"]
        listing = self.client.get("/api/growth/goals").get_json()
        self.assertEqual(listing["active"]["id"], second["id"])
        self.assertNotEqual(first["id"], second["id"])
        self.assertTrue(any(h["id"] == first["id"] for h in listing["history"]))

    def test_goal_countdown_marks_expiry_without_claiming_achievement(self):
        """A passed date is only a time fact; it must never silently equal mastery."""
        g = self.goal_payload(milestones=[{"title": "完成阶段检查", "done": False}])
        goal = self.client.post("/api/growth/goals", json=g).get_json()["goal"]
        yesterday = (date.today() - timedelta(days=1)).isoformat()
        with closing(sqlite3.connect(self.db_path)) as conn:
            conn.execute("UPDATE growth_goals SET target_date = ? WHERE id = ?", (yesterday, goal["id"]))
            conn.commit()
        saved = self.client.get("/api/growth/goals").get_json()["active"]
        self.assertLess(saved["days_left"], 0)
        self.assertEqual(saved["status"], "active")
        self.assertFalse(saved["milestones"][0]["done"])
        # The daily route remains usable after a missed personal date.
        self.assertEqual(self.client.get("/api/today").status_code, 200)

    def test_goal_plan_preview_confirmation_and_apply_preserve_finished_days(self):
        goal = self.client.post("/api/growth/goals", json=self.goal_payload(daily_minutes=70)).get_json()["goal"]
        with closing(sqlite3.connect(self.db_path)) as conn:
            conn.execute("UPDATE plan_days SET blocks_json = json_set(blocks_json, '$[0].done', json('true')) WHERE day_no = 1")
            conn.commit()
        before = self.client.get("/api/plan").get_json()["days"]
        preview = self.client.post(f"/api/growth/goals/{goal['id']}/plan-preview").get_json()["preview"]
        self.assertEqual(preview["new_track"], 2)
        self.assertIn("90 天内", preview["pace_reason"])
        self.assertEqual(preview["minutes"], 70)
        self.assertEqual(preview["saved_through_day"], 1)
        self.assertEqual(len(preview["new_days"]), 59)
        # No write before explicit confirmation, stale goal version is rejected.
        self.assertEqual(self.client.get("/api/plan").get_json()["days"], before)
        stale = self.client.post(f"/api/growth/goals/{goal['id']}/plan-apply",
                                 json={"confirm": True, "goal_updated_at": "stale"})
        self.assertEqual(stale.status_code, 409)
        self.assertEqual(self.client.get("/api/plan").get_json()["days"], before)
        applied = self.client.post(f"/api/growth/goals/{goal['id']}/plan-apply",
                                   json={"confirm": True, "goal_updated_at": preview["goal_updated_at"]})
        self.assertEqual(applied.status_code, 200)
        after = self.client.get("/api/plan").get_json()["days"]
        self.assertEqual(after[0]["blocks"][0].get("done"), True)
        self.assertEqual(len(after), 60)
        # Saving the goal already generated its tailored plan; preview/apply now
        # confirms the same goal-derived blueprint rather than a generic track.
        self.assertEqual(after[1]["goal_type"], "cet4")
        self.assertEqual(after[1]["phase_name"], "高频基础与句子骨架")
        self.assertEqual(after[1]["target_minutes"], 70)
        self.assertEqual(self.client.get("/api/progress").get_json()["profile"]["daily_minutes"], 70)

    def test_far_exam_goal_keeps_cet4_second_track(self):
        g = self.goal_payload(target_date=(date.today() + timedelta(days=180)).isoformat(),
                              exam_date=(date.today() + timedelta(days=365)).isoformat())
        goal = self.client.post("/api/growth/goals", json=g).get_json()["goal"]
        preview = self.client.post(f"/api/growth/goals/{goal['id']}/plan-preview").get_json()["preview"]
        self.assertEqual(preview["new_track"], 1)
        self.assertIn("按目标类型", preview["pace_reason"])

    def test_speaking_chunks_are_appended_preserved_and_feedback_is_honest(self):
        token = "a1b2c3d4e5f6a7b8c9d0e1f2"
        base = {"token": token, "mime_type": "audio/webm", "duration": "6.5", "task_key": "greet", "prompt": "Hello. I am a student.", "stage": "repeat"}
        with patch.object(ai, "config", return_value={"configured": False}):
            r = self.client.post("/api/growth/speaking/record", data={**base, "audio": (io.BytesIO(b"\x1aE\xdf\xa3" + b"one" * 40), "a.webm")}, content_type="multipart/form-data")
            self.assertEqual(r.status_code, 200)
            aid, state = r.get_json()["attempt"]["id"], r.get_json()["attempt"]["status"]
            self.assertEqual(state, "recording")
            r = self.client.post("/api/growth/speaking/record", data={**base, "final": "true", "audio": (io.BytesIO(b"two" * 40), "b.webm")}, content_type="multipart/form-data")
            a = r.get_json()["attempt"]
            self.assertEqual(a["id"], aid)
            self.assertEqual(a["status"], "recorded")
            audio = self.client.get(a["audio_url"])
            self.assertEqual(audio.status_code, 200)
            self.assertEqual(len(audio.data), 4 + 120 + 120)
            self.assertEqual(audio.data[:4], b"\x1aE\xdf\xa3")
            audio.close()

            r = self.client.post(f"/api/growth/speaking/{aid}/feedback", json={"transcript": ""})
            self.assertEqual(r.status_code, 400)
            r = self.client.post(f"/api/growth/speaking/{aid}/feedback", json={"transcript": "Hello. I am a student."})
            self.assertEqual(r.status_code, 200)
            fb = r.get_json()["feedback"]
            self.assertEqual(fb["source"], "local")
            self.assertIn("不评价真实发音", fb["disclaimer"])
            self.assertTrue(fb["strengths"])
            self.assertEqual(r.get_json()["attempt"]["status"], "evaluated")

        self.assertEqual(self.client.get("/api/growth/speaking/audio/../../secret").status_code, 404)
        tasks = self.client.get("/api/growth/speaking/tasks").get_json()
        self.assertEqual(len(tasks["tasks"]), 5)
        self.assertEqual(len(tasks["scenarios"]), 4)

    def test_roleplay_has_four_turns_and_local_coach(self):
        start = self.client.post("/api/growth/roleplay/start", json={"scenario": "cafe"}).get_json()
        sid = start["session"]["id"]
        self.assertEqual(start["session"]["status"], "active")
        last = None
        for i, reply in enumerate(["I'd like a coffee, please.", "A small one, please.", "To go, please.", "How much is it?"]):
            r = self.client.post(f"/api/growth/roleplay/{sid}/turn", json={"text": reply})
            self.assertEqual(r.status_code, 200)
            last = r.get_json()
            self.assertTrue(last["coach"]["tip"])
            self.assertEqual(last["completed"], i == 3)
        self.assertEqual(len(last["session"]["turns"]), 9)
        self.assertEqual(self.client.post(f"/api/growth/roleplay/{sid}/turn", json={"text": "again"}).status_code, 400)
        fb = self.client.post(f"/api/growth/roleplay/{sid}/end").get_json()["feedback"]
        self.assertEqual(fb["turns"], 4)
        self.assertEqual(fb["issues"], [])

    def test_roleplay_uses_configured_ai_and_falls_back_safely(self):
        start = self.client.post("/api/growth/roleplay/start", json={"scenario": "greet"}).get_json()
        sid = start["session"]["id"]
        model_reply = json.dumps({"reply": "Nice to meet you too! What do you do?", "tip": "接着问问对方做什么工作。", "example": "I am a student. What do you do?", "completed": False})
        with patch.object(ai, "config", return_value={"configured": True}), patch.object(ai, "chat", return_value=model_reply) as chat:
            r = self.client.post(f"/api/growth/roleplay/{sid}/turn", json={"text": "Nice to meet you. I am Li Ming."})
            data = r.get_json()
            self.assertEqual(data["coach"]["source"], "ai")
            self.assertEqual(data["coach"]["tip"], "接着问问对方做什么工作。")
            self.assertEqual(data["session"]["turns"][-1]["text"], "Nice to meet you too! What do you do?")
            self.assertEqual(data["session"]["turns"][-1]["source"], "ai")
            self.assertIn("口语角色扮演", chat.call_args.kwargs["purpose"])
            self.assertFalse(data["completed"])
        with patch.object(ai, "config", return_value={"configured": True}), patch.object(ai, "chat", side_effect=RuntimeError("offline")):
            fallback = self.client.post(f"/api/growth/roleplay/{sid}/turn", json={"text": "I am a student."}).get_json()
            self.assertEqual(fallback["coach"]["source"], "local")
            self.assertIn("已改用本地对话", fallback["coach"]["fallback_note"])
            self.assertTrue(fallback["session"]["turns"][-1]["source"] == "local")

    def test_writing_keeps_versions_requires_revision_and_gives_feedback_first(self):
        with patch.object(ai, "config", return_value={"configured": False}):
            p = self.client.post("/api/growth/writing/projects", json={"template": "note"}).get_json()["project"]
            self.assertEqual(self.client.post(f"/api/growth/writing/projects/{p['id']}/final", json={}).status_code, 400)
            first = "Yesterday i go to library. I read a books."
            r = self.client.post(f"/api/growth/writing/projects/{p['id']}/draft", json={"content": first})
            self.assertEqual(r.status_code, 200)
            fb = self.client.post(f"/api/growth/writing/projects/{p['id']}/feedback", json={}).get_json()
            self.assertEqual(fb["feedback"]["source"], "local")
            self.assertTrue(fb["feedback"]["strengths"])
            self.assertTrue(fb["feedback"]["issues"])
            self.assertIn("disclaimer", fb["feedback"])
            self.assertEqual(fb["feedback"]["review_items"], 1)
            review = self.client.get("/api/mistakes?kind=writing").get_json()["items"]
            self.assertEqual(len(review), 1)
            self.assertEqual(review[0]["prompt"], "Yesterday i go")
            self.assertEqual(review[0]["retry"]["input"], "textarea")
            # Submitting the same feedback again refreshes the same pattern,
            # rather than flooding the review queue with duplicate rows.
            self.client.post(f"/api/growth/writing/projects/{p['id']}/feedback", json={})
            self.assertEqual(len(self.client.get("/api/mistakes?kind=writing").get_json()["items"]), 1)
            checked = self.client.post(f"/api/mistakes/{review[0]['id']}/check", json={"answer": "Yesterday I went"}).get_json()
            self.assertTrue(checked["correct"])
            self.assertGreater(checked["next_review"], review[0]["next_review"])
            second = "Yesterday I went to the library. I read a book."
            d = self.client.post(f"/api/growth/writing/projects/{p['id']}/draft", json={"content": second}).get_json()
            self.assertEqual(len(d["versions"]), 2)
            self.assertEqual(d["versions"][0]["content"], first)
            self.assertEqual(d["versions"][1]["version_no"], 2)
            self.assertIsNone(d["versions"][1]["feedback"])
            self.assertIn("added_words", d["versions"][1]["changes"])
            r = self.client.post(f"/api/growth/writing/projects/{p['id']}/final", json={})
            self.assertEqual(r.status_code, 200)
            self.assertEqual(r.get_json()["project"]["status"], "final")
            self.assertEqual(len(self.client.get(f"/api/growth/writing/projects/{p['id']}").get_json()["versions"]), 2)

    def test_skill_map_separates_practising_from_evidenced_and_stays_manual_friendly(self):
        data = self.client.get("/api/growth/skills").get_json()
        self.assertEqual(len(data["stages"]), 8)
        self.assertTrue(all(x["status"] == "not_started" for x in data["stages"]))
        r = self.client.post("/api/growth/skills/writing", json={"status": "evidenced", "evidence": ["修改了两稿，保留了原有观点"]})
        self.assertEqual(r.status_code, 200)
        writing = next(x for x in r.get_json()["stages"] if x["key"] == "writing")
        self.assertEqual(writing["status"], "evidenced")
        self.assertEqual(writing["evidence"], ["修改了两稿，保留了原有观点"])
        self.assertEqual(self.client.post("/api/growth/skills/unknown", json={"status": "practising"}).status_code, 404)
        self.assertEqual(self.client.post("/api/growth/skills/reading", json={"status": "mastered"}).status_code, 400)

    def test_band_check_waits_fourteen_days_then_has_no_hints_and_explains_answers(self):
        home = self.client.get("/api/growth/band-check").get_json()
        self.assertFalse(home["available"])
        self.assertEqual(self.client.post("/api/growth/band-check/start", json={}).status_code, 400)
        old = (date.today() - timedelta(days=15)).isoformat() + "T08:00:00"
        with closing(sqlite3.connect(self.db_path)) as conn:
            conn.execute("UPDATE profile SET created_at=? WHERE id=1", (old,))
            conn.commit()
        home = self.client.get("/api/growth/band-check").get_json()
        self.assertTrue(home["available"])
        started = self.client.post("/api/growth/band-check/start", json={}).get_json()
        self.assertEqual(len(started["questions"]), 10)
        self.assertTrue(all("answer" not in x for x in started["questions"]))
        answers = {"q1": 0, "q2": 2, "q3": 3, "q4": 0, "q5": 1, "q6": 2, "q7": 1, "q8": 0, "q9": 1, "q10": 0}
        r = self.client.post(f"/api/growth/band-check/{started['id']}/submit", json={"answers": answers})
        result = r.get_json()["result"]
        self.assertEqual(result["correct"], 10)
        self.assertEqual(result["percent"], 100)
        self.assertTrue(all(x["explanation"] for x in result["details"]))
        self.assertIn("disclaimer", result)
        self.assertEqual(self.client.post(f"/api/growth/band-check/{started['id']}/submit", json={"answers": answers}).status_code, 400)
        self.assertEqual(self.client.get("/api/growth/band-check").get_json()["history"][0]["status"], "completed")


if __name__ == "__main__":
    unittest.main()
