"""Vocabulary, grammar, reading, cloze, translation and writing endpoints."""

from __future__ import annotations

import json
import re
from datetime import date, timedelta

from flask import Blueprint, jsonify, request

from . import ai, content, db, offline_rules
from .extra_grammar import extra_exercises

bp = Blueprint("learning", __name__)


def _payload() -> dict:
    value = request.get_json(silent=True)
    return value if isinstance(value, dict) else {}


def _norm(value) -> str:
    return "".join(ch for ch in str(value or "").lower() if ch.isalnum())


def _norm_sentence(value) -> str:
    text = str(value or "").lower().replace("’", "'")
    text = re.sub(r"[^a-z0-9\s]", "", text)
    return re.sub(r"\s+", " ", text).strip()


def _catalog_route():
    conn = db.get_db()
    grammar_done = {row["lesson_id"] for row in conn.execute("SELECT lesson_id FROM grammar_progress WHERE completed_at IS NOT NULL")}
    words = content.words_data()
    return jsonify({
        # Generated items can predate a metadata field (for example translations
        # created before ``minutes`` was stored). The catalog is what the home
        # page asks for first, so one older generated item must never be able to
        # take the whole start screen down. Use stable defaults for display
        # metadata; the actual block duration still lives in today's plan.
        "grammar": [{"id": x["id"], "title": x.get("title") or "语法小节", "level": x.get("level", 1), "minutes": x.get("minutes", 20), "done": x["id"] in grammar_done} for x in content.grammar_lessons()],
        "readings": [{"id": x["id"], "title": x.get("title") or "阅读练习", "level": x.get("level", 1), "minutes": x.get("minutes", 15)} for x in content.readings()],
        "clozes": [{"id": x["id"], "title": x.get("title") or "完形填空", "level": x.get("level", 1), "minutes": x.get("minutes", 15)} for x in content.clozes()],
        "translations": [{"id": x["id"], "title": x.get("short_title") or x.get("title") or "翻译练习", "type": x.get("type", "zh-en"), "level": x.get("level", 1), "minutes": x.get("minutes", 15)} for x in content.translations()],
        "writing": [{"id": x["id"], "title": x.get("title") or "写作练习", "kind": x.get("kind", "short"), "level": x.get("level", 1), "minutes": x.get("minutes", 25)} for x in content.writing_prompts()],
        "word_sets": words["sets"],
    })


bp.get("/api/catalog")(_catalog_route)


# Vocabulary and spaced review


def _word_progress(word_id: str) -> dict:
    row = db.get_db().execute("SELECT * FROM vocab_progress WHERE word_id = ?", (word_id,)).fetchone()
    if not row:
        return {"correct_count": 0, "wrong_count": 0, "streak": 0, "interval_days": 0, "next_review": None, "last_result": None}
    return dict(row)


def _update_vocab(word_id: str, correct: bool) -> dict:
    conn = db.get_db()
    old = conn.execute("SELECT * FROM vocab_progress WHERE word_id = ?", (word_id,)).fetchone()
    old = dict(old) if old else {}
    today = date.today()
    if correct:
        correct_count = old.get("correct_count", 0) + 1
        wrong_count = old.get("wrong_count", 0)
        streak = old.get("streak", 0) + 1
        if streak == 1:
            interval = 1
        elif streak == 2:
            interval = 3
        else:
            interval = min(60, max(7, round((old.get("interval_days") or 1) * 2.2)))
    else:
        correct_count = old.get("correct_count", 0)
        wrong_count = old.get("wrong_count", 0) + 1
        streak = 0
        interval = 1
    next_review = (today + timedelta(days=interval)).isoformat()
    learned_at = old.get("learned_at") or db.now()
    conn.execute(
        "INSERT INTO vocab_progress(word_id, correct_count, wrong_count, streak, interval_days, next_review, last_result, last_seen, learned_at) "
        "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?) ON CONFLICT(word_id) DO UPDATE SET correct_count=excluded.correct_count, "
        "wrong_count=excluded.wrong_count, streak=excluded.streak, interval_days=excluded.interval_days, "
        "next_review=excluded.next_review, last_result=excluded.last_result, last_seen=excluded.last_seen, learned_at=excluded.learned_at",
        (word_id, correct_count, wrong_count, streak, interval, next_review, "correct" if correct else "wrong", db.now(), learned_at),
    )
    conn.commit()
    return {"correct_count": correct_count, "wrong_count": wrong_count, "streak": streak, "interval_days": interval, "next_review": next_review, "last_result": "correct" if correct else "wrong", "learned_at": learned_at}


def _near_vocab(word: dict) -> str:
    """A concrete transfer task after the learner sees the correct word."""
    pattern = re.compile(r"\b" + re.escape(word["word"]) + r"\b", re.I)
    if pattern.search(word["example"]):
        blanked = pattern.sub("____", word["example"], count=1)
        return f"遮住上面的正确拼写，先独立拼一遍；再把它填进这句话：{blanked}（{word['example_zh']}）。"
    return f"遮住上面的正确拼写，先独立拼一遍；再用 {word['word']} 说一句自己的话。"


@bp.get("/api/vocab/set/<set_id>")
def vocab_set(set_id: str):
    data = content.words_data()
    if set_id not in data["sets"]:
        return jsonify({"error": "没有这组词汇。"}), 404
    progress = {row["word_id"]: dict(row) for row in db.get_db().execute("SELECT * FROM vocab_progress")}
    ids = _word_ids_for_set(set_id)
    words = [dict(word, progress=progress.get(word["id"])) for word in data["words"] if word["id"] in ids]
    return jsonify({"set_id": set_id, "title": data["sets"][set_id]["title"], "sets": data["sets"], "words": words, "today": date.today().isoformat()})


def _word_ids_for_set(set_id: str) -> set[str]:
    data = content.words_data()
    all_words = [word["id"] for word in data["words"]]
    if isinstance(data["sets"].get(set_id), dict) and data["sets"][set_id].get("word_ids"):
        return set(data["sets"][set_id]["word_ids"])
    # Words are grouped in fixed blocks of 18 in the shipped list.
    order = ["basic", "daily", "core"]
    index = order.index(set_id)
    return set(all_words[index * 18:(index + 1) * 18])


@bp.post("/api/vocab/check")
def vocab_check():
    payload = _payload()
    word = content.words_by_id().get(str(payload.get("word_id", "")))
    mode = payload.get("mode")
    if not word:
        return jsonify({"error": "没有找到这个单词。"}), 404
    if mode not in {"recognize", "spell", "produce", "meaning"}:
        return jsonify({"error": "请选择一种有效的单词练法。"}), 400
    if mode == "meaning":
        self_report = payload.get("self_report")
        if self_report not in {"known", "unsure"}:
            return jsonify({"error": "回忆完后，请选择“记住了”或“没记住”。"}), 400
        correct = self_report == "known"
        explanation = f"{word['word']}：{word['meaning']}。例句：{word['example']}（{word['example_zh']}）"
    else:
        raw = str(payload.get("answer", ""))
        if not raw.strip():
            return jsonify({"error": "先写下答案，再检查。"}), 400
        correct = _norm(raw) == _norm(word["word"])
        if mode == "recognize":
            explanation = f"正确选项：{word['word']}（{word['meaning']}）。{word['tip']}"
        elif mode == "spell":
            explanation = f"“{word['meaning']}”的英文是 {word['word']}。{word['tip']}"
        else:
            explanation = f"{word['meaning']}：{word['word']}。例句：{word['example']}（{word['example_zh']}）"
    db.log_attempt("vocab", word["id"], correct)
    progress = _update_vocab(word["id"], correct)
    return jsonify({
        "correct": correct,
        "expected": word["word"],
        "meaning": word["meaning"],
        "example": word["example"],
        "example_zh": word["example_zh"],
        "tip": word["tip"],
        "explanation": explanation,
        "near_transfer": _near_vocab(word) if not correct else None,
        "progress": progress,
    })


