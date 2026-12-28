"""Rolling content refresh: unstarted days re-roll, touched days stay pinned."""
from __future__ import annotations
import tempfile, unittest
from pathlib import Path
from app import create_app
from companion import studio, db

DOMAINS = ["letters", "phonics", "vocabulary", "grammar", "reading"]

class RolloutRefreshTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.addCleanup(self.tmp.cleanup)
        self.db = str(Path(self.tmp.name) / "rollout.sqlite3")
        self.app = create_app({"TESTING": True, "DATABASE": self.db})
        r = self.app.test_client().post("/api/diagnostic", json={"answers": {}, "skipped": DOMAINS})
        self.assertEqual(r.status_code, 200)

    def test_restart_rerolls_unstarted_window_only(self):
        with self.app.app_context():
            c = db.get_db()
            first = studio.ensure_item("vocabulary", 1, 1, c)["word_ids"]
            pinned = studio.ensure_item("vocabulary", 2, 1, c)["word_ids"]
            # Starting a block pins that day (day 2 here), day 1 stays refreshable.
            c.execute("INSERT INTO study_time(day_no, block_id, kind, seconds, created_at) VALUES (2,'d2-b2','vocabulary',9,?)", (db.now(),)); c.commit()
        restarted = create_app({"TESTING": True, "DATABASE": self.db})
        with restarted.app_context():
            c = db.get_db()
            self.assertGreaterEqual(studio._REFRESH_NONCE, 1)
            got = studio.ensure_item("vocabulary", 1, 1, c)["word_ids"]
            self.assertNotEqual(first, got, "unstarted day should refresh on launch")
            self.assertEqual(studio.ensure_item("vocabulary", 2, 1, c)["word_ids"], pinned, "touched day must stay frozen")

    def test_no_plan_is_safe_and_missing_generated_regenerates(self):
        fresh = tempfile.TemporaryDirectory(); self.addCleanup(fresh.cleanup)
        app = create_app({"TESTING": True, "DATABASE": str(Path(fresh.name) / "empty.sqlite3")})
        self.assertEqual(app.test_client().get("/api/home").status_code, 200)
        with app.app_context():
            self.assertEqual(studio.rollout_refresh()["refreshed"], [])
            self.assertIn("word_ids", studio.ensure_item("vocabulary", 1, 1))

    def test_indexed_materials_drive_word_selection(self):
        with self.app.app_context():
            c = db.get_db(); studio._MATERIAL_RANK_CACHE = None
            c.execute("DELETE FROM generated_items")
            c.execute("INSERT INTO material_chunks(file_name, locator, heading, body) VALUES ('sample.epub','第1章','Water','Water matters. Clean water helps families stay healthy.')")
            c.commit()
            item = studio.ensure_item("vocabulary", 3, 1, c)
            self.assertIn("water", item["word_ids"])
            self.assertIn("资料库", item["basis"])
            studio._MATERIAL_RANK_CACHE = None


class LongReadingTests(unittest.TestCase):
    def test_challenge_reading_grows_and_keeps_sections(self):
        import tempfile as _tempfile
        from app import create_app as _create
        tmp = _tempfile.TemporaryDirectory(); self.addCleanup(tmp.cleanup)
        app = _create({"TESTING": True, "DATABASE": str(Path(tmp.name) / "read.sqlite3")})
        with app.app_context():
            studio._MATERIAL_RANK_CACHE = None
            short = studio._build_reading(7, 3)
            long = studio._build_reading(7, 5)
            self.assertGreater(len(" ".join(long["paragraphs"]).split()), len(" ".join(short["paragraphs"]).split()) + 180)
            self.assertGreaterEqual(len(long["sections"]), 5)
            self.assertIn("约 294 词", long["source"])

if __name__ == "__main__":
    unittest.main()


