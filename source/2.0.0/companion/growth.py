"""Goals, skill evidence and curriculum helpers for the growth workspace.

Everything in this module is local-first.  A configured model may propose a
plan or comment on a transcript, but it never writes the learner's answer or
creates a score out of thin air.
"""
from __future__ import annotations

import json
from datetime import date, datetime, timedelta

from flask import Blueprint, jsonify, request

from . import ai, db, planner, study_plan

bp = Blueprint("growth", __name__)

GOAL_TYPES = {
    "foundation": ("真正学会基础", "能读懂、听懂、开口、写对日常英语"),
    "cet4": ("大学英语四级", "词汇、阅读、听力、翻译与写作的阶段准备"),
    "cet6": ("大学英语六级", "在四级基础上提高长句、听力和表达"),
    "postgraduate": ("考研英语", "阅读、完形、翻译、写作的阶段训练"),
    "ielts": ("雅思", "交流与学术英语的阶段训练"),
    "toefl": ("托福", "学术场景听、说、读、写的阶段训练"),
    "workplace": ("工作英语", "邮件、会议、汇报和职场交流"),
    "travel": ("旅行与日常交流", "出行、点餐、问路、求助和闲聊"),
    "custom": ("自定义目标", "按自己的真实用途学习"),
}

GOAL_TEMPLATES = {
    "foundation": [
        ("听见并区分声音", "学习字母与常见字母组合的发音；能听辨陌生词的明显发音区别。"),
        ("认出并写对高频词", "用看词读、遮住回写、间隔复习掌握日常高频词。"),
        ("说完整的常用句", "从跟读、替换到 20–40 秒描述，录下来能回听。"),
        ("读懂短篇并用证据", "能说清段落主旨，并指出原文依据。"),
        ("写四类短任务", "仿写、造句、邮件或说明，先写一稿再按反馈修改。"),
    ],
    "cet4": [
        ("高频基础词与拼写", "先打牢核心高频词，再进入四级高频词，不追求一次背完整本。"),
        ("句子和段落理解", "拆解长句，识别指代与转折，用原文证据回答阅读题。"),
        ("听力关键词与短对话", "抓数字、时间、态度和场景词，听完复述一句。"),
        ("翻译与写作常备句", "练习时态、被动、连接和常见话题表达，每篇都改一稿。"),
        ("限时混合训练", "按短阅读、翻译、写作做少量限时练习并复盘。"),
    ],
    "cet6": [
        ("四级转六级词", "优先补高频差异词，用词族、固定搭配和例句记忆。"),
        ("长句与段落逻辑", "拆主干、从句和指代，寻找段落功能与证据。"),
        ("听力信息整合", "听短对话或短文，记关键词后再复述。"),
        ("翻译和写作升级", "用复杂句但保持准确；先准确，再丰富。"),
        ("限时综合训练", "混合训练后分析错因与时间分配。"),
    ],
    "postgraduate": [
        ("高频基础词与长句", "先能分出主谓宾、理解和修饰、指代和连接。"),
        ("考研词汇分层", "先高频和真题常见词，再按阅读主题扩充；不押题、不包过。"),
        ("阅读证据训练", "主旨、细节、推断和态度题都要回到原文。"),
        ("完形与翻译", "利用上下文和搭配；翻译先保证意思准确，再润色。"),
        ("小作文与大作文", "审题、提纲、草稿、批改、二稿；积累自己的句型。"),
    ],
    "ielts": [
        ("基础听辨与发音", "辨音、重音、连读和跟读，积累场景词。"),
        ("日常听力与口语", "围绕熟悉话题做短回答并回听。"),
        ("阅读与信息定位", "先练短段落和常考题型，再扩大到完整文章。"),
        ("图表/书信与议论文", "先写准结构，再积累准确表达。"),
        ("模拟与复盘", "按有限时间练习，依据反馈改一稿。"),
    ],
    "toefl": [
        ("学术词汇与发音", "优先学基础学术词并用例句理解。"),
        ("学术听力与口语", "听短讲座片段，练习复述和结构化回答。"),
        ("学术阅读", "练习段落主旨、细节定位和推理依据。"),
        ("综合写作基础", "先练转述和连接，再做综合与讨论写作。"),
        ("限时模拟与复盘", "少量完整练习，找时间与表达问题。"),
    ],
    "workplace": [
        ("职场高频词", "职位、会议、时间、任务、邮件动作与礼貌表达。"),
        ("邮箱与消息", "主题、称呼、目的、请求、截止时间和落款。"),
        ("会议与汇报", "开场、同意/不同意、澄清、汇报进度和提问。"),
        ("电话和线上沟通", "确认信息、请求重复、留消息。"),
        ("短汇报或面试", "用简单结构说清背景、行动和结果。"),
    ],
    "travel": [
        ("出行声音与高频词", "数字、时间、地点、方向和常见场景词。"),
        ("问路与交通", "听懂关键词，敢用短句确认。"),
        ("酒店与点餐", "预订、入住、需求、点餐、买单。"),
        ("求助与突发情况", "没听清、遗失、身体不适、改时间。"),
        ("小对话角色扮演", "把常用表达放到连续对话中练。"),
    ],
    "custom": [
        ("说清用途", "用具体场景定义目标，例如“写工作邮件”或“看懂说明”。"),
        ("建立高频词", "先学目标任务中反复出现的词。"),
        ("练关键句型", "选能直接使用的短句和回应。"),
        ("完成小任务", "在真实或仿真场景中完成一次输出。"),
        ("按反馈修改", "留一版修改前后的记录，检验是否更清楚。"),
    ],
}


