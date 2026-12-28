"""Short diagnostic, adaptive 60-day plan, and today/progress views."""

from __future__ import annotations

import json
from datetime import date, datetime, timedelta

from flask import Blueprint, jsonify, request

from . import content, db, studio

bp = Blueprint("planner", __name__)

ALLOWED_TARGETS = (30, 50, 70, 90, 115)
MODULE_DEFAULTS = {"vocabulary": 20, "grammar": 20, "reading": 20, "cloze": 25, "translation": 20, "writing": 25}
MODULE_MINUTES = {
    "vocabulary": (10, 15, 20, 25), "grammar": (15, 20, 25), "reading": (10, 15, 20, 25),
    "cloze": (15, 20, 25), "translation": (10, 15, 20, 25), "writing": (20, 25),
}
MODULE_LABELS = {"vocabulary": "高频词", "grammar": "语法", "reading": "阅读", "cloze": "完形", "translation": "翻译", "writing": "写作"}
MODULE_COUNT_RANGES = {
    "vocabulary": (1, 3), "grammar": (1, 3), "reading": (0, 3),
    "cloze": (0, 2), "translation": (0, 2), "writing": (0, 2),
}
MODULE_COUNT_DEFAULTS = {
    "vocabulary": {"min": 1, "max": 1}, "grammar": {"min": 1, "max": 1},
    "reading": {"min": 0, "max": 1}, "cloze": {"min": 0, "max": 1},
    "translation": {"min": 0, "max": 1}, "writing": {"min": 0, "max": 1},
}


def _module_counts() -> dict:
    """Per-module daily block count bounds. The daily time ceiling still wins."""
    try:
        stored = json.loads(db.setting("module_counts", "{}") or "{}")
    except (TypeError, ValueError):
        stored = {}
    result = {}
    for kind, (low, high) in MODULE_COUNT_RANGES.items():
        value = stored.get(kind, {}) if isinstance(stored, dict) else {}
        bounds = MODULE_COUNT_DEFAULTS[kind]
        try:
            lower, upper = int(value.get("min", bounds["min"])), int(value.get("max", bounds["max"]))
        except (TypeError, ValueError, AttributeError):
            lower, upper = bounds["min"], bounds["max"]
        if not (low <= lower <= upper <= high):
            lower, upper = bounds["min"], bounds["max"]
        result[kind] = {"min": lower, "max": upper}
    return result
TRACK_LABELS = {0: "起步", 1: "巩固", 2: "提升"}
TRACK_OVERRIDES = {"auto", "foundation", "consolidate", "challenge"}
GRAMMAR_ORDER = {
    0: ["g01", "g02", "g03", "g04", "g05", "g06", "g07", "g08", "g09", "g10", "g11"],
    1: ["g02", "g03", "g04", "g05", "g06", "g07", "g08", "g09", "g10", "g11", "g01"],
    2: ["g03", "g04", "g06", "g07", "g08", "g09", "g10", "g11", "g05", "g01", "g02"],
}
READING_ORDER = {
    0: ["r1", "r2", "r3", "r4", "r5", "r6"],
    1: ["r1", "r2", "r3", "r4", "r5", "r6"],
    2: ["r2", "r3", "r4", "r5", "r6", "r1"],
}


def _norm(value) -> str:
    return "".join(ch for ch in str(value or "").lower() if ch.isalnum())


def _diagnostic_questions():
    return content.load("diagnostic")


def _is_correct(question: dict, answer) -> bool:
    if answer is None or answer == "__unknown__":
        return False
    if question["type"] == "choice":
        try:
            return int(answer) == int(question["answer"])
        except (TypeError, ValueError):
            return False
    normal = _norm(answer)
    return bool(normal) and normal in {_norm(x) for x in question.get("accept", [])}


def _public_question(question: dict) -> dict:
    public = {key: question[key] for key in ("id", "type", "prompt", "options", "passage", "placeholder") if key in question}
    return public


def _score_diagnostic(answers: dict, skipped: set[str]) -> dict:
    bank = _diagnostic_questions()
    domains = []
    missing = []
    for domain in bank["domains"]:
        if domain["id"] in skipped:
            domains.append({"id": domain["id"], "title": domain["title"], "status": "skipped", "correct": 0, "total": len(domain["questions"]), "score": None})
            continue
        correct = 0
        for question in domain["questions"]:
            if question["id"] not in answers:
                missing.append(question["id"])
            elif _is_correct(question, answers.get(question["id"])):
                correct += 1
        total = len(domain["questions"])
        domains.append({"id": domain["id"], "title": domain["title"], "status": "tested", "correct": correct, "total": total, "score": round(correct / total, 3)})
    if missing:
        raise ValueError("还有一些题没有作答，也没有选择暂不测。")
    tested = [item for item in domains if item["status"] == "tested"]
    answered_total = sum(item["total"] for item in tested)
    answered_correct = sum(item["correct"] for item in tested)
    ratio = answered_correct / answered_total if answered_total else 0.0
    if len(tested) < 3 or ratio < 0.45:
        track = 0
    elif ratio < 0.75:
        track = 1
    else:
        track = 2
    skipped_titles = [item["title"] for item in domains if item["status"] == "skipped"]
    reason = f"这次答对 {answered_correct}/{answered_total} 道已作答的题，暂定按“{TRACK_LABELS[track]}节奏”开始。"
    if skipped_titles:
        reason += " 暂未测：" + "、".join(skipped_titles) + "；计划会保留对应基础，不表示已经掌握。"
    return {
        "track": track,
        "track_label": TRACK_LABELS[track],
        "correct": answered_correct,
        "total": answered_total,
        "ratio": round(ratio, 3),
        "domains": domains,
        "reason": reason,
        "scored_at": db.now(),
    }


def _block(day_no: int, slot: int, kind: str, title: str, minutes: int, **extra) -> dict:
    return {"id": f"d{day_no}-b{slot}", "type": kind, "title": title, "minutes": minutes, "done": False, "completed_at": None, **extra}