@bp.get("/api/vocab/mistakes")
def vocab_mistakes():
    conn = db.get_db()
    lookup = content.words_by_id()
    rows = conn.execute("SELECT * FROM vocab_progress WHERE wrong_count > 0 ORDER BY next_review, wrong_count DESC").fetchall()
    mistakes = []
    for row in rows:
        item = lookup.get(row["word_id"])
        if item:
            mistakes.append({"word": item["word"], "meaning": item["meaning"], "tip": item["tip"], "progress": dict(row), "due": (row["next_review"] or "") <= date.today().isoformat()})
    return jsonify({"words": mistakes, "today": date.today().isoformat()})


# Grammar


def _grammar_with_practice(lesson_id: str) -> dict | None:
    base = content.grammar_by_id().get(lesson_id)
    if not base:
        return None
    lesson = json.loads(json.dumps(base, ensure_ascii=False))
    # Built-in lessons start with three items.  Generated daily lessons already
    # assembled their nine items in studio._build_grammar.
    if not lesson.get("family_id"):
        lesson["exercises"] = lesson["exercises"] + extra_exercises(lesson["id"])
    return lesson


@bp.get("/api/grammar/<lesson_id>")
def grammar_get(lesson_id: str):
    lesson = _grammar_with_practice(lesson_id)
    if not lesson:
        return jsonify({"error": "没有找到这节语法。"}), 404
    row = db.get_db().execute("SELECT * FROM grammar_progress WHERE lesson_id = ?", (lesson_id,)).fetchone()
    progress = {"attempted": json.loads(row["attempted_json"]) if row else [], "correct": json.loads(row["correct_json"]) if row else [], "completed_at": row["completed_at"] if row else None}
    # Do not ship answers to the browser before an attempt. Explanations arrive with the per-item feedback.
    lesson = json.loads(json.dumps(lesson, ensure_ascii=False))
    for exercise in lesson["exercises"]:
        exercise.pop("answer", None)
        exercise.pop("accepted", None)
        exercise.pop("display_answer", None)
        exercise.pop("explanation", None)
    return jsonify({"lesson": lesson, "progress": progress})


@bp.post("/api/grammar/<lesson_id>/answer")
def grammar_answer(lesson_id: str):
    lesson = _grammar_with_practice(lesson_id)
    if not lesson:
        return jsonify({"error": "没有找到这节语法。"}), 404
    payload = _payload()
    try:
        index = int(payload.get("exercise_index"))
        exercise = lesson["exercises"][index]
    except (TypeError, ValueError, IndexError):
        return jsonify({"error": "这道练习不存在。"}), 400
    answer = payload.get("answer")
    if exercise["kind"] == "choice":
        try:
            correct = int(answer) == int(exercise["answer"])
        except (TypeError, ValueError):
            correct = False
        expected = exercise["options"][exercise["answer"]]
        if isinstance(answer, int) and 0 <= answer < len(exercise["options"]):
            user_answer = exercise["options"][answer]
        elif str(answer).isdigit() and 0 <= int(answer) < len(exercise["options"]):
            user_answer = exercise["options"][int(answer)]
        else:
            user_answer = "未作答"
    else:
        raw = str(answer or "")
        if not raw.strip():
            return jsonify({"error": "先写下改好的句子或单词，再检查。"}), 400
        correct = _norm_sentence(raw) in {_norm_sentence(item) for item in exercise["accepted"]}
        expected = exercise["display_answer"]
        user_answer = raw
    conn = db.get_db()
    row = conn.execute("SELECT * FROM grammar_progress WHERE lesson_id = ?", (lesson_id,)).fetchone()
    attempted = set(json.loads(row["attempted_json"])) if row else set()
    correct_set = set(json.loads(row["correct_json"])) if row else set()
    attempted.add(index)
    if correct:
        correct_set.add(index)
    completed_at = (row["completed_at"] if row and row["completed_at"] else None)
    if len(attempted) == len(lesson["exercises"]):
        completed_at = completed_at or db.now()
    conn.execute(
        "INSERT INTO grammar_progress(lesson_id, attempted_json, correct_json, completed_at, updated_at) VALUES (?, ?, ?, ?, ?) "
        "ON CONFLICT(lesson_id) DO UPDATE SET attempted_json=excluded.attempted_json, correct_json=excluded.correct_json, completed_at=excluded.completed_at, updated_at=excluded.updated_at",
        (lesson_id, json.dumps(sorted(attempted)), json.dumps(sorted(correct_set)), completed_at, db.now()),
    )
    conn.commit()
    db.log_attempt("grammar", f"{lesson_id}#{index + 1}", correct)
    if not correct:
        prompt_text = exercise["prompt"] if exercise["kind"] != "choice" else exercise["prompt"] + " " + " / ".join(exercise["options"])
        db.add_mistake("grammar", f"{lesson_id}#{index + 1}", prompt_text, str(user_answer), expected, exercise["explanation"])
    near_transfer = None
    if not correct:
        # The next same-format exercise gives a concrete transfer task; its
        # answer stays hidden until the learner submits it on the page.
        later = [(i, ex) for i, ex in enumerate(lesson["exercises"]) if i > index and ex["kind"] == exercise["kind"]]
        other = later or [(i, ex) for i, ex in enumerate(lesson["exercises"]) if i != index and ex["kind"] == exercise["kind"]]
        if not other:
            other = [(i, ex) for i, ex in enumerate(lesson["exercises"]) if i != index]
        if other:
            j, target = other[0]
            near_transfer = f"改正原题后，接着完成下面的练习 {j + 1}（同一规则的相近练习）：{target['prompt']}"
        else:
            near_transfer = "遮住答案，把原题独立改对；再换一个主语或时间说一个结构相同的句子。"
    return jsonify({"correct": correct, "expected": expected, "explanation": exercise["explanation"], "near_transfer": near_transfer, "progress": {"attempted": sorted(attempted), "correct": sorted(correct_set), "completed_at": completed_at}})


# Reading


@bp.get("/api/reading/<passage_id>")
def reading_get(passage_id: str):
    item = content.reading_by_id().get(passage_id)
    if not item:
        return jsonify({"error": "没有找到这篇阅读。"}), 404
    row = db.get_db().execute("SELECT * FROM reading_progress WHERE passage_id = ?", (passage_id,)).fetchone()
    # Hold the answer key back until a choice is submitted, so the first
    # attempt is a real attempt and the explanation arrives as feedback.
    public = json.loads(json.dumps(item, ensure_ascii=False))
    for question in public["questions"]:
        question.pop("answer", None)
        question.pop("explanation", None)
        question.pop("evidence", None)
    pos = db.get_db().execute("SELECT section_index FROM reading_positions WHERE passage_id = ?", (passage_id,)).fetchone()
    return jsonify({"item": public, "answered": json.loads(row["answered_json"]) if row else {}, "position": {"section_index": pos["section_index"] if pos else 0}})


@bp.post("/api/reading/<passage_id>/position")
def reading_position(passage_id: str):
    item = content.reading_by_id().get(passage_id)
    if not item:
        return jsonify({"error": "没有找到这篇阅读。"}), 404
    sections = item.get("sections") or [{"paragraphs": [p]} for p in item.get("paragraphs", [])]
    payload = _payload()
    try:
        index = int(payload.get("section_index", 0))
    except (TypeError, ValueError):
        return jsonify({"error": "段落位置不对。"}), 400
    if not 0 <= index < len(sections):
        return jsonify({"error": "这一小段不存在。"}), 400
    conn = db.get_db()
    conn.execute(
        "INSERT INTO reading_positions(passage_id, section_index, updated_at) VALUES (?, ?, ?) "
        "ON CONFLICT(passage_id) DO UPDATE SET section_index=excluded.section_index, updated_at=excluded.updated_at",
        (passage_id, index, db.now()),
    )
    conn.commit()
    return jsonify({"ok": True, "section_index": index, "section_count": len(sections), "updated_at": db.now()})


