"""A small, no-hint band check. It is a local checkpoint, not an exam or score prediction."""
from __future__ import annotations

import json
import re
from datetime import datetime, timedelta

from flask import Blueprint, jsonify, request

from . import ai, ai_reviews, db
from .growth import bp as growth_bp

bp = Blueprint("band_assessment", __name__)

QUESTIONS = [
    {"id": "q1", "skill": "高频词", "prompt": "“想要”的英语单词是哪一个？", "options": ["want", "work", "water", "write"], "answer": 0},
    {"id": "q2", "skill": "高频词", "prompt": "“健康的”是哪一个词？", "options": ["busy", "early", "healthy", "careful"], "answer": 2},
    {"id": "q3", "skill": "拼写", "prompt": "哪一个拼写正确？", "options": ["freind", "freand", "fraind", "friend"], "answer": 3},
    {"id": "q4", "skill": "be 动词", "prompt": "I ___ a student.", "options": ["am", "is", "are"], "answer": 0},
    {"id": "q5", "skill": "第三人称单数", "prompt": "She ___ English every evening.", "options": ["study", "studies", "studying"], "answer": 1},
    {"id": "q6", "skill": "时态", "prompt": "I ___ to work by bus yesterday.", "options": ["go", "goes", "went", "going"], "answer": 2},
    {"id": "q7", "skill": "介词", "prompt": "I get up ___ six ___ the morning.", "options": ["on / at", "at / in", "in / on", "at / on"], "answer": 1},
    {"id": "q8", "skill": "句子结构", "prompt": "下面哪一句没有缺少主要动词？", "options": ["He is happy.", "She very busy.", "They at home.", "I my friend."], "answer": 0},
    {"id": "q9", "skill": "短阅读", "prompt": "Mia walks to work. She starts at nine, but she leaves home at eight. Why does she leave early?", "options": ["Because she likes to walk slowly.", "Because she wants to get there on time.", "Because her work starts at eight.", "Because she lives far from the shop."], "answer": 1},
    {"id": "q10", "skill": "翻译", "prompt": "选择“我每天六点起床”的正确表达。", "options": ["I get up at six every day.", "I am get up six every day.", "I get to six at every day.", "I getting up at six every day."], "answer": 0},
]

EXPRESSION_TASKS = {
    "writing": {
        "label": "写几句（短文表达）",
        "prompt": "用 3–5 句英语写一写：今天你做了哪些事？最近学会了哪个词或句子？接下来还想练什么？",
        "hint": "先自己写，不必用高级词；不会的词可以换一种简单说法。",
    },
    "speaking": {
        "label": "说 30–45 秒再转写",
        "prompt": "先不看稿，用英语说 30–45 秒：今天你做了哪些事？最近学会了什么？接下来还想练什么？然后在下方写下你实际说出的英文（或关键词）。",
        "hint": "只说给自己听也可以；转写时不确定拼写的词先用近似拼法记下。这里不录音、不做自动语音识别。",
    },
}


def _created_at(conn) -> datetime:
    row = conn.execute("SELECT created_at FROM profile WHERE id=1").fetchone()
    if row and row["created_at"]:
        try:
            return datetime.fromisoformat(row["created_at"])
        except ValueError:
            pass
    return datetime.now()


def _public_question(q):
    return {k: v for k, v in q.items() if k != "answer"}


def _expression(row, conn):
    if not row["expression_json"]:
        return None
    try:
        value = json.loads(row["expression_json"])
    except (TypeError, ValueError):
        return None
    if not isinstance(value, dict) or not str(value.get("response", "")).strip():
        return None
    mode = value.get("mode") if value.get("mode") in EXPRESSION_TASKS else "writing"
    response = str(value.get("response", ""))
    digest = ai_reviews.content_hash({"mode": mode, "prompt": value.get("prompt", ""), "response": response})
    value["mode_label"] = EXPRESSION_TASKS[mode]["label"]
    value["word_count"] = len(re.findall(r"[A-Za-z]+(?:['’-][A-Za-z]+)*", response))
    value["sentence_count"] = len([s for s in re.split(r"[.!?]+", response) if s.strip()])
    value["ai_review"] = ai_reviews.get(conn, "band_expression", row["id"], digest)
    value["local_note"] = "这份表达已保存在本机，尚未发送给 AI。" if not value["ai_review"] else "本地保存的原文仍在；AI 评估只针对这一份已提交的文字。"
    return value


def _list(conn):
    rows = conn.execute("SELECT * FROM band_assessments ORDER BY id DESC LIMIT 8").fetchall()
    return [{"id": r["id"], "band": r["band"], "status": r["status"], "result": json.loads(r["result_json"]) if r["result_json"] else None, "expression": _expression(r, conn), "started_at": r["started_at"], "completed_at": r["completed_at"]} for r in rows]


