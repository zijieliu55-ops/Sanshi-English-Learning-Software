"""Regression checks distilled from failures on the real local study database."""
from __future__ import annotations
import unittest
from unittest.mock import patch
from companion import planner, content


class MergedContentCacheTests(unittest.TestCase):
    def test_generated_cloze_cannot_shift_shipped_c1_c3_ids(self):
        merged = {f"c{i}": {"id": f"c{i}", "title": f"Built-in {i}"} for i in range(1, 4)}
        merged["generated-cloze-999"] = {"id": "generated-cloze-999", "title": "Extra"}
        # This is the real state after runtime generators register extra cloze:
        # len(list)=4, but counting would look for a nonexistent c4.
        with patch.object(planner.content, "cloze_by_id", return_value=merged):
            days = planner.generate_plan(0, 50)
        refs = {b["ref"] for d in days for b in d["blocks"] if b["type"] == "cloze"}
        self.assertEqual(refs, {"c1", "c2", "c3"})

    def test_registering_runtime_extra_keeps_goal_plan_generation_working(self):
        fake = {"id": "regression-extra-cloze", "title": "生成补充练习"}
        try:
            content.register_generated("cloze", fake)
            days = planner.generate_plan(2, 50)
            refs = {b["ref"] for d in days for b in d["blocks"] if b["type"] == "cloze"}
            self.assertEqual(refs, {"c1", "c2", "c3"})
        finally:
            items = content.clozes()
            items[:] = [x for x in items if x.get("id") != fake["id"]]


if __name__ == "__main__":
    unittest.main()