class SpeedAdaptiveTests(unittest.TestCase):
    def test_real_study_time_can_unlock_fast_pacing_and_is_reported(self):
        import json as _json
        from datetime import date as _date
        from companion import planner
        tmp = tempfile.TemporaryDirectory(); self.addCleanup(tmp.cleanup)
        app = create_app({"TESTING": True, "DATABASE": str(Path(tmp.name) / "speed.sqlite3")})
        app.test_client().post("/api/diagnostic", json={"answers": {}, "skipped": DOMAINS})
        with app.app_context():
            c = db.get_db(); now = db.now(); today = now[:10]
            rows = c.execute("SELECT day_no, blocks_json FROM plan_days ORDER BY day_no LIMIT 3").fetchall()
            ids = []
            for r in rows:
                blocks = _json.loads(r["blocks_json"]); blocks[0]["done"] = True; blocks[0]["completed_at"] = now
                c.execute("UPDATE plan_days SET blocks_json=? WHERE day_no=?", (_json.dumps(blocks, ensure_ascii=False), r["day_no"]))
                ids.append(blocks[0]["id"]); c.execute("INSERT INTO study_time(day_no,block_id,kind,seconds,created_at) VALUES (?,?,?,?,?)", (r["day_no"], blocks[0]["id"], blocks[0]["type"], 360, now))
            for i in range(12):
                c.execute("INSERT INTO attempts(kind,ref_id,correct,total,created_at) VALUES ('grammar','speed-test',1,1,?)", (now,))
            c.commit()
            state = planner._adaptive_state(c)
            self.assertEqual(state["level"], "fast")
            self.assertEqual(state["timed_blocks"], 3)
            self.assertEqual(state["avg_seconds_per_block"], 360)
            self.assertIn("平均用时约 6 分钟", state["reason"])


class ModuleCountBoundsTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.addCleanup(self.tmp.cleanup)
        self.app = create_app({"TESTING": True, "DATABASE": str(Path(self.tmp.name) / "counts.sqlite3")})
        self.client = self.app.test_client()
        self.client.post("/api/diagnostic", json={"answers": {}, "skipped": DOMAINS})

    def test_user_bounds_apply_and_time_ceiling_is_not_crossed(self):
        from companion import planner
        data = self.client.get("/api/settings/learning").get_json()
        self.assertIn("module_counts", data)
        r = self.client.post("/api/settings/counts", json={"counts": {
            "vocabulary": {"min": 1, "max": 2}, "grammar": {"min": 1, "max": 2},
            "writing": {"min": 0, "max": 0},
        }})
        self.assertEqual(r.status_code, 200)
        with self.app.app_context():
            counts = planner._module_counts()
            self.assertEqual(counts["vocabulary"], {"min": 1, "max": 2})
            self.assertEqual(counts["writing"], {"min": 0, "max": 0})
            # The checklist is fixed for the day. Completing a block or changing
            # legacy count preferences must not rewrite or pad today's content.
            conn = db.get_db()
            import json as _json
            row = conn.execute("SELECT blocks_json FROM plan_days WHERE day_no=1").fetchone()
            blocks0 = _json.loads(row["blocks_json"]); ids_before = [b["id"] for b in blocks0]
            blocks0[0]["done"] = True; blocks0[0]["completed_at"] = db.now()
            conn.execute("UPDATE plan_days SET blocks_json=? WHERE day_no=1", (_json.dumps(blocks0, ensure_ascii=False),)); conn.commit()
            view = planner.today_view()
            blocks = view.get("blocks") or (view.get("today") or {}).get("blocks") or []
            self.assertEqual([b["id"] for b in blocks], ids_before)
            self.assertEqual(view["extra_minutes"], 0)
            self.assertLessEqual(sum(int(b["minutes"]) for b in blocks), 115)
            self.assertEqual(planner._module_counts()["writing"], {"min": 0, "max": 0})

    def test_invalid_bounds_are_rejected_without_changing_settings(self):
        r = self.client.post("/api/settings/counts", json={"counts": {"grammar": {"min": 3, "max": 1}}})
        self.assertEqual(r.status_code, 400)
        r = self.client.post("/api/settings/counts", json={"counts": {"vocabulary": {"min": 0, "max": 9}}})
        self.assertEqual(r.status_code, 400)
        with self.app.app_context():
            from companion import planner
            self.assertEqual(planner._module_counts()["grammar"], {"min": 1, "max": 1})