def _normalize_sentence_analysis(value: dict) -> dict:
    """Validate the small structured reply used by the optional AI explainer."""
    structure = str(value.get("structure", "")).strip()
    note = str(value.get("grammar_note", "")).strip()
    translation = str(value.get("translation", "")).strip()
    if not structure or not note or not translation:
        raise ai.AIError("AI 的拆句结果不完整（缺少结构、语法讲解或翻译），请重试。")
    chunks = value.get("chunks", [])
    if not isinstance(chunks, list):
        chunks = []
    cleaned = []
    for chunk in chunks[:10]:
        if isinstance(chunk, dict):
            cleaned.append({
                "text": str(chunk.get("text", ""))[:160],
                "role": str(chunk.get("role", ""))[:60],
                "meaning": str(chunk.get("meaning", ""))[:160],
            })
    return {"structure": structure[:900], "grammar_note": note[:1400], "translation": translation[:600], "chunks": cleaned, "tip": str(value.get("tip", ""))[:500]}


@bp.post("/api/reading/<passage_id>/analyze")
def reading_analyze(passage_id: str):
    """Explain one sentence. Curated local grammar wins; missing coverage goes to AI."""
    item = content.reading_by_id().get(passage_id)
    if not item:
        return jsonify({"error": "没有找到这篇阅读。"}), 404
    payload = _payload()
    try:
        index = int(payload.get("sentence_index"))
    except (TypeError, ValueError):
        return jsonify({"error": "句子编号不对。"}), 400
    if not 0 <= index < len(item.get("sentences", [])):
        return jsonify({"error": "没有找到这个句子。"}), 400
    local = item["sentences"][index]
    force_ai = bool(payload.get("ai"))
    lookup = content.grammar_by_id()
    refs = [{"id": ref, "title": lookup[ref]["title"]} for ref in local.get("grammar_refs", []) if ref in lookup]
    local_ready = bool(local.get("breakdown") and local.get("grammar_note") and local.get("zh"))
    # A readable reference explanation is not the same as a complete match:
    # advanced clauses, non-finite verbs and passive structures go beyond the
    # eleven local grammar lessons and should be expanded by the configured
    # model.  Keep the curated reference as an offline fallback, clearly
    # labelled as incomplete rather than pretending it came from a lesson.
    full_local = local_ready and local.get("local_grammar_complete") is True and bool(refs)
    if full_local and not force_ai:
        return jsonify({
            "analysis": {
                "source": "local", "structure": local["breakdown"], "grammar_note": local["grammar_note"],
                "translation": local["zh"], "chunks": [], "tip": "", "coverage_complete": True,
            },
            "grammar_refs": refs,
            "matched": True,
        })
    # No curated explanation for this sentence (or the learner explicitly asks
    # for a second opinion): ask the configured model for a structured answer.
    messages = [
        {"role": "system", "content": "你是一位严谨、温和的中文英语老师。只返回一个 JSON 对象，不要 markdown。字段：structure（中英混合拆出主干和修饰成分，用“＋”连接）、grammar_note（用零基础能懂的自然中文解释1–2个最关键语法，先讲术语再举例）、translation（准确自然的中文翻译）、chunks（数组，每项 {text, role, meaning}）、tip（一条很小的提醒）。不要编造资料出处，不要超过 6 个 chunks。"},
        {"role": "user", "content": f"阅读篇目：{item['title']}\n请解析句子：{local['en']}"},
    ]
    try:
        reply = ai.chat(messages, temperature=0.1, max_tokens=1800, timeout=55, purpose="阅读逐句解析")
        analysis = _normalize_sentence_analysis(ai.parse_json(reply))
    except ai.AIError as error:
        message = str(error)
        if "尚未配置" in message:
            message = "本地语法库尚未覆盖这个句子，需要 AI 补充讲解。请先到“设置”连接模型，再回来点“AI 补充讲解”；本地练习与记录不受影响。"
        if local_ready:
            return jsonify({
                "analysis": {
                    "source": "local_reference", "structure": local["breakdown"],
                    "grammar_note": local["grammar_note"], "translation": local["zh"],
                    "chunks": [], "tip": "", "coverage_complete": False,
                },
                "grammar_refs": refs,
                "matched": False,
                "needs_ai": True,
                "ai_available": False,
                "notice": f"模型补充暂不可用：{message} 先看本机的参考拆解；连接模型后，可针对本句补讲本地课程以外的语法。",
            })
        return jsonify({"error": message, "matched": False, "needs_ai": True}), 400
    analysis["source"] = "ai"
    analysis["coverage_complete"] = True
    return jsonify({"analysis": analysis, "grammar_refs": refs, "matched": False, "ai": True})


@bp.post("/api/reading/<passage_id>/answer")
def reading_answer(passage_id: str):
    item = content.reading_by_id().get(passage_id)
    if not item:
        return jsonify({"error": "没有找到这篇阅读。"}), 404
    payload = _payload()
    try:
        q_index = int(payload.get("question_index"))
        chosen = int(payload.get("answer"))
        question = item["questions"][q_index]
    except (TypeError, ValueError, IndexError):
        return jsonify({"error": "题目或选项不存在。"}), 400
    if not 0 <= chosen < len(question["options"]):
        return jsonify({"error": "请选择一个选项。"}), 400
    correct = chosen == int(question["answer"])
    conn = db.get_db()
    row = conn.execute("SELECT answered_json FROM reading_progress WHERE passage_id = ?", (passage_id,)).fetchone()
    answered = json.loads(row["answered_json"]) if row else {}
    answered[str(q_index)] = {"answer": chosen, "correct": correct, "attempts": answered.get(str(q_index), {}).get("attempts", 0) + 1}
    conn.execute(
        "INSERT INTO reading_progress(passage_id, answered_json, updated_at) VALUES (?, ?, ?) "
        "ON CONFLICT(passage_id) DO UPDATE SET answered_json=excluded.answered_json, updated_at=excluded.updated_at",
        (passage_id, json.dumps(answered, ensure_ascii=False), db.now()),
    )
    conn.commit()
    db.log_attempt("reading", f"{passage_id}#q{q_index + 1}", correct)
    if not correct:
        db.add_mistake("reading", f"{passage_id}#q{q_index + 1}", question["prompt"] + " " + " / ".join(question["options"]), question["options"][chosen], question["options"][question["answer"]], question["explanation"] + " 依据：" + question["evidence"])
    near_transfer = None
    if not correct:
        later = [(i, q) for i, q in enumerate(item["questions"]) if i > q_index]
        other = later or [(i, q) for i, q in enumerate(item["questions"]) if i != q_index]
        if other:
            j, target = other[0]
            near_transfer = f"回到原文找出上面的依据句，再做下面的第 {j + 1} 题：{target['prompt']} 先找证据，再选答案。"
        else:
            near_transfer = "指着原文大声读出依据句，再合上文章，用一句中文解释为什么选正确选项。"
    return jsonify({"correct": correct, "answer": question["answer"], "evidence": question["evidence"], "explanation": question["explanation"], "near_transfer": near_transfer, "answered": answered})


# Cloze


@bp.get("/api/cloze/<cloze_id>")
def cloze_get(cloze_id: str):
    item = content.cloze_by_id().get(cloze_id)
    if not item:
        return jsonify({"error": "没有找到这篇完形。"}), 404
    public = json.loads(json.dumps(item, ensure_ascii=False))
    for blank in public["blanks"]:
        blank.pop("answer", None)
        blank.pop("clue", None)
        blank.pop("explanation", None)
    return jsonify({"item": public})