@growth_bp.get("/api/growth/band-check")
def band_home():
    conn = db.get_db()
    start = _created_at(conn)
    due = start + timedelta(days=14)
    now = datetime.now()
    available = now >= due
    return jsonify({"available": available, "due_date": due.date().isoformat(), "days_until": max(0, (due.date() - now.date()).days), "bands": [{"key": "band-a", "title": "基础综合小测", "range": "起步阶段", "question_count": len(QUESTIONS), "note": "检验已学内容是否还能独立想起；不排名，不当作官方考试分数。"}], "history": _list(conn), "expression_tasks": EXPRESSION_TASKS, "ai_configured": ai_reviews.configured()})


@growth_bp.post("/api/growth/band-check/start")
def band_start():
    conn = db.get_db()
    start = _created_at(conn)
    if datetime.now() < start + timedelta(days=14):
        return jsonify({"error": "距第一次开始还不到 14 天。先照常练习，到期后再做无提示小测。"}), 400
    cur = conn.execute("INSERT INTO band_assessments(band,status,started_at) VALUES (?,?,?)", ("band-a", "active", db.now()))
    conn.commit()
    return jsonify({"id": cur.lastrowid, "questions": [_public_question(q) for q in QUESTIONS], "note": "无提示小测：不显示答案或解析。选不出来可以跳过，猜一个不算掌握。"})


@growth_bp.post("/api/growth/band-check/<int:aid>/submit")
def band_submit(aid: int):
    conn = db.get_db()
    row = conn.execute("SELECT * FROM band_assessments WHERE id=?", (aid,)).fetchone()
    if not row:
        return jsonify({"error": "没有找到这次小测。"}), 404
    if row["status"] != "active":
        return jsonify({"error": "这次小测已经交卷，可在档案中查看结果。"}), 400
    answers = request.get_json(silent=True) or {}
    raw = answers.get("answers", {})
    if not isinstance(raw, dict):
        return jsonify({"error": "答案格式不正确。"}), 400
    details, correct, skipped = [], 0, 0
    weak = {}
    for q in QUESTIONS:
        choice = raw.get(q["id"])
        if choice is None:
            skipped += 1
            ok = False
        else:
            try:
                ok = int(choice) == q["answer"]
            except (TypeError, ValueError):
                ok = False
        correct += int(ok)
        if not ok:
            weak[q["skill"]] = weak.get(q["skill"], 0) + 1
        details.append({"id": q["id"], "skill": q["skill"], "correct": ok, "skipped": choice is None, "expected": q["options"][q["answer"]], "explanation": _why(q)})
    percent = round(correct / len(QUESTIONS) * 100)
    level = "基础较稳" if percent >= 80 else ("正在搭建" if percent >= 50 else "需要从基础重练")
    result = {"correct": correct, "total": len(QUESTIONS), "skipped": skipped, "percent": percent, "level": level, "details": details, "weak_skills": list(weak), "next_step": ("挑一个本轮答错或跳过的能力，回到对应模块做 3 道短练习，不等同于考试等级。" if correct < len(QUESTIONS) else "基础小测答得稳；下一步增加句子长度和篇章阅读，不把这次结果当作考试分数。"), "disclaimer": "这是对本次 10 道基础题的局部检查，不是官方等级、成绩预测或专业诊断。"}
    conn.execute("UPDATE band_assessments SET status='completed', answers_json=?, result_json=?, completed_at=? WHERE id=?", (json.dumps(raw, ensure_ascii=False), json.dumps(result, ensure_ascii=False), db.now(), aid))
    conn.commit()
    return jsonify({"result": result, "assessment_id": aid, "expression": _expression(conn.execute("SELECT * FROM band_assessments WHERE id=?", (aid,)).fetchone(), conn)})


@growth_bp.get("/api/growth/band-check/<int:aid>/expression")
def band_expression_get(aid: int):
    conn = db.get_db()
    row = conn.execute("SELECT * FROM band_assessments WHERE id=?", (aid,)).fetchone()
    if not row:
        return jsonify({"error": "没有找到这次小测。"}), 404
    return jsonify({"assessment_id": aid, "expression": _expression(row, conn), "tasks": EXPRESSION_TASKS, "ai_configured": ai_reviews.configured()})


@growth_bp.post("/api/growth/band-check/<int:aid>/expression")
def band_expression_save(aid: int):
    """Save an optional written/spoken-transcript reflection locally, never calling AI."""
    conn = db.get_db()
    row = conn.execute("SELECT * FROM band_assessments WHERE id=?", (aid,)).fetchone()
    if not row:
        return jsonify({"error": "没有找到这次小测。"}), 404
    if row["status"] != "completed":
        return jsonify({"error": "先交卷查看本次小测结果，再补充表达复盘。"}), 400
    data = request.get_json(silent=True) or {}
    mode = str(data.get("mode", "writing"))
    if mode not in EXPRESSION_TASKS:
        return jsonify({"error": "请选择“写几句”或“说后再转写”。"}), 400
    response = str(data.get("response", "")).replace("\r\n", "\n").strip()[:4000]
    if len(re.findall(r"[A-Za-z]+(?:['’-][A-Za-z]+)*", response)) < 2:
        return jsonify({"error": "先用英语写下至少两个词或一小句，再保存在本机。"}), 400
    payload = {"mode": mode, "prompt": EXPRESSION_TASKS[mode]["prompt"], "response": response, "saved_at": db.now()}
    conn.execute("UPDATE band_assessments SET expression_json=? WHERE id=?", (json.dumps(payload, ensure_ascii=False), aid))
    conn.commit()
    return jsonify({"assessment_id": aid, "expression": _expression(conn.execute("SELECT * FROM band_assessments WHERE id=?", (aid,)).fetchone(), conn)})