def _conn():
    return db.get_db()


def _today_iso() -> str:
    return date.today().isoformat()


def _parse_date(value: str | None):
    if not value:
        return None
    return datetime.strptime(value, "%Y-%m-%d").date()


def _local_milestones(goal_type: str, title: str, days: int, daily_minutes: int) -> list[dict]:
    steps = GOAL_TEMPLATES.get(goal_type, GOAL_TEMPLATES["custom"])
    start = date.today()
    out = []
    for i, (name, detail) in enumerate(steps):
        due = start + timedelta(days=max(1, round(days * (i + 1) / len(steps))))
        out.append({"title": name, "description": detail, "due_date": due.isoformat(), "done": False, "source": "local"})
    return out


def _normalise_ai_plan(value: dict, goal: dict) -> dict | None:
    raw = value.get("milestones")
    if not isinstance(raw, list) or not raw:
        return None
    days = max(1, (date.fromisoformat(goal["target_date"]) - date.today()).days)
    out = []
    for i, item in enumerate(raw[:8]):
        if not isinstance(item, dict):
            continue
        title = str(item.get("title", "")).strip()[:80]
        desc = str(item.get("description", "")).strip()[:300]
        if not title or not desc:
            continue
        due = str(item.get("due_date", "")).strip()
        try:
            due_d = date.fromisoformat(due)
        except ValueError:
            due_d = date.today() + timedelta(days=max(1, round(days * (i + 1) / len(raw[:8]))))
        if not (date.today() <= due_d <= date.fromisoformat(goal["target_date"])):
            due_d = date.today() + timedelta(days=max(1, round(days * (i + 1) / len(raw[:8]))))
        out.append({"title": title, "description": desc, "due_date": due_d.isoformat(), "done": False, "source": "ai"})
    return {"milestones": out, "rationale": str(value.get("rationale", ""))[:800]} if out else None


def _goal_dict(row) -> dict:
    goal = dict(row)
    goal["milestones"] = json.loads(goal.pop("milestones_json", "[]") or "[]")
    if goal.get("target_date"):
        target = date.fromisoformat(goal["target_date"])
        today = date.today()
        goal["days_left"] = (target - today).days
        goal["days_elapsed"] = max(0, (today - date.fromisoformat(goal["created_at"][:10])).days)
        goal["total_days"] = max(1, (target - date.fromisoformat(goal["created_at"][:10])).days)
        goal["overdue"] = goal["days_left"] < 0
    if goal.get("exam_date"):
        ed = date.fromisoformat(goal["exam_date"])
        goal["exam_days_left"] = (ed - date.today()).days
    return goal


def _validate_goal(payload: dict) -> tuple[dict | None, str | None]:
    goal_type = str(payload.get("goal_type", "")).strip()
    if goal_type not in GOAL_TYPES:
        return None, "请选择一种目标类型。"
    title = str(payload.get("title", "")).strip() or GOAL_TYPES[goal_type][0]
    if len(title) > 60:
        return None, "目标名称请控制在 60 字以内。"
    desc = str(payload.get("description", "")).strip()[:500]
    try:
        target = _parse_date(str(payload.get("target_date", "")))
    except ValueError:
        return None, "目标日期格式应为 YYYY-MM-DD。"
    if not target:
        return None, "请选择希望的达成日期。"
    if target < date.today():
        return None, "目标日期不能早于今天。"
    if target > date.today() + timedelta(days=3 * 366):
        return None, "目标日期请控制在三年以内。"
    exam = None
    if payload.get("exam_date"):
        try:
            exam = _parse_date(str(payload["exam_date"]))
        except ValueError:
            return None, "考试日期格式应为 YYYY-MM-DD。"
        if exam and exam < date.today():
            return None, "考试日期不能早于今天。"
    try:
        minutes = int(payload.get("daily_minutes", 40))
    except (TypeError, ValueError):
        return None, "每日学习时间应为数字。"
    if not 15 <= minutes <= 240:
        return None, "每日学习时间建议在 15–240 分钟之间。"
    return {
        "goal_type": goal_type, "title": title, "description": desc,
        "target_date": target.isoformat(), "exam_date": exam.isoformat() if exam else None,
        "target_score": str(payload.get("target_score", "")).strip()[:40],
        "current_level": str(payload.get("current_level", "")).strip()[:200],
        "daily_minutes": minutes,
    }, None