@bp.post("/api/cloze/<cloze_id>/check")
def cloze_check(cloze_id: str):
    item = content.cloze_by_id().get(cloze_id)
    if not item:
        return jsonify({"error": "没有找到这篇完形。"}), 404
    payload = _payload()
    raw_answers = payload.get("answers")
    if not isinstance(raw_answers, list):
        return jsonify({"error": "答案格式不对。"}), 400
    conn = db.get_db()
    results = []
    correct_count = 0
    for index, blank in enumerate(item["blanks"]):
        chosen = raw_answers[index] if index < len(raw_answers) else None
        try:
            chosen_int = int(chosen)
        except (TypeError, ValueError):
            chosen_int = None
        correct = chosen_int == blank["answer"] and 0 <= chosen_int < len(blank["options"])
        correct_count += int(correct)
        user_text = blank["options"][chosen_int] if chosen_int is not None and 0 <= chosen_int < len(blank["options"]) else "未作答"
        results.append({"number": blank["number"], "correct": correct, "chosen": chosen_int, "answer": blank["answer"], "expected": blank["options"][blank["answer"]], "clue": blank["clue"], "explanation": blank["explanation"]})
        if not correct:
            db.add_mistake("cloze", f"{cloze_id}#{blank['number']}", f"{item['title']} 第 {blank['number']} 空：" + " / ".join(blank["options"]), user_text, blank["options"][blank["answer"]], blank["explanation"] + " 线索：" + blank["clue"])
    conn.commit()
    db.log_attempt("cloze", cloze_id, correct_count == len(results), len(results))
    near_transfer = None
    if correct_count != len(results):
        # Point to another blank as the next small contrast task, instead of
        # asking for an unguided repeat of the whole passage.
        wrong_numbers = {r["number"] for r in results if not r["correct"]}
        other = next((b for b in item["blanks"] if b["number"] not in wrong_numbers), None)
        if other is None:
            other = next((b for b in item["blanks"] if b["number"] != results[0]["number"]), None)
        if other is not None:
            near_transfer = f"先改正没对的空，再遮住解析独立重做第 {other['number']} 空；把那一整句读两遍，用中文说出你根据哪个线索来选。"
        else:
            near_transfer = "遮住答案，把整段再读一遍，独立填出这一空，并说出你依据的上下文线索。"
    return jsonify({"results": results, "correct_count": correct_count, "total": len(results), "all_correct": correct_count == len(results), "near_transfer": near_transfer})


# Translation


def _translation_public(item: dict) -> dict:
    return {key: value for key, value in item.items() if key != "acceptable"}


@bp.get("/api/translations")
def translations_list():
    items = [_translation_public(x) for x in content.translations()]
    return jsonify({"items": items})


@bp.get("/api/translation/<item_id>")
def translation_get(item_id: str):
    item = content.translation_by_id().get(item_id)
    if not item:
        return jsonify({"error": "没有找到这道翻译。"}), 404
    return jsonify({"item": _translation_public(item)})


def _grade_translation(item: dict, answer: str) -> dict:
    normalized = _norm_sentence(answer)
    expected_norms = {_norm_sentence(x) for x in item.get("acceptable", [])}
    groups = item.get("groups", [])
    covered = []
    missing = []
    if groups:
        for group in groups:
            terms = [term.lower() for term in group["terms"]]
            hit = any(term in answer for term in terms) if item["type"] == "en-zh" else any(term in normalized for term in terms)
            (covered if hit else missing).append(group["label"])
    if item["type"] in {"fill", "reorder", "zh-en"}:
        correct = normalized in expected_norms
        score = 1.0 if correct else (len(covered) / len(groups) if groups else 0.0)
    else:
        score = len(covered) / len(groups) if groups else float(normalized in expected_norms)
        correct = bool(groups and not missing) or (not groups and normalized in expected_norms)
    return {"correct": correct, "score": round(score, 3), "covered": covered, "missing": missing, "expected": item["reference"]}


@bp.post("/api/translate/check")
def translate_check():
    payload = _payload()
    item = content.translation_by_id().get(str(payload.get("id", "")))
    if not item:
        return jsonify({"error": "没有找到这道翻译。"}), 404
    answer = str(payload.get("answer", "")).strip()
    if not answer:
        return jsonify({"error": "先写下你的译文，再检查。"}), 400
    graded = _grade_translation(item, answer)
    conn = db.get_db()
    conn.execute("INSERT INTO translation_history(item_id, answer, score, created_at) VALUES (?, ?, ?, ?)", (item["id"], answer, graded["score"], db.now()))
    conn.commit()
    db.log_attempt("translation", item["id"], graded["correct"])
    if not graded["correct"]:
        explanation = "表达要点：" + ("、".join(graded["missing"]) + " 还需要补上。" if graded["missing"] else "对照参考句，检查词形、词序和固定搭配。")
        db.add_mistake("translation", item["id"], item["prompt"], answer, item["reference"], explanation)
    else:
        explanation = "关键意思都表达到了。" if item["type"] in {"en-zh", "zh-en"} else "形式与意思都正确。"
    near_transfer = None
    near_transfer_id = None
    if not graded["correct"]:
        same_type = [x for x in content.translations() if x["type"] == item["type"]]
        later = [x for x in same_type if x["id"] > item["id"]]
        other = later or [x for x in same_type if x["id"] != item["id"]]
        if other:
            target = other[0]
            near_transfer_id = target["id"]
            near_transfer = f"先只补一个漏掉的要点，把原题再交一次；然后做同类型的相近练习：{target['short_title']}——{target['prompt']}"
        else:
            near_transfer = "先补一个漏掉的要点，把原题再写一版；再把同一句换成不同的时间或主语，写一句新的。"
    return jsonify({**graded, "explanation": explanation, "reference": item["reference"], "type": item["type"], "near_transfer": near_transfer, "near_transfer_id": near_transfer_id})


@bp.post("/api/translate/ai")
def translate_ai():
    payload = _payload()
    item = content.translation_by_id().get(str(payload.get("id", "")))
    if not item:
        return jsonify({"error": "没有找到这道翻译。"}), 404
    answer = str(payload.get("answer", "")).strip()
    if not answer:
        return jsonify({"error": "先写下你的译文，再请 AI 精评。"}), 400
    messages = [
        {"role": "system", "content": "你是一位严谨、温和的中文英语起步教师。全程用自然中文解释。先具体指出学生做到的地方，再指出错误、解释原因、给参考译文、一个很小的改法及一个具体的相近小练习。不要编造评分或证书。字数控制在 220 字以内。"},
        {"role": "user", "content": f"翻译方向：{item['type']}\n题目：{item['prompt']}\n学生译文：{answer}\n参考译文：{item['reference']}"},
    ]
    try:
        text = ai.chat(messages, temperature=0.2, max_tokens=2500, timeout=60, purpose="翻译精评")
    except ai.AIError as error:
        return jsonify({"error": str(error)}), 400
    db.get_db().execute("INSERT INTO translation_history(item_id, answer, score, created_at) VALUES (?, ?, ?, ?)", (item["id"], answer, 0, db.now()))
    db.get_db().commit()
    return jsonify({"feedback": text})


# Writing: transparent local checks first, optional AI review second


ACTION_ING = {"go": "going", "work": "working", "study": "studying", "read": "reading", "write": "writing", "take": "taking", "play": "playing", "make": "making", "learn": "learning", "run": "running", "swim": "swimming", "watch": "watching", "live": "living", "speak": "speaking", "listen": "listening"}
THIRD_PERSON = {"go": "goes", "work": "works", "study": "studies", "like": "likes", "live": "lives", "get": "gets", "start": "starts", "finish": "finishes", "read": "reads", "write": "writes", "play": "plays", "watch": "watches", "have": "has", "do": "does"}
SPELLING_FIXES = {"stuides": "studies", "becuase": "because", "helth": "health", "helthy": "healthy", "importnat": "important", "diffrent": "different", "togther": "together", "writting": "writing", "takeing": "taking", "photoes": "photos", "usualy": "usually", "allways": "always", "befor": "before", "recieve": "receive", "grammer": "grammar", "getup": "get up", "alot": "a lot"}