@growth_bp.post("/api/growth/band-check/<int:aid>/expression/ai-feedback")
def band_expression_ai_review(aid: int):
    """Evaluate the saved optional expression only after explicit consent."""
    if (request.get_json(silent=True) or {}).get("confirm") is not True:
        return jsonify({"error": "需要你明确确认，才会把这份表达文字发送给 AI 评估。"}), 400
    conn = db.get_db()
    row = conn.execute("SELECT * FROM band_assessments WHERE id=?", (aid,)).fetchone()
    if not row or row["status"] != "completed":
        return jsonify({"error": "先保存一份完成小测后的表达补充，再请 AI 评估。"}), 400
    expression = _expression(row, conn)
    if not expression:
        return jsonify({"error": "还没有保存表达补充。请先写下你的文字并点“保存在本机”。"}), 400
    raw = json.loads(row["expression_json"])
    mode, prompt, response = raw["mode"], raw["prompt"], raw["response"]
    digest = ai_reviews.content_hash({"mode": mode, "prompt": prompt, "response": response})
    existing = expression.get("ai_review")
    if existing:
        return jsonify({"assessment_id": aid, "expression": expression, "ai_review": existing, "cached": True})
    if mode == "speaking":
        situation = "学生不看稿口头说了 30–45 秒，下面是自己事后写下的转写（可能有拼写或听写误差）。你只评价可读到的用词、句型和表达组织，不能评价声音、发音、流利度或是否有照稿朗读。"
    else:
        situation = "学生写了一份 3–5 句的短文表达。"
    messages = [
        {"role": "system", "content": "你是温和、具体的中文英语表达教练。这是完成两周基础小测后自愿提交的“表达补充”，不是正式口语或限时写作考试，不要给百分制、等级证书或考试预测。请先给1到3条具体肯定，再指出最影响表达的1到3处文字问题并说明怎么改。仅返回JSON：{overall:'一句中文总评',strengths:[具体肯定],issues:[{point:'具体问题',original:'学生原文片段',suggestion:'更自然的改法及简单原因'}],next_step:'一个可在3分钟内完成的相近小练习'}。不要替你重写整段，不要编造原文。"},
        {"role": "user", "content": f"表达任务：{prompt}\n{situation}\n学生文字：\n{response}"},
    ]
    purpose = "阶段表达 AI 评估（口语转写）" if mode == "speaking" else "阶段表达 AI 评估（短文）"
    try:
        review = ai_reviews.ask(messages, issue_keys=("point", "original", "suggestion"), purpose=purpose, max_tokens=1100, timeout=45)
    except ai.AIError as exc:
        return jsonify({"error": str(exc), "local_saved": True}), 503
    except Exception:
        return jsonify({"error": "AI 评估暂时不可用；这份表达仍保存在本机，可以稍后再手动提交。", "local_saved": True}), 503
    if mode == "speaking":
        disclaimer = "AI 只读到你事后写下的转写，没有听到声音；不评价发音、流利度或是否背稿，不是口语考试评分。"
    else:
        disclaimer = "AI 只对这份主动提交的文字给补充建议，可能误判；不是考试分数或完整写作鉴定。"
    review.update({"disclaimer": disclaimer, "mode": mode})
    ai_reviews.save(conn, "band_expression", aid, digest, review)
    return jsonify({"assessment_id": aid, "expression": _expression(conn.execute("SELECT * FROM band_assessments WHERE id=?", (aid,)).fetchone(), conn), "ai_review": review})


def _why(q: dict) -> str:
    return {
        "q1": "want = 想要；work 是工作，water 是水，write 是写。",
        "q2": "healthy = 健康的；busy 忙碌，early 早，careful 小心。",
        "q3": "friend 的字母顺序是 f-r-i-e-n-d；可把它分成 fri-end 帮助拼写。",
        "q4": "第一人称 I 后使用 am：I am a student.",
        "q5": "主语 She 是第三人称单数，一般现在时 study → studies。",
        "q6": "yesterday 表明过去，go 的过去式是 went。",
        "q7": "具体钟点前用 at；一天中的时段用 in the morning。",
        "q8": "He is happy 有主语 He 和谓语 is；其余选项都缺少谓语或搭配不完整。",
        "q9": "她八点出门、九点开始工作，比九点更早出发是为了准时到；原文说步行但没说因为喜欢慢走。",
        "q10": "一般现在时表示日常；主语 I 后接 get up，不用 am get up；every day 用在句末。",
    }.get(q["id"], "")


def register(app):
    app.register_blueprint(bp)