def _estimate(goal_type: str, days: int, minutes: int) -> dict:
    hours = round(days * minutes / 60, 1)
    exam = goal_type in {"cet4", "cet6", "postgraduate", "ielts", "toefl"}
    if hours < 10:
        level = "偏紧"
        text = "可用时间较少，建议先建立一个能坚持的小习惯，并把大目标拆成短练习。"
    elif exam and hours < 60:
        level = "需要分阶段"
        text = "时间适合打基础和做入门题型；不足以承诺覆盖全部考试范围或达到某个分数。"
    elif days < 21:
        level = "短期专注"
        text = "期限较短，适合聚焦一个具体用途；不把“完整学会”当作可保证的结果。"
    else:
        level = "循序渐进"
        text = "可以把时间分配到输入、输出和复习。实际进步取决于持续练习、反馈和纠错。"
    return {"hours": hours, "level": level, "text": text, "disclaimer": "这是按可用时间做的学习规划提示，不是成绩预测或包过承诺。"}


@bp.get("/api/growth/goals")
def goals_list():
    conn = _conn()
    rows = conn.execute("SELECT * FROM growth_goals ORDER BY CASE status WHEN 'active' THEN 0 ELSE 1 END, id DESC").fetchall()
    active = next((_goal_dict(r) for r in rows if r["status"] == "active"), None)
    for item in (_goal_dict(r) for r in rows):
        item["milestones"] = item["milestones"]
    if active:
        active_row = conn.execute("SELECT * FROM growth_goals WHERE id = ?", (active["id"],)).fetchone()
        if not _goal_plan_synced(conn, active_row) and planner._latest_diagnostic():
            _sync_goal_plan(conn, active_row)
            active = _goal_dict(conn.execute("SELECT * FROM growth_goals WHERE id = ?", (active["id"],)).fetchone())
        active["plan_meta"] = _goal_plan_meta()
        active["plan_synced"] = _goal_plan_synced(conn, conn.execute("SELECT * FROM growth_goals WHERE id = ?", (active["id"],)).fetchone())
    return jsonify({"active": active, "history": [_goal_dict(r) for r in rows if r["status"] != "active"], "types": [{"key": k, "label": v[0], "description": v[1]} for k, v in GOAL_TYPES.items()], "today": _today_iso(), "plan_meta": _goal_plan_meta()})


@bp.post("/api/growth/goals/propose")
def goals_propose():
    payload = _json()
    goal, err = _validate_goal(payload)
    if err:
        return jsonify({"error": err}), 400
    days = max(1, (date.fromisoformat(goal["target_date"]) - date.today()).days)
    local = _local_milestones(goal["goal_type"], goal["title"], days, goal["daily_minutes"])
    out = {"milestones": local, "rationale": "按时间先后拆成可观察的阶段目标。先完成当前阶段，再根据实际答题和复习记录调整节奏。", "source": "local", "estimate": _estimate(goal["goal_type"], days, goal["daily_minutes"])}
    cfg = ai.config()
    if payload.get("use_ai", True) and cfg.get("configured"):
        try:
            msg = [{"role": "system", "content": "你是务实的成人英语学习规划师。全程中文。仅返回 JSON：{rationale:'不超过180字', milestones:[{title:'阶段名',description:'一个可观察、可练习的阶段目标，不承诺考试分数',due_date:'YYYY-MM-DD'}]}。给4到6个阶段；日期必须在今天和目标日之间且按顺序递增；不保证通过考试。不要照抄模板。"}, {"role": "user", "content": f"目标：{goal['title']}；类型：{GOAL_TYPES[goal['goal_type']][0]}；补充：{goal['description']}；今天：{date.today()}；目标日：{goal['target_date']}；每日约{goal['daily_minutes']}分钟；当前基础：{goal['current_level']}；考试日：{goal['exam_date'] or '未填写'}；目标分数：{goal['target_score'] or '未填写'}。"}]
            reply = ai.chat(msg, temperature=0.3, max_tokens=1400, timeout=45, purpose="阶段目标规划")
            proposal = _normalise_ai_plan(ai.parse_json(reply), goal)
            if proposal:
                out.update(proposal, source="ai")
        except Exception as exc:  # network / malformed model reply: local plan remains usable
            out["ai_note"] = f"AI 建议暂时不可用，已保留本地阶段方案：{str(exc)[:120]}"
    return jsonify({"proposal": out, "goal": goal, "estimate": out["estimate"]})