def _apply_at(text: str, edits: list[tuple[int, int, str]]) -> str:
    for start, end, replacement in sorted(edits, key=lambda item: item[0], reverse=True):
        text = text[:start] + replacement + text[end:]
    return text


def _local_writing_feedback(prompt: dict, text: str) -> dict:
    original = text.strip()
    revised = original
    issues = []
    words = re.findall(r"[A-Za-z]+(?:['’-][A-Za-z]+)?", original)
    word_count = len(words)
    sentences = [part.strip() for part in re.split(r"[.!?]+", original) if part.strip()]
    lower = original.lower()

    strengths = []
    if word_count:
        strengths.append(f"你已经写出 {word_count} 个英文词并主动提交，这是真实的第一步，先保留自己的想法。")
    if word_count >= int(prompt.get("min_words", 1)):
        strengths.append("篇幅达到了题目要求的下限，说明你愿意把一个意思展开。")
    connectors = [word for word in prompt.get("connectors", []) if re.search(r"\b" + re.escape(word) + r"\b", lower)]
    if connectors:
        strengths.append("你已经用到连接表达：" + "、".join(dict.fromkeys(connectors)) + "，这让句子之间更有关系。")
    covered = []
    padded = " " + lower + " "
    for group in prompt.get("keyword_groups", []):
        if any(term.lower() in padded for term in group["terms"]):
            covered.append(group["label"])
    if covered:
        strengths.append("你抓住了题目相关内容：" + "、".join(covered) + "。")
    if len(sentences) >= 2:
        strengths.append("你尝试用多个句子表达，而不是只堆短语。")
    if not strengths:
        strengths.append("你已经开始尝试表达，这是修改的起点。下面只改最小的地方。")

    # Chinese characters
    if re.search(r"[\u4e00-\u9fff]", original):
        issues.append({"category": "语法", "original": original[:70], "message": "英文句子里混入了中文。", "suggestion": "把中文词换成你会写的简单英文；暂时不会的词可以换一种说法，或先用提示词。"})

    # lowercase sentence starts
    lowered_starts = list(re.finditer(r"(^|[.!?]\s+)([a-z])", original))
    if lowered_starts:
        examples = "、".join(m.group(2) for m in lowered_starts[:3])
        issues.append({"category": "语法", "original": examples, "message": "句首字母用了小写。", "suggestion": "每个句子的首个字母大写；人名、星期、月份、语言名称也通常大写。"})
        revised = re.sub(r"(^|[.!?]\s+)([a-z])", lambda m: m.group(1) + m.group(2).upper(), revised)

    # English I
    if re.search(r"(?<![A-Za-z])i(?![A-Za-z])", revised):
        issues.append({"category": "语法", "original": "i", "message": "表示“我”的 I 还没有大写。", "suggestion": "英语中表示“我”的 I 无论放在哪里都大写：I am…、Then I…"})
        revised = re.sub(r"(?<![A-Za-z])i(?![A-Za-z])", "I", revised)

    # Missing final punctuation
    if original and not re.search(r"[.!?][\"')\]]?\s*$", original):
        issues.append({"category": "语法", "original": original.strip()[-1:], "message": "全文末尾没有句末标点。", "suggestion": "陈述句末尾加句号，直接问句用问号。"})
        revised = revised.rstrip() + "."

    # like + bare verb
    edits = []
    for match in re.finditer(r"\b(I|You|We|They|She|He)\s+(like|likes|love|loves|enjoy|enjoys)\s+([a-z]+)\b", revised, re.I):
        verb = match.group(3).lower()
        if verb in ACTION_ING:
            issues.append({"category": "语法", "original": match.group(0), "message": "like（喜欢）后面这里接了动词原形；表达喜欢的动作时要用 -ing 形式。", "suggestion": f"把 {match.group(3)} 改成 {ACTION_ING[verb]}：{match.group(1)} {match.group(2)} {ACTION_ING[verb]}。"})
            edits.append((match.start(3), match.end(3), ACTION_ING[verb]))
    revised = _apply_at(revised, edits)

    # be + bare action
    edits = []
    for match in re.finditer(r"\b(am|is|are)\s+(go|work|study|read|write|take|play|make)\b", revised, re.I):
        verb = match.group(2).lower()
        issues.append({"category": "语法", "original": match.group(0), "message": "be 动词后如果表示正在做的动作，需要接 -ing 形式。", "suggestion": f"改为 {match.group(1)} {ACTION_ING[verb]}。"})
        edits.append((match.start(2), match.end(2), ACTION_ING[verb]))
    revised = _apply_at(revised, edits)

    # he/she/it + bare base verb (not after did/does/modal)
    edits = []
    for match in re.finditer(r"\b(he|she|it)\s+(go|work|study|like|live|get|start|finish|read|write|play|watch|have|do)\b", revised, re.I):
        prefix_start = max(revised.rfind(".", 0, match.start()), revised.rfind("!", 0, match.start()), revised.rfind("?", 0, match.start())) + 1
        before = revised[prefix_start:match.start()]
        if re.search(r"\b(did|does|will|would|can|could|should|must|may|might|let|make|help|to)\b", before, re.I):
            continue
        verb = match.group(2).lower()
        issues.append({"category": "语法", "original": match.group(0), "message": "he / she / it 作主语，谈习惯或事实时，后面的实义动词通常要加 -s 或 -es。", "suggestion": f"这里写成 {match.group(1)} {THIRD_PERSON[verb]}。"})
        edits.append((match.start(2), match.end(2), THIRD_PERSON[verb]))
    revised = _apply_at(revised, edits)

    # articles a/an (a small, conservative list of vowel-initial words)
    edits = []
    for match in re.finditer(r"\b(a)\s+([aeiou][a-z]+)\b", revised):
        if match.group(2).lower() in {"one", "uniform", "university", "useful", "usual", "european", "user"}:
            continue
        issues.append({"category": "语法", "original": match.group(0), "message": "a 和 an 要看后面单词的开头读音。", "suggestion": f"{match.group(2)} 以元音音素开头，这里用 an {match.group(2)}。"})
        edits.append((match.start(1), match.end(1), "an"))
    for match in re.finditer(r"\b(an)\s+([b-df-hj-np-tv-z][a-z]+)\b", revised, re.I):
        if match.group(2).lower() in {"hour", "honest", "honor", "honour", "heir"}:
            continue
        issues.append({"category": "语法", "original": match.group(0), "message": "an 通常放在元音音素开头的词前；这里后面以辅音音素开头。", "suggestion": f"改为 a {match.group(2)}。"})
        edits.append((match.start(1), match.end(1), "a"))
    revised = _apply_at(revised, edits)

    # common spelling slips
    edits = []
    for typo, fix in SPELLING_FIXES.items():
        for match in re.finditer(r"\b" + typo + r"\b", revised, re.I):
            issues.append({"category": "用词", "original": match.group(0), "message": "这里看起来是一个常见拼写错误。", "suggestion": f"{match.group(0)} 应写成 {fix}。"})
            edits.append((match.start(), match.end(), fix))
    revised = _apply_at(revised, edits)

    # Punctuation spacing
    if re.search(r"[,.!?;:](?=[A-Za-z])", revised):
        issues.append({"category": "语法", "original": "缺少空格的标点", "message": "标点后面直接连了下一个英文词。", "suggestion": "英文句号、逗号等后面通常留一个空格，再写下一个词。"})
        revised = re.sub(r"([,.!?;:])(?=[A-Za-z])", r"\1 ", revised)

    # Length and requested content
    min_words, max_words = int(prompt.get("min_words", 0)), int(prompt.get("max_words", 9999))
    if word_count < min_words:
        issues.append({"category": "内容组织", "original": f"{word_count} 词", "message": f"还差 {min_words - word_count} 词才到题目建议的下限；可能少了一个动作、时间或原因。", "suggestion": "不要只凑词。用题目给的句式补一句：做什么、什么时候做、为什么或感觉怎样。"})
    elif word_count > max_words:
        issues.append({"category": "内容组织", "original": f"{word_count} 词", "message": f"比建议上限多 {word_count - max_words} 词，可能重复或加入了多个中心。", "suggestion": "先删去重复的时间、形容词或重复句，保留一条主线。"})
    if prompt.get("connectors") and len(sentences) >= 2 and not connectors:
        issues.append({"category": "句子连接", "original": "", "message": "已经写了多个句子，但还没有用题目建议的连接词来标明先后、原因或转折。", "suggestion": "选一处加入 First, / Then / because / but，注意一个连接词只表达一种关系。"})
    for group in prompt.get("keyword_groups", []):
        if group["label"] not in covered:
            issues.append({"category": "用词", "original": "", "message": f"题目提示的“{group['label']}”还没有在文中体现。", "suggestion": f"试着用你会写的简单词补上这一点，例如题目提示范围：{' / '.join(group['terms'][:4])}。"})

    # Second pass: conservative grammar rules deployed with the offline app.
    # If a rule cannot decide with confidence it stays silent; optional AI is
    # only an additional layer, never required for these checks.
    revised, extra_issues = offline_rules.apply_rules(revised)
    issues.extend(extra_issues)

    def join(category):
        found = [issue["message"] + " 改法：" + issue["suggestion"] for issue in issues if issue["category"] == category]
        return " ".join(found[:3]) if found else "未发现本地规则能识别的明显问题；这不是全面语法鉴定。"

    categories = {
        "grammar": join("语法"),
        "word_choice": join("用词"),
        "cohesion": join("句子连接"),
        "organization": join("内容组织"),
    }
    suggestions = []
    if lower:
        problem_text = " ".join(issue["message"] for issue in issues)
        if any(key in problem_text for key in ("句首字母", "还没有大写")):
            suggestions.append("另写两句你今天做过的事，每句第一个字母大写，表示“我”的 I 无论在哪里都大写。")
        elif "like（喜欢）" in problem_text:
            suggestions.append("用 I like + 动作的 -ing 形式，再写两句关于自己爱好的话；每句只写一个动作。")
        elif "he / she / it 作主语" in problem_text:
            suggestions.append("换一个家人或朋友作主语，用今天学的一个动作再写两句；先想“他/她”，动词别忘了加 -s 或 -es。")
        elif "be 动词后" in problem_text:
            suggestions.append("看一张你正在做事的照片，用 I am + 动作的 -ing 形式写两句，例如 I am reading. 然后再写两句一般事实作对比。")
        elif "a 和 an" in problem_text or "an 通常" in problem_text:
            suggestions.append("从今晚看到的三样东西里选三个名词，各写 a 或 an + 名词；先读一读，再决定用哪个。")
        elif word_count < min_words:
            suggestions.append("保留原来的句子，在结尾补一句“什么时候做”和一句“我的感受”，再数一次是否更接近建议篇幅。")
        elif not connectors and prompt.get("connectors"):
            suggestions.append("保留你原有的句子，只选两句，用 because 或 and 连起来，再读一遍检查前后关系。")
        else:
            suggestions.append("把参考示例读一遍，只借用一个你没有想到的句式，换成你自己的时间、地点或人物写两句，不要整段抄。")
    sentence_feedback = []
    for raw_sentence in re.findall(r"[^.!?]+[.!?]?", original):
        raw_sentence = raw_sentence.strip()
        if not raw_sentence:
            continue
        related = [issue for issue in issues if issue.get("original") and issue["original"] in raw_sentence]
        if related:
            sentence_feedback.append({
                "original": raw_sentence[:500],
                "comment": "；".join(issue["message"] for issue in related[:3])[:500],
                "suggestion": related[0]["suggestion"][:500],
                "revised": "",
            })
        else:
            sentence_feedback.append({
                "original": raw_sentence[:500],
                "comment": "本地规则没有发现这一句有明显错误。先肯定你写出了完整尝试；再自己读一遍，检查是否有主语、谓语和句末标点。这不是全面语法鉴定。",
                "suggestion": "保留这一句，再对照上方检查点读一遍。",
                "revised": "",
            })
    return {
        "source": "local",
        "word_count": word_count,
        "sentence_count": len(sentences),
        "strengths": strengths,
        "sentence_feedback": sentence_feedback,
        "issues": issues,
        "categories": categories,
        "revised_text": revised if revised.strip() != original else None,
        "reference_sample": prompt["sample"],
        "reference_sample_zh": prompt.get("sample_zh", ""),
        "next_step": " ".join(suggestions),
        "offline_rules": offline_rules.rule_inventory(),
    }


