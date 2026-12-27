"""Regression contracts for letting a learner leave and resume without losing work.

The detailed interaction is also exercised in the browser.  These fast checks
guard the state-transition rules that make that behaviour possible.
"""
from __future__ import annotations

import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


class NavigationStateTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.js = (ROOT / "static" / "app.js").read_text(encoding="utf-8")
        cls.html = (ROOT / "static" / "index.html").read_text(encoding="utf-8")
        cls.css = (ROOT / "static" / "app.css").read_text(encoding="utf-8")

    def test_leaving_lesson_suspends_instead_of_clearing_answers(self):
        go = self.js[self.js.index("  async function go(view, params = {})"):self.js.index("  async function refreshHome()", self.js.index("  async function go(view, params = {})"))]
        nav = self.js[self.js.index("      const nav = event.target.closest('[data-nav]'); if (nav) {"):self.js.index("      const action = event.target.closest('[data-act]');", self.js.index("      const nav = event.target.closest('[data-nav]'); if (nav) {"))]
        self.assertIn("if (leavingActive) suspendActiveBlock();", go)
        self.assertNotIn("state.currentBlock = null", nav)
        self.assertNotIn("state.paused = false", nav)
        self.assertIn("await go(nav.dataset.nav)", nav)

    def test_resume_control_and_session_storage_are_present(self):
        self.assertIn('id="resume-block"', self.html)
        self.assertIn("data-act=\"resume-block\"", self.html)
        self.assertIn("case 'resume-block': await resumeCurrentBlock(); break;", self.js)
        self.assertIn("heldBlock: state.heldBlock", self.js)
        self.assertIn(".resume-pill[hidden] { display: none !important; }", self.css)

    def test_returning_to_same_block_reuses_its_in_memory_session(self):
        start = self.js[self.js.index("  async function startBlock(id)"):self.js.index("  async function resumeCurrentBlock()")]
        resume = self.js[self.js.index("  async function resumeCurrentBlock()"):self.js.index("  function finishBar(")]
        self.assertIn("if (state.heldBlock?.id === id) { await resumeCurrentBlock(); return; }", start)
        self.assertIn("state.currentBlock = { ...held,", resume)
        self.assertIn("await go(target.view, target.params);", resume)

    def test_only_finishing_marks_done_and_discards_the_held_lesson(self):
        finish = self.js[self.js.index("  async function finishBlock()"):self.js.index("  // ------------------------------------------------------------------", self.js.index("  async function finishBlock()"))]
        self.assertIn("await api('/api/block/complete'", finish)
        self.assertIn("state.heldBlock = null;", finish)
        self.assertIn("clearActiveBlock();", finish)
        self.assertIn("await go('today');", finish)


if __name__ == "__main__":
    unittest.main()