@bp.post("/api/growth/goals")
def goals_save():
    data = _json()
    goal, err = _validate_goal({**data, "goal_type": data.get("goal_type") or data.get("type", "")})
    if err:
        return jsonify({"error": err}), 400
    milestones = data.get("milestones")
    if not isinstance(milestones, list) or not milestones:
        days = max(1, (date.fromisoformat(goal["target_date"]) - date.today()).days)
        milestones = _local_milestones(goal["goal_type"], goal["title"], days, goal["daily_minutes"])
    clean = []
    for m in milestones[:8]:
        if not isinstance(m, dict) or not str(m.get("title", "")).strip():
            continue
        clean.append({"title": str(m["title"])[:80], "description": str(m.get("description", ""))[:300], "due_date": str(m.get("due_date", ""))[:10], "done": bool(m.get("done", False)), "source": str(m.get("source", "local"))[:10]})
    if not clean:
        return jsonify({"error": "请至少保留一个阶段目标。"}), 400
    now = db.now()
    conn = _conn()
    conn.execute("UPDATE growth_goals SET status = 'archived', updated_at = ? WHERE status = 'active'", (now,))
    cur = conn.execute("INSERT INTO growth_goals(goal_type,title,description,target_date,exam_date,target_score,current_level,daily_minutes,status,milestones_json,plan_note,created_at,updated_at) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)", (goal["goal_type"], goal["title"], goal["description"], goal["target_date"], goal["exam_date"], goal["target_score"], goal["current_level"], goal["daily_minutes"], "active", json.dumps(clean, ensure_ascii=False), str(data.get("rationale", ""))[:1000], now, now))
    conn.commit()
    row = conn.execute("SELECT * FROM growth_goals WHERE id = ?", (cur.lastrowid,)).fetchone()
    synced = _sync_goal_plan(conn, row)
    goal = _goal_dict(conn.execute("SELECT * FROM growth_goals WHERE id = ?", (cur.lastrowid,)).fetchone())
    goal["plan_meta"] = _goal_plan_meta()
    goal["plan_synced"] = _goal_plan_synced(conn, row)
    message = ("阶段目标已保存，学习计划已自动按这个目标匹配。" + ("已完成的历史学习日保留，新的内容从第 %s 个学习日开始。" % synced["start_day"] if synced.get("start_day", 1) > 1 else "本周期从第 1 个学习日开始。")) if synced.get("applied") else ("阶段目标已保存。完成短诊断后会自动生成与它匹配的 60 天学习计划。" if not planner._latest_diagnostic() else "阶段目标已保存。" + synced.get("message", ""))
    return jsonify({"goal": goal, "plan_synced": bool(synced.get("applied")), "sync": synced, "message": message})


@bp.post("/api/growth/goals/<int:goal_id>/milestones/<int:index>")
def goal_milestone_toggle(goal_id: int, index: int):
    conn = _conn()
    row = conn.execute("SELECT * FROM growth_goals WHERE id = ?", (goal_id,)).fetchone()
    if not row:
        return jsonify({"error": "没有找到这个目标。"}), 404
    items = json.loads(row["milestones_json"] or "[]")
    if index < 0 or index >= len(items):
        return jsonify({"error": "阶段目标不存在。"}), 404
    items[index]["done"] = bool(_json().get("done", not items[index].get("done", False)))
    conn.execute("UPDATE growth_goals SET milestones_json = ?, updated_at = ? WHERE id = ?", (json.dumps(items, ensure_ascii=False), db.now(), goal_id))
    conn.commit()
    return jsonify({"goal": _goal_dict(conn.execute("SELECT * FROM growth_goals WHERE id = ?", (goal_id,)).fetchone())})


@bp.post("/api/growth/goals/<int:goal_id>/archive")
def goal_archive(goal_id: int):
    conn = _conn()
    conn.execute("UPDATE growth_goals SET status = 'archived', updated_at = ? WHERE id = ?", (db.now(), goal_id))
    conn.commit()
    return jsonify({"message": "目标已归档，历史阶段仍会保留。"})