@bp.post("/api/writing/check")
def writing_check():
    payload = _payload()
    prompt = content.writing_by_id().get(str(payload.get("prompt_id", "")))
    if not prompt:
        return jsonify({"error": "没有找到这个写作任务。"}), 404
    text = str(payload.get("content", "")).strip()
    if len(text) < 2:
        return jsonify({"error": "先写下至少一两句英文，再提交批改。"}), 400
    if len(text) > 8000:
        return jsonify({"error": "这次短文太长了，请控制在 8000 字符以内。"}), 400
    feedback = _local_writing_feedback(prompt, text)
    conn = db.get_db()
    cur = conn.execute("INSERT INTO writing_submissions(prompt_id, content, feedback_json, created_at) VALUES (?, ?, ?, ?)", (prompt["id"], text, json.dumps(feedback, ensure_ascii=False), db.now()))
    conn.commit()
    return jsonify({"id": cur.lastrowid, "content": text, "feedback": feedback, "ai": None})


def _ai_writing_messages(prompt: dict, text: str) -> list[dict]:
    return [
        {"role": "system", "content": "你是一位严谨、温和的中文英语写作教师，面向成人零基础学习者。全程自然中文。必须先说学生做到了什么，再指出具体错误、原因、正确写法。保留学生原意，不把整篇改成教师自己的文章。只返回 JSON，不要 markdown。JSON 字段：strengths（字符串数组，中文，至少1条）、sentence_feedback（按学生原文顺序逐句点评数组，每项 {original:\"原句\", comment:\"先肯定这句做到什么，再说明具体问题和原因\", suggestion:\"这一句最小改法\", revised:\"改后的英文句子\"}；每句都有一项，原文没有错误也要说明做得好的地方）、issues（数组，每项 {category:\"语法\"|\"用词\"|\"句子连接\"|\"内容组织\", original:\"原文片段\", message:\"问题与原因\", suggestion:\"改法\"}）、categories（对象，四个键 grammar、word_choice、cohesion、organization，各为中文短评）、revised_text（英文修改示例）、next_step（中文一个具体、可独立完成的相近练习，不能只说“多练”，要写清任务和数量）。如果原文已经很好，issues 可以为空数组。"},
        {"role": "user", "content": f"任务：{prompt['prompt']}\n句式提示：{'；'.join(prompt.get('frames', []))}\n建议篇幅：{prompt['min_words']}–{prompt['max_words']} 词\n检查点：{'；'.join(prompt.get('checklist', []))}\n学生原文：\n{text}"},
    ]


