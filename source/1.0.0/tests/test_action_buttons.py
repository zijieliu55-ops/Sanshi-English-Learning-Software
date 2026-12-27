"""Regression checks for lesson actions and stable append-only explanations.

1. The grammar warm-up offered a retry button, but its action was missing from
   the delegated dispatch table.
2. Re-asking AI must leave the original explanation card untouched.  A slow
   request used to swap its content for a spinner and then replace it again,
   which changed the card height and visibly shifted the lesson and viewport.
   Retries now append immutable replies below the original card.
"""
from __future__ import annotations

import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


class LessonActionButtonTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.js = (ROOT / "static" / "app.js").read_text(encoding="utf-8")

    def test_grammar_review_retry_button_is_dispatched(self):
        self.assertIn('data-act="grammar-review-retry"', self.js)
        self.assertIn("function retryGrammarReview()", self.js)
        self.assertIn("case 'grammar-review-retry': retryGrammarReview(); break;", self.js)
        handler = self.js[self.js.index("  function retryGrammarReview()"):self.js.index("  async function submitGrammar")]
        self.assertIn("g.reviewChecked = false", handler)
        self.assertIn("g.reviewResult = null", handler)
        self.assertIn("paintGrammar(true, 'review')", handler)

    def test_original_analysis_is_rendered_once_in_a_stable_thread(self):
        renderer = self.js[self.js.index("  function readingAnalysisHtml"):self.js.index("  function paintReadingAnalysis")]
        self.assertIn('id="reading-analysis-${index}"', renderer)
        self.assertIn('class="analysis-thread" id="reading-thread-${i}"', self.js)
        self.assertIn('<div class="analysis-replies" id="reading-analysis-replies-${i}"', self.js)
        # The original analysis is the first child.  A retry never re-renders
        # that first child or asks it to display a spinner.
        self.assertIn("function readingFollowupHtml(index, followup, ordinal = 1)", self.js)
        followup = self.js[self.js.index("  function readingFollowupHtml"):self.js.index("  async function loadReadingAnalyses")]
        self.assertIn('class="card tight sentence-analysis ai-followup" id="${id}"', followup)
        self.assertIn("readingAnalysisBodyHtml(a, followup.refs", followup)
        self.assertNotIn("readingAnalysisHtml", followup)

    def test_reading_retry_is_append_only_and_never_patches_primary_card(self):
        start = self.js.index("  async function loadReadingAnalyses")
        end = self.js.index("  function readingQuestionHtml", start)
        loader = self.js[start:end]
        self.assertIn("const forcing = forceIndex !== null && Number(forceIndex) === i", loader)
        self.assertNotIn("loading: true, forcing", loader)
        self.assertNotIn("data: previous?.data", loader)
        self.assertIn("正在请 AI 重新讲解这一句，请稍候…", self.js)
        self.assertIn("toast('正在请 AI 重新讲解这一句，请稍候…', false, 60000)", loader)
        self.assertIn("const reply = { seq: r.nextFollowupSeq++, status: 'done'", loader)
        self.assertIn("const replies = (r.followups[i] ||= []); replies.push(reply)", loader)
        self.assertIn("appendReadingFollowup(i, reply, replies.length)", loader)
        self.assertIn("AI 已重新讲解这一句，新内容已追加在下方。", loader)
        # Retries may only patch the separate replies container.  The primary
        # painter is allowed for first-time loading and non-forcing errors,
        # never inside the forcing success/catch paths.
        force_body = loader[loader.index("if (forcing) {"):loader.index("} else {", loader.index("if (forcing) {"))]
        self.assertNotIn("paintReadingAnalysis", force_body)
        self.assertNotIn("r.analyses[i] =", force_body)
        self.assertIn("status: 'error'", loader)
        self.assertIn("toast(error.message", loader)

    def test_reading_retry_restores_scroll_and_keeps_original_button(self):
        start = self.js.index("  async function loadReadingAnalyses")
        end = self.js.index("  function readingQuestionHtml", start)
        loader = self.js[start:end]
        self.assertGreaterEqual(loader.count("const y = window.scrollY; appendReadingFollowup(i, reply, replies.length); if (window.scrollY !== y) window.scrollTo({ top: y, left: window.scrollX, behavior: 'instant' });"), 2)
        self.assertNotIn("scrollIntoView", loader)
        self.assertIn("button.disabled = true; button.setAttribute('aria-busy', 'true')", loader)
        self.assertIn("current.disabled = false; current.removeAttribute('aria-busy')", loader)
        css = (ROOT / "static" / "app.css").read_text(encoding="utf-8")
        self.assertIn(".analysis-thread { display: flex; flex-direction: column; gap: 14px; min-width: 0; }", css)
        self.assertIn(".ai-followup { border-left: 4px solid #dfa260; scroll-margin-top: 20px; }", css)

    def test_repeated_retries_append_without_rebuilding_earlier_replies(self):
        start = self.js.index("  function appendReadingFollowup")
        end = self.js.index("  async function loadReadingAnalyses", start)
        appender = self.js[start:end]
        self.assertIn("host.insertAdjacentHTML('beforeend', readingFollowupHtml(index, followup, ordinal))", appender)
        self.assertIn('data-followup-seq="${followup.seq}"', self.js)
        self.assertIn('host.querySelector(`[data-followup-seq="${followup.seq}"]`)', appender)
        self.assertNotIn("host.innerHTML", appender)
        self.assertNotIn("paintReadingFollowups", self.js)


if __name__ == "__main__":
    unittest.main()