def _goal_track(goal_type: str, current: int, target_date: str | None = None,
                exam_date: str | None = None) -> tuple[int, str]:
    """Choose a suitable shipped route without promising a complete syllabus.

    Exam goals with a near deadline move up one checkpoint early (CET4→second
    track). This is an explicit, previewed pacing choice, never an intelligence
    estimate; later targets never cancel the track earned by the diagnostic.
    """
    exam_types = {"cet4", "cet6", "postgraduate", "ielts", "toefl"}
    wanted = 2 if goal_type in {"cet6", "postgraduate", "ielts", "toefl"} else 1 if goal_type == "cet4" else 0
    reason = "按目标类型选择合适路线，不降低诊断起点。"
    if goal_type in exam_types and wanted < 2:
        today = date.today()
        dates = []
        for raw in (target_date, exam_date):
            try:
                if raw:
                    dates.append(date.fromisoformat(raw))
            except ValueError:
                pass
        near = min(dates) - today if dates else None
        if near is not None and 0 <= near.days <= 90:
            wanted += 1
            reason = "考试类目标在 90 天内，路线前移一档以更早接触限时综合；这只调整先后顺序，不承诺学完或达到分数。"
    track = max(current, wanted)
    if track > wanted:
        reason = "保留你当前或诊断确定的更高路线，不因新目标而降级。"
    elif track == current and current > wanted:
        reason = "保留当前更高路线。"
    return track, reason


def _goal_plan_meta() -> dict:
    try:
        return json.loads(db.setting("plan_meta", "{}") or "{}")
    except (TypeError, ValueError):
        return {}


def _goal_plan_synced(conn, goal) -> bool:
    if not goal:
        return False
    meta = _goal_plan_meta()
    # Version 1 metadata had no budget and was written by an earlier sync;
    # it cannot prove the rows follow the current goal's daily minutes.
    return bool(meta.get("schema") == 2 and meta.get("goal_id") == goal["id"]
                and meta.get("goal_type") == goal["goal_type"]
                and int(meta.get("daily_minutes") or 0) == int(goal["daily_minutes"] or 0)
                and len(conn.execute("SELECT 1 FROM plan_days").fetchall()) == study_plan.CYCLE_DAYS)


def _goal_route(goal, result) -> tuple[int, str]:
    """Use the goal's route and the diagnostic floor; never lower a earned track."""
    base = int((result or {}).get("track", 0))
    return _goal_track(goal["goal_type"], base, goal["target_date"], goal["exam_date"])


def _goal_days(conn, goal, track: int, minutes: int, start_day: int, cycle_no: int, existing: list[dict] | None = None) -> list[dict]:
    result = json.loads(planner._latest_diagnostic()["result_json"])
    rows = existing if existing is not None else [planner._decode_day(r) for r in conn.execute("SELECT * FROM plan_days ORDER BY day_no")]
    proposed = study_plan.generate_goal_plan(dict(goal), result, track=track, daily_minutes=minutes,
                                               start_day=start_day, existing=rows, cycle_no=cycle_no)
    # Keep the learner's chosen small-block lengths; the daily cap decides how
    # many of these blocks run, so goal replanning never resets pacing prefs.
    preferred = planner._module_minutes()
    for day in proposed:
        if day["day_no"] < start_day:
            continue
        for block in day["blocks"]:
            kind = planner.studio.TYPE_NAMES.get(block["type"])
            if kind in preferred:
                block["minutes"] = min(25, int(preferred[kind]))
    return proposed