def _normalize_ai_writing(value: dict) -> dict:
    strengths = value.get("strengths")
    issues = value.get("issues")
    categories = value.get("categories")
    if not isinstance(strengths, list) or not strengths or not isinstance(categories, dict):
        raise ai.AIError("AI 批改缺少“先肯定”或分类反馈，格式不完整，请重试。")
    if not isinstance(issues, list):
        raise ai.AIError("AI 批改的 issues 不是数组，请重试。")
    sentence_feedback = []
    raw_sentences = value.get("sentence_feedback", [])
    if isinstance(raw_sentences, list):
        for entry in raw_sentences[:30]:
            if isinstance(entry, dict) and str(entry.get("original", "")).strip():
                sentence_feedback.append({
                    "original": str(entry.get("original", ""))[:500],
                    "comment": str(entry.get("comment", ""))[:500],
                    "suggestion": str(entry.get("suggestion", ""))[:500],
                    "revised": str(entry.get("revised", ""))[:500],
                })
    normalized_issues = []
    for item in issues[:8]:
        if isinstance(item, dict):
            normalized_issues.append({"category": str(item.get("category", "语法")), "original": str(item.get("original", "")), "message": str(item.get("message", "")), "suggestion": str(item.get("suggestion", ""))})
    return {
        "source": "ai+local",
        "strengths": [str(x) for x in strengths[:6]],
        "sentence_feedback": sentence_feedback,
        "issues": normalized_issues,
        "categories": {key: str(categories.get(key, "AI 未单独点评；请看上方总评。")) for key in ("grammar", "word_choice", "cohesion", "organization")},
        "revised_text": str(value.get("revised_text", "")).strip() or None,
        "next_step": str(value.get("next_step", "")).strip() or "选一句按建议改一遍，再读给自己听。",
    }


@bp.post("/api/writing/<int:submission_id>/ai")
def writing_ai(submission_id: int):
    conn = db.get_db()
    row = conn.execute("SELECT * FROM writing_submissions WHERE id = ?", (submission_id,)).fetchone()
    if not row:
        return jsonify({"error": "没有找到这份写作记录。"}), 404
    prompt = content.writing_by_id().get(row["prompt_id"])
    if not prompt:
        return jsonify({"error": "原写作任务不存在。"}), 404
    try:
        reply = ai.chat(_ai_writing_messages(prompt, row["content"]), temperature=0.2, max_tokens=5000, timeout=90, purpose="写作精评")
        feedback = _normalize_ai_writing(ai.parse_json(reply))
    except ai.AIError as error:
        return jsonify({"error": str(error), "local_feedback_kept": True}), 400
    conn.execute("UPDATE writing_submissions SET ai_json = ? WHERE id = ?", (json.dumps(feedback, ensure_ascii=False), submission_id))
    conn.commit()
    return jsonify({"ai": feedback})


@bp.get("/api/writings")
def writings_list():
    rows = db.get_db().execute("SELECT * FROM writing_submissions ORDER BY id DESC LIMIT 8").fetchall()
    items = [{"id": row["id"], "prompt_id": row["prompt_id"], "content": row["content"], "feedback": json.loads(row["feedback_json"]), "ai": json.loads(row["ai_json"]) if row["ai_json"] else None, "created_at": row["created_at"]} for row in rows]
    return jsonify({"items": items})


@bp.get("/api/writing-prompts")
def writing_prompt_list():
    """Public writing prompts; answer samples stay in the server-side content."""
    items = []
    for prompt in content.writing_prompts():
        items.append({key: prompt[key] for key in (
            "id", "title", "level", "minutes", "kind", "source", "prompt",
            "scenario", "frames", "checklist", "min_words", "max_words",
        ) if key in prompt})
    return jsonify({"items": items})


# Wrong-answer review and settings


@bp.get("/api/mistakes")
def mistakes_list():
    conn = db.get_db()
    kind = request.args.get("kind", "").strip()
    today = date.today().isoformat()
    if kind:
        rows = conn.execute("SELECT * FROM mistakes WHERE resolved_at IS NULL AND kind = ? ORDER BY CASE WHEN next_review <= ? THEN 0 ELSE 1 END, next_review, id DESC LIMIT 120", (kind, today)).fetchall()
    else:
        rows = conn.execute("SELECT * FROM mistakes WHERE resolved_at IS NULL ORDER BY CASE WHEN next_review <= ? THEN 0 ELSE 1 END, next_review, id DESC LIMIT 120", (today,)).fetchall()
    lookup = content.words_by_id()
    wrong_words = []
    for record in conn.execute("SELECT * FROM vocab_progress WHERE wrong_count > 0 ORDER BY next_review, wrong_count DESC"):
        word = lookup.get(record["word_id"])
        if word:
            wrong_words.append({"word_id": word["id"], "word": word["word"], "meaning": word["meaning"], "tip": word["tip"], "progress": dict(record), "due": (record["next_review"] or "") <= today})
    items = []
    for row in rows:
        item = dict(row)
        item["retry"] = _mistake_retry_meta(item)
        items.append(item)
    return jsonify({"items": items, "wrong_words": wrong_words, "today": today})


def _mistake_retry_meta(row: dict) -> dict:
    """Return the controls needed to actually retry a stored mistake inline."""
    kind, ref = row.get("kind", ""), str(row.get("ref_id", ""))
    try:
        if kind == "grammar":
            lesson_id, number = ref.split("#", 1)
            exercise = content.grammar_by_id()[lesson_id]["exercises"][int(number) - 1]
            meta = {"input": "choice" if exercise["kind"] == "choice" else "text", "prompt": exercise["prompt"]}
            if exercise["kind"] == "choice":
                meta["options"] = exercise["options"]
            else:
                meta["placeholder"] = (
                    "写出应该填的词或词形" if exercise["kind"] == "fill"
                    else "写下改好的完整英文句子"
                )
            return meta
        if kind == "reading":
            passage_id, number = ref.split("#q", 1)
            question = content.reading_by_id()[passage_id]["questions"][int(number) - 1]
            return {"input": "choice", "prompt": question["prompt"], "options": question["options"]}
        if kind == "cloze":
            cloze_id, number = ref.split("#", 1)
            blank = next(b for b in content.cloze_by_id()[cloze_id]["blanks"] if int(b["number"]) == int(number))
            # Do not reveal the original full sentence with the missing word;
            # the prompt above already contains the tested options.
            return {"input": "choice", "prompt": row["prompt"], "options": blank["options"]}
        if kind == "translation":
            item = content.translation_by_id()[ref]
            return {"input": "textarea", "prompt": item["prompt"], "placeholder": "重新写出译文，不必和参考答案一模一样" if item["type"] == "en-zh" else "写下你的完整译文"}
        if kind == "writing":
            return {
                "input": "textarea",
                "prompt": "下面这处写作片段有明确问题。请只改这一处，写出改正后的英文片段：\n" + row.get("prompt", ""),
                "placeholder": "写出改正后的片段；保留原意，不必重写整篇作文",
            }
    except (KeyError, IndexError, TypeError, ValueError, StopIteration):
        pass
    return {"input": "text", "prompt": row.get("prompt", ""), "placeholder": "重新写下答案"}


def _grade_mistake(row: dict, answer) -> dict:
    kind, ref = row["kind"], str(row["ref_id"])
    if kind == "grammar":
        lesson_id, number = ref.split("#", 1)
        exercise = content.grammar_by_id()[lesson_id]["exercises"][int(number) - 1]
        if exercise["kind"] == "choice":
            try:
                picked = int(answer)
            except (TypeError, ValueError):
                picked = -1
            correct = picked == int(exercise["answer"])
            expected = exercise["options"][exercise["answer"]]
        else:
            correct = _norm_sentence(str(answer or "")) in {_norm_sentence(x) for x in exercise["accepted"]}
            expected = exercise["display_answer"]
        return {"correct": correct, "expected": expected, "explanation": exercise["explanation"]}
    if kind == "reading":
        passage_id, number = ref.split("#q", 1)
        question = content.reading_by_id()[passage_id]["questions"][int(number) - 1]
        try:
            picked = int(answer)
        except (TypeError, ValueError):
            picked = -1
        return {"correct": picked == int(question["answer"]), "expected": question["options"][question["answer"]], "explanation": question["explanation"] + " 原文依据：" + question["evidence"]}
    if kind == "cloze":
        cloze_id, number = ref.split("#", 1)
        blank = next(b for b in content.cloze_by_id()[cloze_id]["blanks"] if int(b["number"]) == int(number))
        try:
            picked = int(answer)
        except (TypeError, ValueError):
            picked = -1
        return {"correct": picked == int(blank["answer"]), "expected": blank["options"][blank["answer"]], "explanation": blank["explanation"] + " 线索：" + blank["clue"]}
    if kind == "translation":
        item = content.translation_by_id()[ref]
        graded = _grade_translation(item, str(answer or ""))
        explanation = "关键意思都表达到了。" if graded["correct"] else "还缺这些要点：" + "、".join(graded["missing"])
        return {"correct": graded["correct"], "expected": item["reference"], "explanation": explanation, "score": graded["score"], "missing": graded["missing"]}
    expected = str(row.get("correct_answer", ""))
    return {"correct": _norm_sentence(str(answer or "")) == _norm_sentence(expected), "expected": expected, "explanation": row.get("explanation", "")}


