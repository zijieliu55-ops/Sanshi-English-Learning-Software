"""The learning plan is driven by the active growth goal, in 60-day cycles."""
from __future__ import annotations
import json
import sqlite3
import tempfile
import unittest
from contextlib import closing
from datetime import date, timedelta
from pathlib import Path
from app import create_app

DOMAINS = ["letters", "phonics", "vocabulary", "grammar", "reading"]

class GoalDrivenPlanTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.addCleanup(self.tmp.cleanup)
        self.db_path = Path(self.tmp.name) / "plan.sqlite3"
        self.app = create_app({"TESTING": True, "DATABASE": str(self.db_path)})
        self.client = self.app.test_client()

    def diagnose(self):
        r = self.client.post("/api/diagnostic", json={"answers": {}, "skipped": DOMAINS}); self.assertEqual(r.status_code, 200)

    def goal(self, kind="postgraduate", title="六十天考研英语起步", **extra):
        return {"goal_type": kind, "title": title, "description": "先读懂长句和短篇，再逐步练四种题型。", "target_date": (date.today() + timedelta(days=60)).isoformat(), "daily_minutes": 70, **extra}

    def test_goal_save_automatically_builds_matched_60_day_cycle(self):
        self.diagnose(); before = self.client.get("/api/plan").get_json()
        self.assertEqual(before["plan_meta"], {}); self.assertEqual(len(before["days"]), 60)
        saved = self.client.post("/api/growth/goals", json=self.goal()).get_json()
        self.assertTrue(saved["plan_synced"]); self.assertTrue(saved["sync"]["applied"]); self.assertIn("自动", saved["message"])
        data = self.client.get("/api/plan").get_json(); days, meta = data["days"], data["plan_meta"]
        self.assertEqual(len(days), 60); self.assertEqual(meta["goal_id"], saved["goal"]["id"]); self.assertEqual(meta["goal_type"], "postgraduate")
        self.assertEqual(meta["cycle_days"], 60); self.assertEqual(meta["cycle_no"], 1); self.assertEqual(len(meta["phases"]), 4)
        self.assertEqual(meta["label"], "考研英语")
        self.assertEqual([p["days"] for p in meta["phases"]], ["1–15", "16–30", "31–45", "46–60"])
        self.assertTrue(all(d["goal_id"] == saved["goal"]["id"] and d["goal_type"] == "postgraduate" for d in days))
        self.assertIn("词句地基与长句拆解", days[0]["focus"])
        self.assertIn("今天的小节：", days[0]["focus"])
        self.assertIn("语法：", days[0]["focus"])
        self.assertNotEqual(days[0]["focus"], days[12]["focus"])
        self.assertIn("阅读证据与段落态度", days[20]["focus"])
        self.assertIn("迷你套题与错题回收", days[59]["focus"])
        # Content order differs from the generic plan, not just a renamed track.
        self.assertNotEqual([b["type"] for b in days[0]["blocks"]], [b["type"] for b in before["days"][0]["blocks"]])
        for day in days:
            self.assertLessEqual(sum(int(b["minutes"]) for b in day["blocks"]), day["target_minutes"], day["day_no"])
        self.assertEqual(self.client.get("/api/growth/goals").get_json()["active"]["plan_meta"]["goal_type"], "postgraduate")

    def test_different_goal_types_produce_different_real_curricula(self):
        self.diagnose()
        plans = {}
        for kind in ["foundation", "cet4", "postgraduate", "workplace", "travel"]:
            saved = self.client.post("/api/growth/goals", json=self.goal(kind, f"目标-{kind}")).get_json()
            days = self.client.get("/api/plan").get_json()["days"]
            plans[kind] = ([d["focus"] for d in days], [[b["type"] for b in d["blocks"]] for d in days])
        self.assertEqual(len({tuple(v[0]) for v in plans.values()}), 5)
        self.assertNotEqual(plans["travel"][1][45], plans["postgraduate"][1][45])
        self.assertIn("酒店、点餐与购物", plans["travel"][0][35])
        self.assertIn("邮件与即时消息", plans["workplace"][0][20])

    def test_goal_before_diagnosis_is_applied_after_diagnosis(self):
        saved = self.client.post("/api/growth/goals", json=self.goal("travel", "下月旅行")).get_json()
        self.assertFalse(saved["plan_synced"]); self.assertEqual(len(self.client.get("/api/plan").get_json()["days"]), 0)
        self.diagnose(); data = self.client.get("/api/plan").get_json()
        self.assertEqual(len(data["days"]), 60); self.assertEqual(data["plan_meta"]["goal_id"], saved["goal"]["id"]); self.assertEqual(data["plan_meta"]["label"], "旅行与日常交流")
        self.assertIn("问路与交通短句", data["days"][20]["focus"])

    def test_saving_new_goal_mid_cycle_keeps_completed_days_and_replans_rest(self):
        self.diagnose(); first = self.client.post("/api/growth/goals", json=self.goal("foundation", "先打基础")).get_json()["goal"]
        with closing(sqlite3.connect(self.db_path)) as conn:
            conn.execute("UPDATE plan_days SET blocks_json = json_set(blocks_json, '$[0].done', json('true')) WHERE day_no = 1"); conn.commit()
        before = self.client.get("/api/plan").get_json()["days"]
        saved = self.client.post("/api/growth/goals", json=self.goal("workplace", "工作邮件提升")).get_json()
        self.assertTrue(saved["plan_synced"]); self.assertEqual(saved["sync"]["start_day"], 2)
        after = self.client.get("/api/plan").get_json()
        self.assertEqual(len(after["days"]), 60); self.assertEqual(after["days"][0]["blocks"][0]["done"], True)
        self.assertEqual(after["days"][0]["focus"], before[0]["focus"]); self.assertEqual(after["days"][0]["goal_title"], "先打基础")
        self.assertEqual(after["days"][1]["goal_type"], "workplace"); self.assertIn("职场起步", after["days"][1]["focus"])
        self.assertEqual(after["plan_meta"]["goal_id"], saved["goal"]["id"]); self.assertEqual(after["plan_meta"]["start_day"], 2)

    def test_finished_cycle_opens_next_cycle_without_erasing_attempts(self):
        self.diagnose(); first = self.client.post("/api/growth/goals", json=self.goal("foundation", "第一个周期")).get_json()["goal"]
        # Simulate finishing all 60 days and doing one real recorded action.
        with closing(sqlite3.connect(self.db_path)) as conn:
            rows = conn.execute("SELECT day_no, blocks_json FROM plan_days ORDER BY day_no").fetchall()
            for no, raw in rows:
                blocks = json.loads(raw)
                for b in blocks: b["done"] = True
                conn.execute("UPDATE plan_days SET blocks_json = ? WHERE day_no = ?", (json.dumps(blocks, ensure_ascii=False), no))
            conn.commit()
        before_attempts = self.client.get("/api/progress").get_json()["stats"]["attempts"]
        self.client.post("/api/growth/goals/propose", json=self.goal("cet4", "第二个周期"))
        saved = self.client.post("/api/growth/goals", json=self.goal("cet4", "第二个周期")).get_json()
        self.assertTrue(saved["plan_synced"]); self.assertEqual(saved["sync"]["cycle_no"], 2); self.assertEqual(saved["sync"]["start_day"], 1)
        data = self.client.get("/api/plan").get_json(); self.assertEqual(len(data["days"]), 60); self.assertEqual(data["plan_meta"]["cycle_no"], 2); self.assertEqual(data["days"][0]["goal_type"], "cet4"); self.assertFalse(data["days"][0]["blocks"][0]["done"])
        self.assertEqual(self.client.get("/api/progress").get_json()["stats"]["attempts"], before_attempts)
        with closing(sqlite3.connect(self.db_path)) as conn:
            archived = conn.execute("SELECT goal_title, days_json FROM plan_cycles ORDER BY id DESC LIMIT 1").fetchone()
            self.assertIsNotNone(archived); self.assertEqual(archived[0], "第一个周期"); self.assertEqual(len(json.loads(archived[1])), 60)

    def test_home_repairs_legacy_goal_plan_and_shows_goal_daily_budget(self):
        self.diagnose()
        saved = self.client.post("/api/growth/goals", json=self.goal("postgraduate", "十个月考研", daily_minutes=90)).get_json()
        # Simulate a plan written by the old release: generic 115-minute plan,
        # no schema/budget in metadata. The first /api/home must migrate it.
        with closing(sqlite3.connect(self.db_path)) as conn:
            old_meta = json.loads(conn.execute("SELECT value FROM settings WHERE key='plan_meta'").fetchone()[0])
            old_meta.pop("schema"); old_meta.pop("daily_minutes")
            conn.execute("UPDATE settings SET value=? WHERE key='plan_meta'", (json.dumps(old_meta, ensure_ascii=False),))
            for r in conn.execute("SELECT blocks_json FROM plan_days ORDER BY day_no").fetchall():
                bs = json.loads(r[0])
                for b in bs:
                    for k in ("goal_id", "goal_type", "goal_title", "phase_no", "phase_name", "cycle_no"): b.pop(k, None)
                conn.execute("UPDATE plan_days SET target_minutes=115, blocks_json=? WHERE blocks_json=?", (json.dumps(bs, ensure_ascii=False), r[0]))
            conn.execute("UPDATE profile SET daily_minutes=115 WHERE id=1"); conn.commit()
        home = self.client.get("/api/home").get_json()
        self.assertEqual(home["profile"]["daily_minutes"], 90)
        data = self.client.get("/api/plan").get_json()
        self.assertEqual(data["plan_meta"]["schema"], 2); self.assertEqual(data["plan_meta"]["daily_minutes"], 90)
        self.assertEqual(data["days"][0]["target_minutes"], 90)
        self.assertTrue(all(sum(b["minutes"] for b in d["blocks"]) <= 90 for d in data["days"]))

    def test_rebuild_keeps_goal_blueprint_and_manual_pacing(self):
        self.diagnose(); goal = self.client.post("/api/growth/goals", json=self.goal("travel", "旅行口语")).get_json()["goal"]
        r = self.client.post("/api/plan/rebuild", json={"minutes": 50, "track": "foundation"}); self.assertEqual(r.status_code, 200)
        data = self.client.get("/api/plan").get_json(); self.assertEqual(data["plan_meta"]["goal_id"], goal["id"]); self.assertEqual(data["plan_meta"]["track"], 0); self.assertEqual(data["days"][0]["goal_type"], "travel"); self.assertIn("酒店、点餐与购物", data["days"][35]["focus"]); self.assertEqual(len(data["days"]), 60)

if __name__ == "__main__":
    unittest.main()