def _sync_goal_plan(conn, goal) -> dict:
    """Materialize the active goal's 60-day cycle, keeping completed history.

    Saving/changing a goal is an explicit choice to study toward it.  If there
    is no plan yet it begins at day 1.  Mid-cycle it regenerates from the first
    unfinished day, retaining every completed day.  After a completed 60-day
    cycle it archives the old day records into snapshots before beginning the
    next cycle.
    """
    if goal is None or goal["status"] != "active":
        return {"applied": False, "message": "没有可匹配的当前目标。"}
    diagnostic = planner._latest_diagnostic()
    if not diagnostic:
        return {"applied": False, "needs_diagnostic": True, "message": "请先完成短诊断。"}
    result = json.loads(diagnostic["result_json"])
    meta = _goal_plan_meta()
    current_row = planner._today_row(conn)
    old_count = conn.execute("SELECT COUNT(*) AS n FROM plan_days").fetchone()["n"]
    new_cycle = current_row is None and old_count >= study_plan.CYCLE_DAYS
    cycle_no = int(meta.get("cycle_no", 0) or (1 if meta.get("goal_id") else 0)) + (1 if new_cycle and meta else 0)
    cycle_no = max(1, cycle_no)
    if current_row is None:
        start = 1
    else:
        current = planner._decode_day(current_row)
        started = any(b.get("done") for b in current.get("blocks", []))
        start = int(current["day_no"]) + (1 if started else 0)
        if start > study_plan.CYCLE_DAYS:
            return {"applied": False, "message": "当前 60 天周期已经完成，请查看学习档案并开始下一周期。"}
    if new_cycle:
        # Durable attempts and the readable progress card remain untouched.
        # Plan-only rows are restarted for the new cycle; archive old days first.
        try:
            conn.execute("CREATE TABLE IF NOT EXISTS plan_cycles (id INTEGER PRIMARY KEY AUTOINCREMENT, goal_id INTEGER, goal_title TEXT, goal_type TEXT, cycle_no INTEGER, archived_at TEXT, meta_json TEXT, days_json TEXT)")
            old_days = [planner._decode_day(r) for r in conn.execute("SELECT * FROM plan_days ORDER BY day_no").fetchall()]
            conn.execute("INSERT INTO plan_cycles(goal_id,goal_title,goal_type,cycle_no,archived_at,meta_json,days_json) VALUES (?,?,?,?,?,?,?)", (meta.get("goal_id"), meta.get("goal_title", ""), meta.get("goal_type", "custom"), int(meta.get("cycle_no", 1)), db.now(), json.dumps(meta, ensure_ascii=False), json.dumps(old_days, ensure_ascii=False)))
        except Exception:
            pass
        conn.execute("DELETE FROM plan_days")
        conn.execute("DELETE FROM bonus_completions")
        conn.execute("DELETE FROM day_evaluations")
    track, reason = _goal_route(goal, result)
    minutes = int(goal["daily_minutes"] or 70)
    existing = [] if new_cycle else [planner._decode_day(r) for r in conn.execute("SELECT * FROM plan_days ORDER BY day_no")]
    # Plans generated before block markers existed (or the old generic track)
    # keep their completed days with an accurate neutral attribution.
    if existing:
        for old_day in existing:
            if int(old_day["day_no"]) >= start:
                continue
            for block in old_day.get("blocks", []):
                if not block.get("goal_title"):
                    block.update(goal_id=meta.get("goal_id"), goal_type="custom",
                                 goal_title="先前学习计划（已完成）",
                                 phase_no=None, phase_name="先前已完成", cycle_no=int(meta.get("cycle_no", 1) or 1))
            # Persist the neutral attribution too: otherwise plan_get reads the
            # untouched legacy JSON and cannot show which goal owned this day.
            conn.execute("UPDATE plan_days SET blocks_json = ? WHERE day_no = ?", (json.dumps(old_day["blocks"], ensure_ascii=False), old_day["day_no"]))
    proposed = _goal_days(conn, goal, track, minutes, start, cycle_no, existing)
    if start <= study_plan.CYCLE_DAYS:
        conn.execute("DELETE FROM plan_days WHERE day_no >= ?", (start,))
        conn.execute("DELETE FROM bonus_completions WHERE day_no >= ?", (start,))
        for day in proposed:
            if int(day["day_no"]) < start:
                continue
            conn.execute("INSERT INTO plan_days(day_no,title,focus,target_minutes,blocks_json) VALUES (?,?,?,?,?)", (day["day_no"], day["title"], day["focus"], day["target_minutes"], json.dumps(day["blocks"], ensure_ascii=False)))
    conn.execute("UPDATE profile SET goal = ?, daily_minutes = ?, track_override = 'auto' WHERE id = 1", (goal["title"], minutes))
    conn.commit()
    meta = study_plan.plan_meta(dict(goal), study_plan.blueprint(goal["goal_type"]), cycle_no=cycle_no, start_day=start, synced_at=db.now(), track=track)
    meta["rationale"] = reason
    db.set_setting("plan_meta", json.dumps(meta, ensure_ascii=False))
    db.set_setting("plan_cycle_no", str(cycle_no))
    return {"applied": True, "start_day": start, "cycle_no": cycle_no, "track": track, "minutes": minutes, "reason": reason, "label": meta["label"]}