def _record_mistake_review(conn, row, result: str):
    """Update spaced-review state; shared by retry-check and legacy self-report."""
    today = date.today()
    if result == "correct":
        reviews = row["review_count"] + 1
        if reviews >= 2:
            resolved_at = db.now()
            next_review = (today + timedelta(days=14)).isoformat()
            message = "这次又做对了，连续两次正确，已归档；14 天后会安排同类巩固。"
        else:
            resolved_at = None
            next_review = (today + timedelta(days=3)).isoformat()
            message = "这次做对了，已安排 3 天后再回看一次；连续两次做对才归档。"
        conn.execute("UPDATE mistakes SET review_count = ?, resolved_at = ?, next_review = ? WHERE id = ?", (reviews, resolved_at, next_review, row["id"]))
    else:
        reviews, resolved_at = 0, None
        next_review = (today + timedelta(days=1)).isoformat()
        message = "这次还没对上。已安排明天再复习，先看解析，再在框里写一次正确形式。"
        conn.execute("UPDATE mistakes SET review_count = 0, resolved_at = NULL, next_review = ? WHERE id = ?", (next_review, row["id"]))
    conn.commit()
    return {"review_count": reviews, "resolved_at": resolved_at, "next_review": next_review, "resolved": bool(resolved_at), "message": message}


@bp.post("/api/mistakes/<int:mistake_id>/check")
def mistake_check(mistake_id: int):
    """Grade an actual inline retry (choice or typed answer), then schedule review."""
    payload = _payload()
    if "answer" not in payload or str(payload.get("answer", "")).strip() == "":
        return jsonify({"error": "先在这个错题框里写下答案，再检查。"}), 400
    conn = db.get_db()
    row = conn.execute("SELECT * FROM mistakes WHERE id = ?", (mistake_id,)).fetchone()
    if not row:
        return jsonify({"error": "没有找到这道错题。"}), 404
    if row["resolved_at"]:
        return jsonify({"error": "这道题已经归档。刷新后会看到剩余错题。"}), 400
    try:
        graded = _grade_mistake(dict(row), payload.get("answer"))
    except (KeyError, IndexError, TypeError, ValueError, StopIteration):
        return jsonify({"error": "这道题的原始记录无法读取，请刷新错题列表后再试。"}), 400
    if row["kind"] == "translation":
        conn.execute("INSERT INTO translation_history(item_id, answer, score, created_at) VALUES (?, ?, ?, ?)", (row["ref_id"], str(payload.get("answer", "")).strip(), graded.get("score", 0), db.now()))
        conn.commit()
    db.log_attempt(row["kind"], row["ref_id"] + "@review", graded["correct"])
    scheduled = _record_mistake_review(conn, row, "correct" if graded["correct"] else "wrong")
    return jsonify({**graded, **scheduled})


@bp.post("/api/mistakes/<int:mistake_id>/review")
def mistake_review(mistake_id: int):
    payload = _payload()
    result = payload.get("result")
    if result not in {"correct", "wrong"}:
        return jsonify({"error": "请选择“重做对了”或“仍不会”。"}), 400
    conn = db.get_db()
    row = conn.execute("SELECT * FROM mistakes WHERE id = ?", (mistake_id,)).fetchone()
    if not row:
        return jsonify({"error": "没有找到这道错题。"}), 404
    scheduled = _record_mistake_review(conn, row, result)
    return jsonify({"message": scheduled["message"], **scheduled})


@bp.get("/api/settings/ai")
def settings_get():
    cfg = ai.config()
    cfg["connection"] = ai.live_connection(bool(request.args.get("refresh")))
    return jsonify({"ai": cfg, "usage": ai.usage_summary(), "balance": ai.balance_info(bool(request.args.get("refresh"))) })


@bp.get("/api/settings/ai/live")
def settings_live():
    cfg = ai.config()
    return jsonify({"configured": cfg["configured"], "model": cfg["model"], "connection": ai.live_connection(bool(request.args.get("refresh")))})


@bp.post("/api/settings/ai")
def settings_save():
    payload = _payload()
    try:
        cfg = ai.save_config(str(payload.get("base_url", "")), str(payload.get("model", "")), payload.get("api_key") if "api_key" in payload else None, bool(payload.get("clear_key")))
    except ai.AIError as error:
        return jsonify({"error": str(error)}), 400
    return jsonify({"ai": cfg, "message": "已保存在本机。" + (" 环境变量正在覆盖部分设置。" if cfg["env_override"] else "")})


@bp.post("/api/settings/ai/clear-key")
def settings_clear_key():
    return jsonify({"ai": ai.save_config(str(ai.config()["base_url"]), str(ai.config()["model"]), clear_key=True), "message": "已清除应用里保存的密钥；环境变量若设置了密钥仍会生效。"})


@bp.post("/api/settings/ai/test")
def settings_test():
    try:
        result = ai.test_connection()
    except ai.AIError as error:
        ai.record_test_failure(str(error))
        return jsonify({"error": str(error)}), 400
    return jsonify({**result, "ai": result.get("config")})


@bp.post("/api/ai/ask")
def ai_ask():
    """Optional floating Q&A. It never pretends to answer without a model."""
    payload = _payload()
    question = str(payload.get("question") or "").strip()
    if not question:
        return jsonify({"error": "先写下你想问的问题。"}), 400
    if len(question) > 800:
        return jsonify({"error": "问题太长了，请缩短到 800 字以内；可以只问一个具体的点。"}), 400
    if not ai.config()["configured"]:
        return jsonify({"error": "还没有配置 AI 模型。请先到设置填写服务地址和模型；不配置时，全部本地练习、批改和记录仍然可用。", "needs_setup": True}), 400
    context = str(payload.get("context") or "").strip()[:180]
    history = payload.get("history") if isinstance(payload.get("history"), list) else []
    cleaned_history = []
    for item in history[-4:]:
        if not isinstance(item, dict) or item.get("role") not in {"user", "assistant"}:
            continue
        content = str(item.get("content") or "").strip()
        if content:
            cleaned_history.append({"role": item["role"], "content": content[:900]})
    messages = [
        {"role": "system", "content": "你是“叁拾英语”的中文答疑老师，面向英语起步的成年人。直接用清楚、自然的中文回答，术语先用中文解释再给一句简单英文例句。只讲跟当前问题有关的一小点，必要时给一个很短的小练习，不一次灌输大量语法，不编造用户原书的页码或章节。不清楚时直说，不确定出处就标为“补充讲解”。回答控制在 300 字左右。若问题要求与英语学习无关，简短说明你只帮助英语学习。"},
    ]
    if context:
        messages.append({"role": "system", "content": f"学习者当前页面的可见主题（仅供理解问题，不要照抄）：{context}"})
    messages.extend(cleaned_history)
    messages.append({"role": "user", "content": question})
    try:
        reply = ai.chat(messages, temperature=0.3, max_tokens=1800, timeout=60, purpose="随手答疑")
    except ai.AIError as error:
        return jsonify({"error": str(error)}), 400
    return jsonify({"reply": reply})