def generate_plan(track: int, daily_minutes: int = 115) -> list[dict]:
    """Return 60 deterministic small-block study days, summing to at most 115 minutes."""
    words_meta = content.words_data()["sets"]
    grammar = content.grammar_by_id()
    readings = content.reading_by_id()
    translations = content.translation_by_id()
    writings = content.writing_by_id()
    # Daily plans use the four shipped prompts; generated review variants are
    # registered into the same cache with other ids and must not shift this cycle.
    writing_ids = [f"w{i}" for i in range(1, 5) if f"w{i}" in writings] or list(writings)
    clozes = content.cloze_by_id()
    # The handwritten library is c1–c3.  Dynamic extra units may share the
    # same in-memory cache, so never derive shipped IDs by counting the merged
    # list (that produced a missing c4 on a real learner database).
    cloze_ids = [f"c{i}" for i in range(1, 4) if f"c{i}" in clozes] or [k for k in clozes if k.startswith("c")]
    days = []
    for day_no in range(1, 61):
        stage = 0 if day_no <= 12 else 1 if day_no <= 28 else 2 if day_no <= 44 else 3
        focus = [
            "字母音感、日常高频词与一般现在时",
            "常见时态、连接词与完整短句",
            "四级高频词、拆句与短篇完形",
            "阅读、翻译、写作的综合与错题回收",
        ][stage]
        cycle = (day_no - 1) % 18
        set_names = ["basic", "daily", "core"]
        word_set = set_names[cycle // 6]
        word_mode = "learn" if cycle % 6 < 4 else "review"
        word_title = ("认识新词" if word_mode == "learn" else "隔天回看") + "：" + words_meta[word_set]["title"]
        grammar_id = GRAMMAR_ORDER[track][(day_no - 1) % len(GRAMMAR_ORDER[track])]
        reading_id = READING_ORDER[track][((day_no - 1) // 2) % len(READING_ORDER[track])]
        translation_id = f"t{((day_no - 1) % 12) + 1:02d}"
        blocks = [
            _block(day_no, 1, "review", "先复习：到期词汇与错题", 10, ref="due"),
            _block(day_no, 2, "vocab", word_title, 20, ref=word_set, mode=word_mode),
            _block(day_no, 3, "grammar", "语法：" + grammar[grammar_id]["title"], 20, ref=grammar_id, mode="learn" if day_no % 3 == 1 else "review"),
            _block(day_no, 4, "reading", "阅读：" + readings[reading_id]["title"], 20, ref=reading_id),
            _block(day_no, 5, "translation", "翻译：" + translations[translation_id]["short_title"], 20, ref=translation_id),
        ]
        if day_no % 2 == 1:
            writing_id = writing_ids[(day_no // 2) % len(writing_ids)]
            blocks.append(_block(day_no, 6, "writing", "写作：" + writings[writing_id]["title"], 25, ref=writing_id, mode="imitate" if stage == 0 else "short"))
        else:
            cloze_id = cloze_ids[(day_no // 2 - 1) % len(cloze_ids)]
            blocks.append(_block(day_no, 6, "cloze", "完形：" + clozes[cloze_id]["title"], 25, ref=cloze_id))
        # Every track starts with review, words and one grammar point. Higher
        # tracks earn reading first and then add translation/writing one at a
        # time; no learner meets six substantial skill blocks on day one.
        core = blocks[:3]
        reading = blocks[3:4]
        translation = blocks[4:5]
        writing_or_cloze = blocks[5:6]
        if track == 0:
            if day_no <= 6:
                blocks = core
                focus = "先把高频词和句子骨架练稳；短阅读稍后加入"
            elif day_no <= 12:
                blocks = core + reading
                focus = "加入很短的阅读；先求读懂，不赶题量"
            elif day_no <= 20:
                blocks = core + reading + (writing_or_cloze if day_no % 2 == 1 else [])
                focus = "加入仿写；翻译与完形稍后加入"
            elif day_no <= 28:
                blocks = core + reading + (writing_or_cloze if day_no % 2 == 1 else translation)
                focus = "在阅读和仿写之外，隔天加入一次翻译小练"
            else:
                focus = "逐步把阅读、翻译、写作和完形放进同一套小节奏"
        elif track == 1:
            if day_no <= 3:
                blocks = core + reading
                focus = "先用短阅读练稳词汇和句型；翻译、写作稍后加入"
            elif day_no <= 8:
                blocks = core + reading + (writing_or_cloze if day_no % 2 == 1 else translation)
                focus = "阅读之外，交替加入翻译或仿写"
            else:
                focus = "在稳定节奏上逐步加入完形，所有题型轮换巩固"
        else:
            if day_no <= 2:
                blocks = core + reading
                focus = "起步节奏不放慢；先用短阅读练准理解并有依据地回答"
            elif day_no <= 4:
                blocks = core + reading + (writing_or_cloze if day_no % 2 == 1 else translation)
                focus = "交替加入翻译或仿写，一次只加一种新任务"
            else:
                focus = "逐步把阅读、翻译、写作和完形放进同一套小节奏"
        days.append({
            "day_no": day_no,
            "title": f"第 {day_no} 天 · {TRACK_LABELS[track]}节奏",
            "focus": focus,
            "target_minutes": daily_minutes,
            "blocks": blocks,
        })
    return days


def _profile() -> dict:
    return dict(db.get_db().execute("SELECT * FROM profile WHERE id = 1").fetchone())


def _module_minutes() -> dict:
    try:
        stored = json.loads(db.setting("module_minutes", "{}") or "{}")
    except (TypeError, ValueError):
        stored = {}
    return {kind: int(stored[kind]) if kind in stored and int(stored[kind]) in options else MODULE_DEFAULTS[kind] for kind, options in MODULE_MINUTES.items()}


def _fit_duration(kind: str, preferred: int, available: int) -> int | None:
    """Keep the chosen duration; a task that no longer fits is deferred, never shortened."""
    return preferred if 0 < preferred <= available else None


def _learning_settings(conn=None) -> dict:
    conn = conn or db.get_db()
    profile = dict(conn.execute("SELECT * FROM profile WHERE id = 1").fetchone())
    pace = studio.pace_level()
    return {
        "pace_level": pace, "paces": [{"level": k, **v} for k, v in studio.PACES.items()],
        "modules": _module_minutes(),
        "module_options": {k: list(v) for k, v in MODULE_MINUTES.items()},
        "module_labels": MODULE_LABELS, "daily_minutes": int(profile["daily_minutes"]),
        "module_counts": _module_counts(),
        "module_count_ranges": {k: list(v) for k, v in MODULE_COUNT_RANGES.items()},
        "targets": list(ALLOWED_TARGETS), "track_override": profile["track_override"],
    }


def _latest_diagnostic():
    return db.get_db().execute("SELECT * FROM diagnostics ORDER BY id DESC LIMIT 1").fetchone()


def _decode_day(row) -> dict:
    item = dict(row)
    if "blocks" in item and "blocks_json" not in item:
        item.setdefault("meta", {})
        return item
    item["blocks"] = json.loads(item.pop("blocks_json"))
    return item


def _included(blocks: list[dict], target: int) -> list[dict]:
    """Priority prefix. Already completed blocks remain visible even after a lighter target."""
    chosen = []
    spent = 0
    counts = _module_counts()
    for block in blocks:
        if block.get("done"):
            chosen.append(block)
            spent += int(block["minutes"])
            continue
        kind = {"vocab": "vocabulary"}.get(block.get("type"), block.get("type"))
        if kind in counts and counts[kind]["max"] == 0:
            continue
        if spent + int(block["minutes"]) <= target:
            chosen.append(block)
            spent += int(block["minutes"])
    return chosen


def _adaptive_state(conn) -> dict:
    """Summarize recent pace from observed work, not from how many calendar days passed."""
    today = date.today()
    cutoff = (today - timedelta(days=2)).isoformat()
    done_dates = []
    for row in conn.execute("SELECT blocks_json FROM plan_days"):
        for block in json.loads(row["blocks_json"]):
            if block.get("done") and block.get("completed_at"):
                stamp = str(block["completed_at"])[:10]
                if stamp >= cutoff:
                    done_dates.append(stamp)
    for row in conn.execute("SELECT completed_at FROM bonus_completions"):
        stamp = str(row["completed_at"])[:10]
        if stamp >= cutoff:
            done_dates.append(stamp)
    recent_attempts = [dict(row) for row in conn.execute(
        "SELECT correct, total FROM attempts WHERE substr(created_at, 1, 10) >= ? ORDER BY id DESC LIMIT 80",
        (cutoff,),
    )]
    attempts = sum(int(row["total"] or 0) for row in recent_attempts)
    correct = sum(int(row["correct"] or 0) for row in recent_attempts)
    accuracy = round(correct / attempts, 3) if attempts else None
    active_dates = sorted(set(done_dates))
    evidence = len(done_dates)
    avg = round(evidence / len(active_dates), 2) if active_dates else 0
    # Observed speed: total only real study seconds attached to blocks, so a
    # paused tab or idle launcher never counts as fast learning.
    time_rows = conn.execute(
        "SELECT block_id, SUM(seconds) AS secs FROM study_time WHERE block_id IS NOT NULL AND substr(created_at, 1, 10) >= ? GROUP BY block_id", (cutoff,)
    ).fetchall()
    timed = [int(r["secs"] or 0) for r in time_rows if int(r["secs"] or 0) >= 20]
    timed_blocks = len(timed)
    avg_seconds_per_block = round(sum(timed) / timed_blocks) if timed_blocks else None
    level = "normal"
    # A learner can demonstrate readiness within one evening: several finished
    # blocks plus a solid run of correct answers is enough to unlock enrichment
    # without waiting for several calendar days to pass.  Merely clicking
    # "finish" without answering does not trigger acceleration.
    strong_run = attempts >= 12 and accuracy is not None and accuracy >= 0.85 and evidence >= 3
    sustained_fast = evidence >= 6 and avg >= 4 and accuracy is not None and accuracy >= 0.8
    fast_by_speed = evidence >= 3 and timed_blocks >= 3 and avg_seconds_per_block is not None and avg_seconds_per_block <= 10 * 60 and accuracy is not None and accuracy >= 0.85
    if strong_run or sustained_fast or fast_by_speed:
        level = "fast"
    elif attempts >= 8 and ((accuracy is not None and accuracy < 0.68) or (len(active_dates) >= 2 and avg <= 1.5 and accuracy is not None and accuracy < 0.8)):
        level = "slow"
    labels = {"fast": "提速拓展", "normal": "稳步推进", "slow": "放慢巩固"}
    speed_note = f"计时小节平均用时约 {max(1, round(avg_seconds_per_block / 60))} 分钟。" if avg_seconds_per_block is not None else ""
    if level == "fast":
        reason = f"最近 3 天完成 {evidence} 个小节，近 {attempts} 次作答正确率 {round((accuracy or 0) * 100)}%。{speed_note}掌握得稳，今天在不超过上限的前提下补阅读、翻译、完形或写作拓展。"
    elif level == "slow":
        reason = f"最近 {attempts} 次作答正确率 {round((accuracy or 0) * 100)}%（或进度变慢且还没稳）。今天减到约 50 分钟内的核心小节，不加拓展；先补错题、放慢节奏。"
    else:
        reason = "按稳定节奏推进：先完成原计划；若当天还留有额度，最多加入 2 个巩固或拓展小节，不会超过每日上限。"
    if speed_note and level != "fast":
        reason += f" 最近计时小节平均用时约 {max(1, round(avg_seconds_per_block / 60))} 分钟，继续按正确率而非赶速度来调节。"
    return {"level": level, "label": labels[level], "reason": reason, "recent_blocks": evidence, "active_days": len(active_dates), "avg_blocks_per_active_day": avg, "recent_attempts": attempts, "recent_accuracy": accuracy, "timed_blocks": timed_blocks, "avg_seconds_per_block": avg_seconds_per_block}


def _effective_target(minutes: int, state: dict) -> int:
    """Core time for today; a struggling learner gets a smaller required set."""
    return min(int(minutes), 50) if state["level"] == "slow" else int(minutes)


def _adaptive_extras(day: dict, conn, state: dict) -> list[dict]:
    """Add a few deterministic enrichment blocks when the learner has room and evidence of readiness."""
    # Automatic enrichment needs evidence. Custom lower bounds are handled
    # separately below and still apply in slow/fresh modes.
    enrich = state["level"] == "fast" or (state["level"] == "normal" and state["recent_blocks"] >= 1)
    day_no, target = int(day["day_no"]), int(day["target_minutes"])
    base = _included(day["blocks"], target)
    # Do not reopen a finished past day just to add enrichment. The current
    # frontier (or a day whose enrichment is already in progress) gets extras.
    done_ids = {row["block_id"] for row in conn.execute("SELECT block_id FROM bonus_completions WHERE day_no = ?", (day_no,))}
    if not any(not block.get("done") for block in base) and not done_ids:
        return []
    base_total = sum(int(block["minutes"]) for block in base)
    # Do not make a short target longer in the name of adaptation. Normal
    # learners get a small stretch ceiling; fast learners may use their full cap.
    if state["level"] == "fast":
        ceiling, max_extras = target, 12
    else:
        ceiling, max_extras = min(target, 95), 12
    if base_total >= ceiling:
        return []
    result = _latest_diagnostic()
    diagnostic_track = json.loads(result["result_json"])["track"] if result else 0
    override = _profile().get("track_override", "auto")
    track = diagnostic_track if override == "auto" else {"foundation": 0, "consolidate": 1, "challenge": 2}[override]
    order = GRAMMAR_ORDER[track]
    current_grammar = next((b.get("ref") for b in day["blocks"] if b.get("type") == "grammar"), None)
    next_grammar = order[(order.index(current_grammar) + 1) % len(order)] if current_grammar in order else order[0]
    reading_id = READING_ORDER[track][((day_no - 1) // 2) % len(READING_ORDER[track])]
    translation_id = f"t{((day_no - 1) % 12) + 1:02d}"
    production = (("writing", f"w{((day_no // 2) % len(content.writing_by_id())) + 1}") if day_no % 2 == 1 else ("cloze", f"c{((day_no // 2 - 1) % len(content.cloze_by_id())) + 1}"))
    base_types = {b["type"] for b in day["blocks"]}
    preferred = _module_minutes()
    candidates = []
    if "reading" not in base_types:
        item = content.reading_by_id()[reading_id]
        candidates.append(_block(day_no, 20, "reading", "加餐阅读：" + item["title"], preferred["reading"], ref=reading_id, adaptive=True))
    grammar = content.grammar_by_id().get(next_grammar)
    if grammar:
        candidates.append(_block(day_no, 21, "grammar", "拓展语法：" + grammar["title"], preferred["grammar"], ref=next_grammar, mode="learn", adaptive=True))
    if production[0] not in base_types:
        if production[0] == "writing":
            item = content.writing_by_id()[production[1]]
            candidates.append(_block(day_no, 22, "writing", "加餐写作：" + item["title"], preferred["writing"], ref=production[1], mode="imitate", adaptive=True))
        else:
            item = content.cloze_by_id()[production[1]]
            candidates.append(_block(day_no, 23, "cloze", "加餐完形：" + item["title"], preferred["cloze"], ref=production[1], adaptive=True))
    if "translation" not in base_types:
        item = content.translation_by_id()[translation_id]
        candidates.append(_block(day_no, 24, "translation", "加餐翻译：" + item["short_title"], preferred["translation"], ref=translation_id, extra=True, adaptive=True))
    # For normal pace prefer comprehension and a preview of the next grammar
    # point; fast pace gets the same pool but fills its full budget.
    if state["level"] == "fast":
        priority = {"reading": 0, "writing": 1, "cloze": 1, "translation": 2, "grammar": 3}
        candidates.sort(key=lambda block: priority.get(block["type"], 9))
    done = {row["block_id"] for row in conn.execute("SELECT block_id FROM bonus_completions WHERE day_no = ?", (day_no,))}
    selected, spent = [], base_total
    for candidate in candidates:
        cand_kind = {"vocab": "vocabulary"}.get(candidate["type"], candidate["type"])
        limits = _module_counts()
        base_same = sum(1 for block in base if {"vocab": "vocabulary"}.get(block.get("type"), block.get("type")) == cand_kind)
        # Missing-type enrichment is automatic only when adaptive evidence is
        # available, or when the user asked for a minimum above the base count.
        if not enrich and base_same >= limits[cand_kind]["min"]:
            continue
        if len(selected) >= max_extras:
            break
        duration = _fit_duration(candidate["type"], preferred[candidate["type"]], ceiling - spent)
        if duration is None:
            continue
        candidate = dict(candidate)
        candidate["minutes"] = duration
        candidate["done"] = candidate["id"] in done
        candidate["completed_at"] = None
        if candidate["done"]:
            row = conn.execute("SELECT completed_at FROM bonus_completions WHERE day_no = ? AND block_id = ?", (day_no, candidate["id"])).fetchone()
            candidate["completed_at"] = row["completed_at"] if row else db.now()
        selected.append(candidate)
        spent += int(candidate["minutes"])

    # User-defined per-module daily count bounds. The upper bound is a ceiling
    # even for adaptive enrichment; the lower bound is attempted after the
    # normal plan, but never by exceeding the day's time ceiling.
    limits = _module_counts()
    def canonical(kind):
        return "vocabulary" if kind == "vocab" else kind
    selected = [block for block in selected if sum(1 for b in base if canonical(b.get("type")) == canonical(block.get("type"))) < limits[canonical(block.get("type"))]["max"]]
    for type_index, (kind, bounds) in enumerate(limits.items()):
        desired = bounds["max"] if enrich else bounds["min"]
        count = sum(1 for block in base + selected if canonical(block.get("type")) == kind)
        occurrence = 0
        while count < desired and spent < ceiling:
            template = next((block for block in base + selected if canonical(block.get("type")) == kind), None)
            if template is None:
                break
            minutes = preferred[kind]
            if spent + minutes > ceiling:
                break
            slot = 30 + type_index * 3 + occurrence
            clone = _block(day_no, slot, template.get("type", kind), "巩固：" + template.get("title", MODULE_LABELS.get(kind, kind)), minutes,
                           ref=template.get("ref"), adaptive=True, consolidated=True)
            for key in ("mode", "extra", "vocab_mode"):
                if key in template:
                    clone[key] = template[key]
            clone["done"] = clone["id"] in done
            if clone["done"]:
                row = conn.execute("SELECT completed_at FROM bonus_completions WHERE day_no = ? AND block_id = ?", (day_no, clone["id"])).fetchone()
                clone["completed_at"] = row["completed_at"] if row else db.now()
            selected.append(clone)
            spent += minutes
            count += 1
            occurrence += 1
    return selected


def _assigned_for_day(day: dict, conn, state: dict | None = None) -> tuple[list[dict], list[dict]]:
    state = state or _adaptive_state(conn)
    target = _effective_target(day["target_minutes"], state)
    base = _included(day["blocks"], target)
    extras = _adaptive_extras(day, conn, state)
    return base, extras


def _today_row(conn=None):
    conn = conn or db.get_db()
    state = _adaptive_state(conn)
    for row in conn.execute("SELECT * FROM plan_days ORDER BY day_no"):
        day = _decode_day(row)
        target = _effective_target(day["target_minutes"], state)
        assigned = _included(day["blocks"], target)
        if any(not block.get("done") for block in assigned):
            return day
    return None


def progress_stats() -> dict:
    conn = db.get_db()
    adaptive = _adaptive_state(conn)
    attempts = conn.execute("SELECT COUNT(*) n, COALESCE(SUM(total),0) total, COALESCE(SUM(correct),0) correct FROM attempts").fetchone()
    total = attempts["total"] or 0
    seconds = conn.execute("SELECT COALESCE(SUM(seconds),0) FROM study_time").fetchone()[0]
    days = conn.execute("SELECT COUNT(*) FROM plan_days").fetchone()[0]
    completed_days = 0
    for row in conn.execute("SELECT day_no, blocks_json, target_minutes FROM plan_days ORDER BY day_no"):
        blocks = json.loads(row["blocks_json"])
        # Exclude blocks intentionally left unassigned on a shorter day.
        target = _effective_target(row["target_minutes"], adaptive)
        assigned = _included(blocks, target)
        if assigned and all(block.get("done") for block in assigned):
            completed_days += 1
    words = conn.execute(
        "SELECT SUM(CASE WHEN streak >= 2 THEN 1 ELSE 0 END) mastered, "
        "SUM(CASE WHEN wrong_count > 0 THEN 1 ELSE 0 END) wrong, "
        "SUM(CASE WHEN next_review IS NOT NULL AND next_review <= date('now','localtime') THEN 1 ELSE 0 END) due "
        "FROM vocab_progress"
    ).fetchone()
    grammar = conn.execute("SELECT COUNT(*) FROM grammar_progress WHERE completed_at IS NOT NULL").fetchone()[0]
    mistakes_due = conn.execute("SELECT COUNT(*) FROM mistakes WHERE resolved_at IS NULL AND next_review <= ?", (date.today().isoformat(),)).fetchone()[0]
    mistakes_open = conn.execute("SELECT COUNT(*) FROM mistakes WHERE resolved_at IS NULL").fetchone()[0]
    mistakes_all = conn.execute("SELECT COUNT(*) n, COALESCE(SUM(CASE WHEN resolved_at IS NOT NULL THEN 1 ELSE 0 END), 0) archived FROM mistakes").fetchone()
    next_words = conn.execute("SELECT MIN(next_review) FROM vocab_progress WHERE next_review >= ?", (date.today().isoformat(),)).fetchone()[0]
    next_mistake = conn.execute("SELECT MIN(next_review) FROM mistakes WHERE resolved_at IS NULL AND next_review >= ?", (date.today().isoformat(),)).fetchone()[0]
    future = [value for value in (next_words, next_mistake) if value]
    recent = [dict(row) for row in conn.execute("SELECT kind, ref_id, correct, total, created_at FROM attempts ORDER BY id DESC LIMIT 12")]
    days_with_time = conn.execute("SELECT COUNT(DISTINCT date(created_at)) FROM study_time WHERE seconds > 0").fetchone()[0]
    kind_names = {"vocab": "高频词", "grammar": "语法", "reading": "阅读", "cloze": "完形", "translation": "翻译", "writing": "写作"}
    by_kind = []
    for key, label in kind_names.items():
        row = conn.execute("SELECT COUNT(*) n, COALESCE(SUM(total),0) total, COALESCE(SUM(correct),0) correct FROM attempts WHERE kind = ?", (key,)).fetchone()
        time_key = "vocabulary" if key == "vocab" else key
        secs = conn.execute("SELECT COALESCE(SUM(seconds),0) FROM study_time WHERE kind = ?", (time_key,)).fetchone()[0]
        by_kind.append({"key": time_key, "label": label, "attempts": int(row["n"] or 0), "questions": int(row["total"] or 0), "correct": int(row["correct"] or 0), "accuracy": round((row["correct"] or 0) / row["total"], 3) if row["total"] else None, "seconds": int(secs or 0)})
    daily = [dict(row) for row in conn.execute("SELECT date(created_at) day, COALESCE(SUM(seconds),0) seconds, COUNT(*) sessions FROM study_time WHERE seconds > 0 GROUP BY date(created_at) ORDER BY day DESC LIMIT 30").fetchall()][::-1]
    # Merge attempts and review-focused time for the seven visible modules.
    review_secs = conn.execute("SELECT COALESCE(SUM(seconds),0) FROM study_time WHERE kind = 'review'").fetchone()[0]
    for item in by_kind:
        item["seconds"] = int(item["seconds"] or 0)
    return {
        "total_seconds": int(seconds),
        "attempts": int(total),
        "correct": int(attempts["correct"] or 0),
        "accuracy": round((attempts["correct"] or 0) / total, 3) if total else None,
        "plan_days": int(days),
        "completed_days": int(completed_days),
        "mastered_words": int(words["mastered"] or 0),
        "wrong_words": int(words["wrong"] or 0),
        "due_words": int(words["due"] or 0),
        "due_mistakes": int(mistakes_due or 0),
        "open_mistakes": int(mistakes_open or 0),
        "total_mistakes": int(mistakes_all["n"] or 0),
        "archived_mistakes": int(mistakes_all["archived"] or 0),
        "grammar_completed": int(grammar or 0),
        "next_review": min(future) if future else None,
        "days_with_time": int(days_with_time or 0),
        "recent": recent,
        "by_kind": by_kind,
        "daily": daily,
        "review_seconds": int(review_secs or 0),
    }


def progress_card() -> dict:
    conn = db.get_db()
    today = _today_row(conn)
    adaptive = _adaptive_state(conn)
    stats = progress_stats()
    if not today:
        return {"text": "还没有生成 60 天计划。先完成短诊断，或明确跳过暂时不想测的领域。", "day_no": None}
    base, extras = _assigned_for_day(today, conn, adaptive)
    included = base + extras
    completed = [block for block in included if block.get("done")]
    remaining = [block for block in included if not block.get("done")]
    next_block = remaining[0] if remaining else None
    if next_block is None:
        next_row = conn.execute("SELECT * FROM plan_days WHERE day_no > ? ORDER BY day_no LIMIT 1", (today["day_no"],)).fetchone()
        if next_row:
            next_day = _decode_day(next_row)
            next_base, next_extras = _assigned_for_day(next_day, conn, adaptive)
            next_block = (next_base + next_extras)[0]
    completed_text = "、".join(f"{block['title']}（{block['minutes']}分钟）" for block in completed) or "今日还没有完成小节"
    errors = []
    if stats["due_mistakes"]:
        errors.append(f"{stats['due_mistakes']} 道待复习错题")
    if stats["due_words"]:
        errors.append(f"{stats['due_words']} 个到期旧词")
    error_text = "；".join(errors) if errors else ("暂无到期项" if stats["open_mistakes"] == 0 else f"错题本有 {stats['open_mistakes']} 题待消化")
    next_review = stats["next_review"] or "完成一次练习后自动安排"
    recommendation = next_block["title"] if next_block else "今天到这里。明天先回看，再开始下一学习日"
    lines = [
        f"【英语学习进度卡】v2｜第{today['day_no']}学习日（共60学习日）",
        f"今日完成：{completed_text}",
        f"掌握情况：累计练习 {stats['attempts']} 题，答对 {stats['correct']} 题；连续答对至少2次的高频词 {stats['mastered_words']} 个；完成语法小节 {stats['grammar_completed']} 节。",
        f"需要巩固：{error_text}",
        f"下次复习：{next_review}（到期词和错题会出现在“今日”的复习与“错题本”）",
        f"推荐的下一小节：{recommendation}",
        "使用方式：下次把这张卡和保存位置一起带回，就能接着学；本机应用会自动保存进度。",
    ]
    return {"text": "\n".join(lines), "day_no": today["day_no"], "completed": len(completed), "total": len(included), "adaptive": adaptive["label"]}


def today_view(conn=None) -> dict | None:
    conn = conn or db.get_db()
    adaptive = _adaptive_state(conn)
    row = _today_row(conn)
    if not row:
        return None
    base, extras = _assigned_for_day(row, conn, adaptive)
    included = base + extras
    pace = studio.pace_level()
    # The stored plan is the stable 60-day spine. Each day's working copy is
    # materialized on demand from the learner's current pace and saved so the
    # same day resumes with the same item ids after a restart.
    included = studio.decorate_blocks(row["day_no"], included, conn, pace)
    effective_target = _effective_target(row["target_minutes"], adaptive)
    return {
        "day_no": row["day_no"],
        "title": row["title"],
        "focus": row["focus"],
        "target_minutes": effective_target,
        "daily_cap": int(row["target_minutes"]),
        "blocks": included,
        "base_minutes": sum(int(block["minutes"]) for block in base),
        "extra_minutes": sum(int(block["minutes"]) for block in extras),
        "adaptive": adaptive,
        "total_minutes": sum(int(block["minutes"]) for block in included),
        "done_minutes": sum(int(block["minutes"]) for block in included if block.get("done")),
        "all_done": bool(included) and all(block.get("done") for block in included),
        "pace_level": pace,
        "pace": studio.PACES[pace],
    }


def _day_view(day_no: int, conn=None) -> dict | None:
    conn = conn or db.get_db()
    row = conn.execute("SELECT * FROM plan_days WHERE day_no = ?", (day_no,)).fetchone()
    if not row:
        return None
    day = _decode_day(row)
    adaptive = _adaptive_state(conn)
    base, extras = _assigned_for_day(day, conn, adaptive)
    included = studio.decorate_blocks(day_no, base + extras, conn, studio.pace_level())
    return {
        "day_no": day_no, "title": day["title"], "focus": day["focus"], "target_minutes": day["target_minutes"],
        "blocks": included, "base_minutes": sum(int(b["minutes"]) for b in base),
        "extra_minutes": sum(int(b["minutes"]) for b in extras), "total_minutes": sum(int(b["minutes"]) for b in included),
        "done_minutes": sum(int(b["minutes"]) for b in included if b.get("done")),
        "all_done": bool(included) and all(b.get("done") for b in included),
        "adaptive": adaptive,
    }


@bp.get("/api/diagnostic")
def diagnostic_get():
    bank = _diagnostic_questions()
    return jsonify({
        "minutes": bank["minutes"],
        "intro": bank["intro"],
        "domains": [
            {"id": d["id"], "title": d["title"], "intro": d["intro"], "questions": [_public_question(q) for q in d["questions"]]}
            for d in bank["domains"]
        ],
        "existing": bool(_latest_diagnostic()),
    })


@bp.post("/api/diagnostic")
def diagnostic_submit():
    payload = request.get_json(silent=True) or {}
    answers = payload.get("answers") if isinstance(payload.get("answers"), dict) else {}
    skipped = payload.get("skipped") if isinstance(payload.get("skipped"), list) else []
    valid_ids = {d["id"] for d in _diagnostic_questions()["domains"]}
    skipped_set = {str(item) for item in skipped if item in valid_ids}
    try:
        result = _score_diagnostic(answers, skipped_set)
    except ValueError as error:
        return jsonify({"error": str(error)}), 400
    conn = db.get_db()
    cur = conn.execute("INSERT INTO diagnostics(created_at, answers_json, result_json) VALUES (?, ?, ?)", (db.now(), json.dumps(answers, ensure_ascii=False), json.dumps(result, ensure_ascii=False)))
    conn.execute("DELETE FROM plan_days")
    conn.execute("DELETE FROM bonus_completions")
    profile = _profile()
    default_target = 115 if int(profile["daily_minutes"]) not in ALLOWED_TARGETS else int(profile["daily_minutes"])
    goal_row = conn.execute("SELECT * FROM growth_goals WHERE status = 'active' ORDER BY id DESC LIMIT 1").fetchone()
    if goal_row:
        from . import growth as growth_mod, study_plan
        target_track, reason = growth_mod._goal_route(goal_row, result)
        goal_minutes = int(goal_row["daily_minutes"] or default_target)
        days = growth_mod._goal_days(conn, goal_row, target_track, goal_minutes, 1, 1, existing=[])
        conn.execute("DELETE FROM day_evaluations")
        for day in days:
            conn.execute("INSERT INTO plan_days(day_no, title, focus, target_minutes, blocks_json) VALUES (?, ?, ?, ?, ?)", (day["day_no"], day["title"], day["focus"], day["target_minutes"], json.dumps(day["blocks"], ensure_ascii=False)))
        conn.execute("UPDATE profile SET goal = ?, daily_minutes = ?, track_override = 'auto' WHERE id = 1", (goal_row["title"], goal_minutes))
        meta = study_plan.plan_meta(dict(goal_row), study_plan.blueprint(goal_row["goal_type"]), cycle_no=1, start_day=1, synced_at=db.now(), track=target_track)
        meta["rationale"] = reason
        db.set_setting("plan_meta", json.dumps(meta, ensure_ascii=False))
        db.set_setting("plan_cycle_no", "1")
    else:
        days = generate_plan(result["track"], default_target)
        for day in days:
            conn.execute("INSERT INTO plan_days(day_no, title, focus, target_minutes, blocks_json) VALUES (?, ?, ?, ?, ?)", (day["day_no"], day["title"], day["focus"], day["target_minutes"], json.dumps(day["blocks"], ensure_ascii=False)))
        conn.execute("UPDATE profile SET daily_minutes = ?, track_override = 'auto' WHERE id = 1", (default_target,))
        db.set_setting("plan_meta", "{}")
    conn.commit()
    return jsonify({"result": result, "today": today_view(conn), "card": progress_card()})


@bp.get("/api/home")
def home():
    conn = db.get_db()
    diagnostic = _latest_diagnostic()
    result = json.loads(diagnostic["result_json"]) if diagnostic else None
    # A goal saved by an older build may leave a legacy generic plan. Bring
    # it into agreement before the first screen (and its daily cap) is built.
    goal_row = conn.execute("SELECT * FROM growth_goals WHERE status = 'active' ORDER BY id DESC LIMIT 1").fetchone()
    if diagnostic and goal_row:
        from . import growth as growth_mod
        if not growth_mod._goal_plan_synced(conn, goal_row):
            growth_mod._sync_goal_plan(conn, goal_row)
    profile = _profile()
    return jsonify({
        "profile": {"name": profile["name"], "goal": profile["goal"], "daily_minutes": profile["daily_minutes"], "track_override": profile["track_override"]},
        "diagnostic": result,
        "today": today_view(conn),
        "stats": progress_stats(),
        "card": progress_card(),
        "pace": studio.PACES[studio.pace_level()],
    })


@bp.get("/api/today")
def today_detail():
    conn = db.get_db()
    today = today_view(conn)
    return jsonify({"today": today, "adaptive": _adaptive_state(conn), "settings": _learning_settings(conn), "recent": progress_stats()["recent"]})


@bp.get("/api/day/<int:day_no>")
def day_detail(day_no: int):
    if not 1 <= day_no <= 60:
        return jsonify({"error": "学习日应在 1–60 之间。"}), 400
    view = _day_view(day_no)
    if not view:
        return jsonify({"error": "还没有生成这个学习日，请先完成诊断。"}), 404
    return jsonify({"day": view, "today": today_view()})


@bp.get("/api/settings/learning")
def learning_settings_get():
    return jsonify(_learning_settings())


@bp.post("/api/settings/pace")
def learning_pace_set():
    payload = request.get_json(silent=True) or {}
    try:
        level = int(payload.get("level"))
    except (TypeError, ValueError):
        return jsonify({"error": "请选择 1–5 档学习节奏。"}), 400
    if level not in studio.PACES:
        return jsonify({"error": "学习节奏可以选择 1–5 档。"}), 400
    db.set_setting("pace_level", str(level))
    return jsonify({"message": f"已切换到“{studio.PACES[level]['name']}”档。今天会按新节奏重新安排对应难度的小节。", "settings": _learning_settings(), "today": today_view()})


@bp.post("/api/settings/modules")
def learning_modules_set():
    payload = request.get_json(silent=True) or {}
    submitted = payload.get("minutes", payload)
    if not isinstance(submitted, dict):
        return jsonify({"error": "模块时长格式不对。"}), 400
    prefs = _module_minutes()
    for kind, value in submitted.items():
        if kind not in MODULE_MINUTES:
            continue
        try:
            minutes = int(value)
        except (TypeError, ValueError):
            return jsonify({"error": f"{MODULE_LABELS[kind]}的时长格式不对。"}), 400
        if minutes not in MODULE_MINUTES[kind]:
            allowed = "、".join(str(x) for x in MODULE_MINUTES[kind])
            return jsonify({"error": f"{MODULE_LABELS[kind]}可以选择 {allowed} 分钟。"}), 400
        prefs[kind] = minutes
    conn = db.get_db()
    for row in conn.execute("SELECT day_no, blocks_json FROM plan_days ORDER BY day_no").fetchall():
        blocks = json.loads(row["blocks_json"])
        changed = False
        for block in blocks:
            kind = studio.TYPE_NAMES.get(block.get("type"))
            if kind in prefs and not block.get("done"):
                minutes = min(prefs[kind], 25) if kind != "vocabulary" else min(prefs[kind], 25)
                # Allow length choices up to the largest option, including 25
                # for vocabulary (the generator accepts 10–25 minute chunks).
                if block.get("minutes") != minutes:
                    block["minutes"] = minutes
                    changed = True
        if changed:
            conn.execute("UPDATE plan_days SET blocks_json = ? WHERE day_no = ?", (json.dumps(blocks, ensure_ascii=False), row["day_no"]))
    db.set_setting("module_minutes", json.dumps(prefs, ensure_ascii=False))
    conn.commit()
    return jsonify({"message": "模块时长已保存。未完成的小节按新时长显示；已经做完的记录和用时不会变。有些题型可能在每日上限内被顺延到后半段。", "settings": _learning_settings(conn), "today": today_view(conn)})


@bp.post("/api/plan/today-target")
def today_target():
    payload = request.get_json(silent=True) or {}
    try:
        minutes = int(payload.get("minutes"))
    except (TypeError, ValueError):
        return jsonify({"error": "请选择有效的今日时长。"}), 400
    if minutes not in ALLOWED_TARGETS:
        return jsonify({"error": "今日时长可以选择 30、50、70、90 或 115 分钟。"}), 400
    conn = db.get_db()
    row = _today_row(conn)
    if not row:
        return jsonify({"error": "还没有可调整的学习日，请先完成诊断。"}), 400
    conn.execute("UPDATE plan_days SET target_minutes = ? WHERE day_no = ?", (minutes, row["day_no"]))
    conn.commit()
    return jsonify({"today": today_view(conn), "card": progress_card()})


@bp.post("/api/settings/counts")
def learning_counts_set():
    """Save per-module daily block count bounds; time ceiling and records stay intact."""
    payload = request.get_json(silent=True) or {}
    submitted = payload.get("counts", payload)
    if not isinstance(submitted, dict):
        return jsonify({"error": "每日数量格式不对。"}), 400
    prefs = _module_counts()
    for kind, value in submitted.items():
        if kind not in MODULE_COUNT_RANGES:
            continue
        if not isinstance(value, dict):
            return jsonify({"error": f"{MODULE_LABELS[kind]}的数量格式不对。"}), 400
        try:
            lower, upper = int(value.get("min")), int(value.get("max"))
        except (TypeError, ValueError):
            return jsonify({"error": f"{MODULE_LABELS[kind]}的数量必须是整数。"}), 400
        allowed_low, allowed_high = MODULE_COUNT_RANGES[kind]
        if not (allowed_low <= lower <= upper <= allowed_high):
            return jsonify({"error": f"{MODULE_LABELS[kind]}：下限不能大于上限，且需在允许范围内。"}), 400
        prefs[kind] = {"min": lower, "max": upper}
    db.set_setting("module_counts", json.dumps(prefs, ensure_ascii=False))
    conn = db.get_db()
    return jsonify({"message": "每日数量范围已保存。系统只会在这个范围内加减小节，并仍受今日时间上限约束；已完成的记录不会丢。", "settings": _learning_settings(conn), "today": today_view(conn)})


@bp.post("/api/plan/rebuild")
def plan_rebuild():
    payload = request.get_json(silent=True) or {}
    try:
        minutes = int(payload.get("minutes", _profile()["daily_minutes"]))
    except (TypeError, ValueError):
        return jsonify({"error": "每日时长格式不对。"}), 400
    if minutes not in ALLOWED_TARGETS:
        return jsonify({"error": "每日时长可选 30、50、70、90 或 115 分钟。"}), 400
    override = payload.get("track", "auto")
    if override not in TRACK_OVERRIDES:
        return jsonify({"error": "请选择自动或一个有效节奏。"}), 400
    diagnostic = _latest_diagnostic()
    if not diagnostic:
        return jsonify({"error": "请先完成首次诊断，再调整计划。"}), 400
    result = json.loads(diagnostic["result_json"])
    track = result["track"] if override == "auto" else {"foundation": 0, "consolidate": 1, "challenge": 2}[override]
    conn = db.get_db()
    current_row = _today_row(conn)
    if not current_row:
        return jsonify({"error": "60 个学习日都已完成，没有可重排的未完成计划；已完成记录保留。"}), 400
    current_base, current_extras = _assigned_for_day(current_row, conn)
    has_progress_today = any(block.get("done") for block in current_base + current_extras)
    start_day = current_row["day_no"] + 1 if has_progress_today else current_row["day_no"]
    if start_day > 60:
        return jsonify({"error": "今天已经开始且之后没有剩余学习日可重排；可单独调整今日任务量。"}), 400
    goal_row = conn.execute("SELECT * FROM growth_goals WHERE status = 'active' ORDER BY id DESC LIMIT 1").fetchone()
    preferred = _module_minutes()
    if goal_row:
        from . import growth as growth_mod, study_plan
        if override == "auto":
            track, reason = growth_mod._goal_route(goal_row, result)
        else:
            reason = "今日节奏由你手动指定；仍沿用当前成长目标的学习内容。"
        meta = json.loads(db.setting("plan_meta", "{}") or "{}")
        cycle_no = int(meta.get("cycle_no", 1) or 1)
        existing = [_decode_day(r) for r in conn.execute("SELECT * FROM plan_days ORDER BY day_no")]
        new_days = growth_mod._goal_days(conn, goal_row, track, minutes, start_day, cycle_no, existing)
        saved_meta = study_plan.plan_meta(dict(goal_row), study_plan.blueprint(goal_row["goal_type"]), cycle_no=cycle_no, start_day=start_day, synced_at=db.now(), track=track)
        saved_meta["rationale"] = reason
        db.set_setting("plan_meta", json.dumps(saved_meta, ensure_ascii=False))
    else:
        new_days = generate_plan(track, minutes)
        # A rebuild uses the saved per-module durations, never silently resets
        # the learner's 10–25 minute preferences back to factory defaults.
        for day in new_days:
            for block in day["blocks"]:
                kind = studio.TYPE_NAMES.get(block["type"])
                if kind in preferred:
                    block["minutes"] = preferred[kind]
    conn.execute("DELETE FROM plan_days WHERE day_no >= ?", (start_day,))
    conn.execute("DELETE FROM bonus_completions WHERE day_no >= ?", (start_day,))
    for day in new_days:
        if day["day_no"] >= start_day:
            conn.execute("INSERT INTO plan_days(day_no, title, focus, target_minutes, blocks_json) VALUES (?, ?, ?, ?, ?)", (day["day_no"], day["title"], day["focus"], day["target_minutes"], json.dumps(day["blocks"], ensure_ascii=False)))
    conn.execute("UPDATE profile SET daily_minutes = ?, track_override = ? WHERE id = 1", (minutes, override))
    conn.commit()
    return jsonify({"message": f"已重排第 {start_day}–60 个学习日；之前的小节和答题记录都保留。", "profile": {"daily_minutes": minutes, "track_override": override}, "today": today_view(conn)})


def _legacy_block_complete():
    payload = request.get_json(silent=True) or {}
    try:
        day_no = int(payload.get("day_no"))
        block_id = str(payload.get("block_id", ""))
        done = bool(payload.get("done", True))
    except (TypeError, ValueError):
        return jsonify({"error": "小节编号不对。"}), 400
    conn = db.get_db()
    row = conn.execute("SELECT * FROM plan_days WHERE day_no = ?", (day_no,)).fetchone()
    if not row:
        return jsonify({"error": "没有找到这个学习日。"}), 404
    blocks = json.loads(row["blocks_json"])
    found = None
    for block in blocks:
        if block["id"] == block_id:
            block["done"] = done
            block["completed_at"] = db.now() if done else None
            found = block
            break
    if not found:
        # Enrichment blocks are generated on demand; store their completion
        # separately instead of rewriting the saved base plan.
        state = _adaptive_state(conn)
        extras = _adaptive_extras(_decode_day(row), conn, state)
        for block in extras:
            if block["id"] == block_id:
                if done:
                    conn.execute("INSERT OR REPLACE INTO bonus_completions(day_no, block_id, completed_at) VALUES (?, ?, ?)", (day_no, block_id, db.now()))
                else:
                    conn.execute("DELETE FROM bonus_completions WHERE day_no = ? AND block_id = ?", (day_no, block_id))
                found = block
                break
    if not found:
        return jsonify({"error": "没有找到这个小节。"}), 404
    if any(block.get("id") == block_id for block in blocks):
        conn.execute("UPDATE plan_days SET blocks_json = ? WHERE day_no = ?", (json.dumps(blocks, ensure_ascii=False), day_no))
    conn.commit()
    return jsonify({"today": today_view(conn), "card": progress_card()})


@bp.post("/api/time")
def add_time():
    payload = request.get_json(silent=True) or {}
    try:
        seconds = int(payload.get("seconds", 0))
    except (TypeError, ValueError):
        seconds = 0
    if seconds <= 0:
        return jsonify({"error": "计时秒数必须大于 0。"}), 400
    if seconds > 3600:
        return jsonify({"error": "单次计时不能超过 60 分钟。"}), 400
    block_id = str(payload.get("block_id") or "")[:80] or None
    kind = str(payload.get("kind") or "review")[:32]
    if kind not in {"review", "vocabulary", "grammar", "reading", "cloze", "translation", "writing"}:
        kind = "review"
    today = _today_row()
    day_no = payload.get("day_no")
    try:
        day_no = int(day_no) if day_no is not None else (today["day_no"] if today else None)
    except (TypeError, ValueError):
        day_no = today["day_no"] if today else None
    db.get_db().execute("INSERT INTO study_time(day_no, block_id, kind, seconds, created_at) VALUES (?, ?, ?, ?, ?)", (day_no, block_id, kind, seconds, db.now()))
    db.get_db().commit()
    return jsonify({"total_seconds": progress_stats()["total_seconds"], "block_id": block_id})


@bp.get("/api/progress")
def progress_get():
    conn = db.get_db()
    diagnostic = _latest_diagnostic()
    result = json.loads(diagnostic["result_json"]) if diagnostic else None
    profile = _profile()
    pace_level = studio.pace_level()
    return jsonify({"stats": progress_stats(), "diagnostic": result, "card": progress_card(), "profile": {"daily_minutes": profile["daily_minutes"], "track_override": profile["track_override"]}, "pace": {"level": pace_level, **studio.PACES[pace_level]}, "targets": ALLOWED_TARGETS})


@bp.get("/api/plan")
def plan_get():
    """The complete 60-day route, without creating or changing any study records."""
    conn = db.get_db()
    goal_row = conn.execute("SELECT * FROM growth_goals WHERE status = 'active' ORDER BY id DESC LIMIT 1").fetchone()
    if goal_row and _latest_diagnostic():
        from . import growth as growth_mod
        if not growth_mod._goal_plan_synced(conn, goal_row):
            growth_mod._sync_goal_plan(conn, goal_row)
    current = _today_row(conn)
    current_day = current["day_no"] if current else None
    try:
        plan_meta = json.loads(db.setting("plan_meta", "{}") or "{}")
    except (TypeError, ValueError):
        plan_meta = {}
    days = []
    adaptive = _adaptive_state(conn)
    for row in conn.execute("SELECT * FROM plan_days ORDER BY day_no"):
        item = _decode_day(row)
        # Show exactly the blocks assigned for this day's target budget; the
        # stored list is a priority pool, not an invitation to do everything.
        item["blocks"] = _included(item.get("blocks", []), _effective_target(int(item.get("target_minutes") or 70), adaptive))
        # Day-level attribution comes from markers stored on its generated
        # blocks, so completed days retained after a goal change still show
        # the goal and phase they really belonged to.
        markers = ("goal_id", "goal_type", "goal_title", "phase_no", "phase_name", "cycle_no")
        if item.get("blocks"):
            for key in markers:
                if key in item["blocks"][0]:
                    item[key] = item["blocks"][0][key]
            # Self-heal legacy completed days already marked as synced by an
            # older build: they predate goal ownership and stay neutrally labelled.
            if goal_row and "goal_title" not in item["blocks"][0]:
                item["goal_id"] = plan_meta.get("goal_id")
                item["goal_type"] = "custom"
                item["goal_title"] = "先前学习计划（已完成）"
                item["phase_no"] = None
                item["phase_name"] = "先前已完成"
                item["cycle_no"] = int(plan_meta.get("cycle_no", 1) or 1)
        item["blocks"] = [
            {key: block.get(key) for key in ("id", "type", "title", "minutes", "done", "ref")}
            for block in item["blocks"]
        ]
        item["is_current"] = item["day_no"] == current_day
        days.append(item)
    active = dict(goal_row) if goal_row else None
    if active:
        active["milestones"] = []  # plan view only needs identity, not the whole goal
    return jsonify({"days": days, "current_day": current_day, "targets": ALLOWED_TARGETS, "plan_meta": plan_meta, "active_goal": active})


@bp.get("/api/health")
def health():
    return jsonify({"ok": True, "app": "叁拾英语", "time": db.now()})


# Round 2: one fixed checklist, then evaluate that day and adapt the next one.
# The older helpers above remain as migration-compatible utilities for older
# progress views; every live today/complete/card path resolves to these later
# definitions in this module.

def _decode_day(row) -> dict:
    item = dict(row)
    if "blocks" in item and "blocks_json" not in item:
        item.setdefault("meta", {})
        return item
    item["blocks"] = json.loads(item.pop("blocks_json"))
    try:
        item["meta"] = json.loads(item.pop("meta_json", "{}") or "{}")
    except (TypeError, ValueError):
        item["meta"] = {}
    return item


def _fixed_blocks(day: dict, target: int | None = None) -> list[dict]:
    target = int(target if target is not None else day["target_minutes"])
    chosen, spent = [], 0
    for block in day["blocks"]:
        if block.get("optional") or block.get("adaptive"):
            continue
        if block.get("done") or spent + int(block["minutes"]) <= target:
            chosen.append(block)
            spent += int(block["minutes"])
    return chosen


def _effective_target(minutes: int, state: dict) -> int:
    return int(minutes)


def _assigned_for_day(day: dict, conn, state: dict | None = None) -> tuple[list[dict], list[dict]]:
    return _fixed_blocks(day), _optional_for_day(day, conn)


def _today_row(conn=None):
    conn = conn or db.get_db()
    for row in conn.execute("SELECT * FROM plan_days ORDER BY day_no"):
        day = _decode_day(row)
        if any(not block.get("done") for block in _fixed_blocks(day)):
            return day
    return None


def _latest_eval(conn, day_no: int | None = None):
    if day_no is None:
        row = conn.execute("SELECT * FROM day_evaluations ORDER BY day_no DESC, evaluated_at DESC LIMIT 1").fetchone()
    else:
        row = conn.execute("SELECT * FROM day_evaluations WHERE day_no = ?", (day_no,)).fetchone()
    if not row:
        return None
    try:
        return {"day_no": row["day_no"], "evaluated_at": row["evaluated_at"],
                "metrics": json.loads(row["metrics_json"]), "decision": json.loads(row["decision_json"])}
    except (TypeError, ValueError):
        return None


def _optional_for_day(day: dict, conn) -> list[dict]:
    """At most one clearly optional stretch, only after a fast-and-accurate day."""
    if not (day.get("meta") or {}).get("stretch"):
        return []
    day_no, target = int(day["day_no"]), int(day["target_minutes"])
    base = _fixed_blocks(day)
    if not base or not any(not b.get("done") for b in base):
        return []
    preferred = _module_minutes()
    base_types = {b.get("type") for b in base}
    candidates = [k for k in ("reading", "translation", "cloze", "writing") if k not in base_types]
    if not candidates:
        candidates = ["reading"]
    kind = candidates[0]
    minutes = preferred[kind]
    base_total = sum(int(b["minutes"]) for b in base)
    if base_total + minutes > target:
        return []
    block_id = f"d{day_no}-o1"
    done = conn.execute("SELECT completed_at FROM bonus_completions WHERE day_no = ? AND block_id = ?", (day_no, block_id)).fetchone()
    block = _block(day_no, 91, kind, "余力选做：" + MODULE_LABELS[kind], minutes, adaptive=True, optional=True)
    block["done"] = bool(done)
    block["completed_at"] = done["completed_at"] if done else None
    return [block]


def _adaptive_extras(day: dict, conn, state: dict) -> list[dict]:
    return _optional_for_day(day, conn)


def _word_plan_for_next(row, conn, review_ratio: float) -> dict:
    if not row:
        return {}
    day = _decode_day(row)
    result = {"review_share": review_ratio}
    for block in day["blocks"]:
        if block.get("type") == "vocab" and not block.get("done"):
            total = studio.word_target_for_minutes(block.get("minutes", 20))
            review = max(1, round(total * review_ratio))
            result.update({"total": total, "review_target": review, "new_target": total - review})
            block["word_plan"] = result
    return result


def _evaluate_completed_day(conn, day: dict) -> dict | None:
    """Judge only a finished day using first answers and real active time."""
    day_no = int(day["day_no"])
    required = _fixed_blocks(day)
    if not required or any(not b.get("done") for b in required):
        return None
    planned_seconds = sum(int(b["minutes"]) * 60 for b in required)
    elapsed_seconds = int(conn.execute("SELECT COALESCE(SUM(seconds),0) n FROM study_time WHERE day_no = ? AND block_id IS NOT NULL", (day_no,)).fetchone()["n"] or 0)
    # An idle page cannot supply speed evidence. Never turn missing timing into
    # a claim that the learner was fast.
    ratio = round(elapsed_seconds / planned_seconds, 3) if planned_seconds and elapsed_seconds >= 20 else None
    rows = conn.execute("SELECT id,kind,ref_id,correct,total,block_id FROM attempts WHERE day_no = ? ORDER BY id", (day_no,)).fetchall()
    first, all_seen = {}, {}
    for row in rows:
        key = (row["kind"], row["ref_id"])
        if key not in first:
            first[key] = int(row["correct"] or 0)
            all_seen[key] = int(row["total"] or 1)
    first_answers = sum(all_seen.values()) if all_seen else 0
    first_correct = sum(first.values()) if first else 0
    accuracy = round(first_correct / first_answers, 3) if first_answers else None
    all_total = sum(int(r["total"] or 0) for r in rows)
    all_acc = round(sum(int(r["correct"] or 0) for r in rows) / all_total, 3) if all_total else None
    if not first_answers:
        code, level, label = "no_answers", "normal", "还没有作答证据"
        reason = "今天的小节已打完勾，但没有收到作答记录。明天保持原计划，暂不据此提速或减量。"
    elif ratio is not None and ratio <= 0.8 and accuracy is not None and accuracy >= 0.85:
        code, level, label = "stretch", "fast", "又快又稳"
        reason = f"今天在计划用时的 {round(ratio * 100)}% 内完成，首次独立正确率 {round(accuracy * 100)}%。明天保持主体清单，并只多给 1 个明确标为“余力选做”的拓展，不超时、不换更难的新语法。"
    elif ratio is not None and ratio <= 0.8 and accuracy is not None and accuracy < 0.7:
        code, level, label = "pivot", "normal", "做得快，但还没稳住"
        reason = f"今天用时较短，但首次独立正确率只有 {round(accuracy * 100)}%。明天不扩题、不加速：词汇总数不变，提高错题和到期词回看占比，保留少量新词。"
    elif accuracy is not None and accuracy < 0.7:
        code, level, label = "support", "normal", "慢一点，先把错的弄懂"
        reason = f"今天完成得认真，但首次独立正确率 {round(accuracy * 100)}% 还不稳。明天保持最低必做核心，不额外加题；词汇总分额不变，多安排错题回看和少量新词。"
    elif ratio is not None and ratio > 0.8 and accuracy is not None and accuracy >= 0.85:
        code, level, label = "solid", "normal", "慢而准，照常向前"
        reason = f"今天完成得稳，首次独立正确率 {round(accuracy * 100)}%。明天保持原清单，不奖励加量；你不需要用赶时间证明学会。"
    else:
        code, level, label = "steady", "normal", "按证据微调"
        reason = "今天的用时和正确率还不足以判断快慢。明天保持原清单，继续用首次独立作答和真实学习时间观察。"
    next_row = conn.execute("SELECT * FROM plan_days WHERE day_no = ?", (day_no + 1,)).fetchone()
    applied = False
    if next_row:
        next_meta = {}
        try:
            next_meta = json.loads(next_row["meta_json"] or "{}")
        except (TypeError, ValueError):
            pass
        next_meta.update({"from_day": day_no, "decision": code, "label": label, "reason": reason})
        next_meta["stretch"] = code == "stretch"
        next_meta.pop("word_plan", None)
        if code in {"pivot", "support"}:
            ratio_share = 0.65 if code == "pivot" else 0.6
            wp = _word_plan_for_next(next_row, conn, ratio_share)
            if wp:
                next_meta["word_plan"] = wp
        # A new evaluation supersedes an older stretch instruction on the same day.
        conn.execute("UPDATE plan_days SET meta_json = ? WHERE day_no = ?", (json.dumps(next_meta, ensure_ascii=False), day_no + 1))
        applied = True
    metrics = {"planned_seconds": planned_seconds, "elapsed_seconds": elapsed_seconds,
               "time_ratio": ratio, "first_answers": first_answers, "first_correct": first_correct,
               "first_accuracy": accuracy, "all_accuracy": all_acc, "attempts": len(rows),
               "required_blocks": len(required)}
    decision = {"code": code, "level": level, "label": label, "reason": reason,
                "applied_next_day": day_no + 1 if applied else None,
                "rule": "只看当天固定必做完成后的首次独立正确率与计入学习页面的真实用时；无证据不调整。"}
    conn.execute("INSERT OR REPLACE INTO day_evaluations(day_no, evaluated_at, metrics_json, decision_json) VALUES (?, ?, ?, ?)",
                 (day_no, db.now(), json.dumps(metrics, ensure_ascii=False), json.dumps(decision, ensure_ascii=False)))
    return {"day_no": day_no, "metrics": metrics, "decision": decision}


def _coach_for(conn, day_no: int | None) -> dict:
    evaluation = _latest_eval(conn, (day_no - 1) if day_no and day_no > 1 else None)
    if day_no == 1 or not evaluation:
        return {"level": "normal", "label": "固定必做清单", "reason": "先完成今天列出的必做小节。做完当天后，系统才会根据首次独立正确率和实际用时安排下一天；中途不改清单，也不拿未完成惩罚你。", "recent_blocks": 0, "recent_attempts": 0, "recent_accuracy": None}
    d = evaluation["decision"]
    return {"level": d["level"], "label": d["label"], "reason": d["reason"], "from_day": evaluation["day_no"],
            "previous_day": evaluation["day_no"], "evaluation_day": evaluation["day_no"], "evaluated_at": evaluation["evaluated_at"]}


def today_view(conn=None) -> dict | None:
    conn = conn or db.get_db()
    row = _today_row(conn)
    if not row:
        return None
    day = _decode_day(row)
    base, _ = _assigned_for_day(day, conn)
    optional = _optional_for_day(day, conn)
    pace = studio.pace_level()
    # The previous day's evaluation stores a review-heavy word plan on this
    # day's metadata. Apply it to copies of the blocks (not the raw plan rows)
    # so the item cache is rebuilt with that plan instead of silently rotating
    # new words. The generated payload then stays frozen for this day.
    word_plan = (day.get("meta") or {}).get("word_plan")
    if word_plan:
        base = [dict(b) for b in base]
        optional = [dict(b) for b in optional]
        for block in base + optional:
            if block.get("type") == "vocab":
                block["word_plan"] = dict(word_plan)
    decorated = studio.decorate_blocks(day["day_no"], base + optional, conn, pace)
    by_id = {b["id"]: b for b in decorated}
    required = [by_id[b["id"]] for b in base]
    extras = [by_id[b["id"]] for b in optional]
    coach = _coach_for(conn, day["day_no"])
    latest = _latest_eval(conn)
    return {"day_no": day["day_no"], "title": day["title"], "focus": day["focus"],
            "target_minutes": int(row["target_minutes"]), "daily_cap": int(row["target_minutes"]),
            "blocks": required, "optional_blocks": extras,
            "base_minutes": sum(int(b["minutes"]) for b in required),
            "extra_minutes": sum(int(b["minutes"]) for b in extras),
            "total_minutes": sum(int(b["minutes"]) for b in required),
            "optional_minutes": sum(int(b["minutes"]) for b in extras),
            "done_minutes": sum(int(b["minutes"]) for b in required if b.get("done")),
            "required_count": len(required), "required_done": sum(1 for b in required if b.get("done")),
            "all_done": bool(required) and all(b.get("done") for b in required),
            "adaptive": coach, "pace_level": pace, "pace": studio.PACES[pace],
            "latest_evaluation": latest, "word_plan": day.get("meta", {}).get("word_plan")}


# Registers updated helper for endpoint resolution. Routes already decorated
# above look up block_complete at request time; the original view is rebound
# below only for card statistics.
@bp.post("/api/block/complete")
def block_complete():
    payload = request.get_json(silent=True) or {}
    try:
        day_no = int(payload.get("day_no")); block_id = str(payload.get("block_id", "")); done = bool(payload.get("done", True))
    except (TypeError, ValueError):
        return jsonify({"error": "小节编号不对。"}), 400
    conn = db.get_db()
    row = conn.execute("SELECT * FROM plan_days WHERE day_no = ?", (day_no,)).fetchone()
    if not row:
        return jsonify({"error": "没有找到这个学习日。"}), 404
    day = _decode_day(row); blocks = day["blocks"]; found = None; changed = None
    for block in blocks:
        if block["id"] == block_id:
            block["done"] = done; block["completed_at"] = db.now() if done else None; found = block; changed = True; break
    if not found:
        for block in _optional_for_day(day, conn):
            if block["id"] == block_id:
                if done:
                    conn.execute("INSERT OR REPLACE INTO bonus_completions(day_no, block_id, completed_at) VALUES (?, ?, ?)", (day_no, block_id, db.now()))
                else:
                    conn.execute("DELETE FROM bonus_completions WHERE day_no = ? AND block_id = ?", (day_no, block_id))
                found = block; break
    if not found:
        return jsonify({"error": "没有找到这个小节。"}), 404
    if changed:
        conn.execute("UPDATE plan_days SET blocks_json = ? WHERE day_no = ?", (json.dumps(blocks, ensure_ascii=False), day_no))
    conn.commit()
    evaluation = _evaluate_completed_day(conn, day)
    conn.commit()
    return jsonify({"today": today_view(conn), "card": progress_card(), "evaluation": evaluation})