def _goal_replan_context(conn, goal) -> tuple[dict | None, str | None]:
    """Shared preview/apply context. Both now describe the goal-specific plan."""
    if not goal or goal["status"] != "active":
        return None, "这个目标已归档，请先选择当前目标。"
    if not planner._latest_diagnostic():
        return None, "请先完成短诊断，再生成与目标匹配的学习计划。"
    current_row = planner._today_row(conn)
    if not current_row:
        return None, "当前 60 天周期已完成；可保存新目标或下一周期重新开始。"
    current_day = planner._decode_day(current_row)
    has_progress = any(b.get("done") for b in current_day.get("blocks", []))
    start = current_day["day_no"] + (1 if has_progress else 0)
    if start > study_plan.CYCLE_DAYS:
        return None, "今天已经开始且没有剩余学习日；可只调整今日任务量。"
    profile = planner._profile()
    old_track = int(profile.get("track", 0))
    result = json.loads(planner._latest_diagnostic()["result_json"])
    new_track, pace_reason = _goal_route(goal, result)
    minutes = int(goal["daily_minutes"] or 70)
    meta = _goal_plan_meta()
    cycle_no = int(meta.get("cycle_no", 1) or 1)
    proposed = _goal_days(conn, goal, new_track, minutes, start, cycle_no)
    old_rows = conn.execute("SELECT day_no, title, focus FROM plan_days WHERE day_no >= ? ORDER BY day_no", (start,)).fetchall()
    new_meta = study_plan.plan_meta(dict(goal), study_plan.blueprint(goal["goal_type"]), cycle_no=cycle_no, start_day=start, synced_at=db.now(), track=new_track)
    new_meta["rationale"] = pace_reason
    return {"goal_id": goal["id"], "goal_title": goal["title"], "goal_updated_at": goal["updated_at"],
            "start_day": start, "old_track": old_track, "new_track": new_track,
            "old_days": [dict(r) for r in old_rows],
            "new_days": [{"day_no": d["day_no"], "title": d["title"], "focus": d["focus"]} for d in proposed if d["day_no"] >= start],
            "saved_through_day": start - 1, "minutes": minutes, "pace_reason": pace_reason,
            "goal_type": goal["goal_type"], "goal_label": new_meta["label"], "match_reason": new_meta["promise"],
            "cycle_days": study_plan.CYCLE_DAYS, "cycle_no": cycle_no, "meta": new_meta, "proposed": proposed}, None


@bp.post("/api/growth/goals/<int:goal_id>/plan-preview")
def goal_plan_preview(goal_id):
    conn = _conn()
    goal = conn.execute("SELECT * FROM growth_goals WHERE id = ?", (goal_id,)).fetchone()
    ctx, err = _goal_replan_context(conn, goal)
    if err:
        return jsonify({"error": err}), 409
    return jsonify({"preview": {k: v for k, v in ctx.items() if k not in ("proposed", "meta")}})


@bp.post("/api/growth/goals/<int:goal_id>/plan-apply")
def goal_plan_apply(goal_id):
    data = _json()
    conn = _conn()
    goal = conn.execute("SELECT * FROM growth_goals WHERE id = ?", (goal_id,)).fetchone()
    ctx, err = _goal_replan_context(conn, goal)
    if err:
        return jsonify({"error": err}), 409
    if data.get("confirm") is not True or data.get("goal_updated_at") != ctx["goal_updated_at"]:
        return jsonify({"error": "请先预览并确认最新目标对应的学习计划。"}), 409
    start = ctx["start_day"]
    conn.execute("DELETE FROM plan_days WHERE day_no >= ?", (start,))
    conn.execute("DELETE FROM bonus_completions WHERE day_no >= ?", (start,))
    for day in ctx["proposed"]:
        if day["day_no"] >= start:
            conn.execute("INSERT INTO plan_days(day_no,title,focus,target_minutes,blocks_json) VALUES (?,?,?,?,?)",
                         (day["day_no"], day["title"], day["focus"], day["target_minutes"], json.dumps(day["blocks"], ensure_ascii=False)))
    conn.execute("UPDATE profile SET goal = ?, daily_minutes = ? WHERE id = 1", (goal["title"], ctx["minutes"]))
    conn.commit()
    db.set_setting("plan_meta", json.dumps(ctx["meta"], ensure_ascii=False))
    return jsonify({"message": f"已按“{ctx['goal_label']}”目标重排第 {start}–60 个学习日；此前记录保留。", "today": planner.today_view(conn)})


def _json() -> dict:
    return request.get_json(silent=True) or {}


# Capability map: "learned" requires evidence, never just time spent.
SKILL_STAGES = [
    ("sounds", "发音与听辨", "能区分并跟读常见音，能听出陌生词的明显发音区别。"),
    ("words", "高频词与拼写", "看词能读、听音能拼，能用间隔复习保持。"),
    ("sentences", "句子骨架", "能找出主语和谓语，理解 be 动词、一般现在时及常见问句。"),
    ("reading", "阅读证据", "读短篇后能说主旨，并为答案指出原文依据。"),
    ("cloze", "语境与完形", "用上下文、搭配和句子连接判断空格，而不是只凭感觉。"),
    ("translation", "准确翻译", "中文意思不丢，英文时态、主谓和拼写基本正确。"),
    ("writing", "写作与修改", "能独立起草短文，根据反馈改出第二版，并说明改了什么。"),
    ("speaking", "口语表达", "能录下可回放的短回答，意思连贯，并愿意回听改进。"),
]


def skill_evidence() -> dict:
    conn = _conn()
    stats = planner.progress_stats()
    by_kind = {x["key"]: x for x in stats.get("by_kind", [])}
    manual = {r["item_key"]: dict(r) for r in conn.execute("SELECT * FROM curriculum_progress").fetchall()}
    diag = planner._latest_diagnostic()
    vocab_mastered = stats.get("vocab_mastered", 0)
    speaking_done = conn.execute("SELECT COUNT(*) AS n FROM speaking_attempts WHERE status IN ('recorded','evaluated')").fetchone()["n"]
    writing_done = conn.execute("SELECT COUNT(DISTINCT project_id) AS n FROM writing_versions").fetchone()["n"]
    stages = []
    for key, title, desc in SKILL_STAGES:
        k = {"words": "vocabulary", "sentences": "grammar", "translation": "translation"}.get(key, key)
        item = by_kind.get(k, {"attempts": 0, "correct": 0, "accuracy": None, "seconds": 0})
        count = item.get("attempts", 0)
        auto = "not_started"
        evidence = []
        if key == "words" and vocab_mastered >= 10:
            auto, evidence = "practicing", [f"已有 {vocab_mastered} 个词在连续作答中达标"]
        elif key == "writing" and writing_done >= 1:
            auto, evidence = "practicing", [f"已完成 {writing_done} 个写作项目的草稿"]
        elif key == "speaking" and speaking_done >= 1:
            auto, evidence = "practicing", [f"已保存 {speaking_done} 次口语录音"]
        elif key == "sounds" and diag:
            # planner stores the diagnostic domains as a JSON column on a sqlite Row.
            try:
                diag_domains = json.loads(diag["result_json"] or "{}").get("domains", [])
            except (ValueError, TypeError, KeyError, IndexError, AttributeError):
                diag_domains = []
            if any(isinstance(d, dict) and d.get("id") == "phonics" and d.get("status") == "tested" for d in diag_domains):
                auto, evidence = "practicing", ["已完成一次发音听辨，仍需持续回听"]
        elif count >= 3 and (item.get("accuracy") or 0) >= 0.8:
            auto, evidence = "evidenced", [f"该模块已主动作答 {count} 题，正确率约 {round((item.get('accuracy') or 0) * 100)}%"]
        elif count:
            auto, evidence = "practicing", [f"该模块已作答 {count} 题，正确率约 {round((item.get('accuracy') or 0) * 100)}%"]
        if item.get("seconds"):
            evidence.append(f"累计真实用时约 {round(item['seconds'] / 60)} 分钟")
        saved = manual.get(key, {})
        status = saved.get("status", auto)
        if saved.get("evidence_json"):
            ev = json.loads(saved["evidence_json"])
            evidence = ev.get("notes", evidence)
        stages.append({"key": key, "title": title, "description": desc, "status": status, "auto_status": auto, "evidence": evidence[:4], "exercises": count, "accuracy": item.get("accuracy")})
    return {"stages": stages, "note": "“见过/练过/有证据”是不同状态。累计 3 次主动答对才标记为有证据；这不等同于官方等级或考试分数。"}


@bp.get("/api/growth/skills")
def skills_get():
    return jsonify(skill_evidence())


@bp.post("/api/growth/skills/<key>")
def skill_update(key: str):
    if key not in {s[0] for s in SKILL_STAGES}:
        return jsonify({"error": "这项能力不存在。"}), 404
    data = _json()
    status = str(data.get("status", "practicing"))
    if status not in {"not_started", "practicing", "evidenced"}:
        return jsonify({"error": "能力状态无效。"}), 400
    notes = [str(x).strip()[:160] for x in data.get("evidence", []) if str(x).strip()][:4]
    conn = _conn()
    conn.execute("INSERT INTO curriculum_progress(item_key,status,evidence_json,updated_at) VALUES (?,?,?,?) ON CONFLICT(item_key) DO UPDATE SET status=excluded.status, evidence_json=excluded.evidence_json, updated_at=excluded.updated_at", (key, status, json.dumps({"notes": notes}, ensure_ascii=False), db.now()))
    conn.commit()
    return jsonify(skill_evidence())


def register(app):
    from . import speaking  # local import avoids a circular import at module load
    from . import writing_growth
    from . import assessment
    app.register_blueprint(bp)
    speaking.register(app)
    writing_growth.register(app)
    assessment.register(app)
