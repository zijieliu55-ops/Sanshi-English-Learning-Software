"""Draft → feedback → revision → final copy, with every version kept locally."""
from __future__ import annotations

import json
import re
from datetime import date, timedelta

from flask import Blueprint, jsonify, request

from . import ai, ai_reviews, db, offline_rules
from .growth import bp as growth_bp

bp = Blueprint("writing_growth", __name__)

TEMPLATES = [
    {"key": "note", "title": "给明天的自己一张便条", "genre": "便条", "prompt": "写一张 3–5 句英文便条，提醒明天的自己：几点做什么、为什么要做、做完是什么感觉。", "audience": "明天的自己", "purpose": "提醒并鼓励自己", "word_target": 45, "frames": ["Tomorrow I will …", "I want to … because …", "It will make me feel …"]},
    {"key": "email", "title": "向同事或老师说明一个小请求", "genre": "邮件", "prompt": "你临时有事，想在周一下午请两个小时的假。写一封简短英文邮件：问候、说明请求、给出原因和你能补上的安排。", "audience": "同事或老师", "purpose": "礼貌地提出请求", "word_target": 70, "frames": ["I'm writing to ask …", "Could I …?", "I will …"]},
    {"key": "opinion", "title": "我想坚持的一个习惯", "genre": "观点短文", "prompt": "写一段 5–7 句短文：你想坚持什么习惯？为什么？你准备怎么开始？不要求高级词，要让人看懂你的理由。", "audience": "一位朋友", "purpose": "说明观点和理由", "word_target": 75, "frames": ["I want to start …", "It is important because …", "First, I will …"]},
    {"key": "story", "title": "一次学会新东西的经历", "genre": "记叙短文", "prompt": "用 6–8 句讲一次你学习新技能的经历：开始时遇到什么困难、怎样练、后来有什么变化、你明白了什么。用一般过去时讲过去的事。", "audience": "想学新技能的朋友", "purpose": "分享经历和收获", "word_target": 90, "frames": ["Last year, I tried to …", "At first, I could not …", "I practised …", "Now I know …"]},
]


def _json():
    return request.get_json(silent=True) or {}


def _words(text: str) -> list[str]:
    return re.findall(r"[A-Za-z]+(?:['’-][A-Za-z]+)*", text)


def _sentences(text: str) -> int:
    return len([s for s in re.split(r"[.!?]+", text) if s.strip()])


def _queue_writing_mistakes(conn, project_id: int, issues: list[dict]) -> int:
    """Turn machine-correctable local writing findings into real review items.

    A full essay is too broad to retry by exact answer. For each clear local
    finding we re-run the same conservative rules on the quoted fragment; only
    fragments with a concrete, different correction enter the wrong-answer book.
    The normal review endpoints then schedule and grade them like other items.
    """
    queued = 0
    tomorrow = (date.today() + timedelta(days=1)).isoformat()
    for issue in issues:
        original = str(issue.get("original", "")).strip()
        if not original:
            continue
        corrected, _ = offline_rules.apply_rules(original)
        corrected = corrected.strip()
        norm = lambda value: re.sub(r"\s+", " ", re.sub(r"[^a-z0-9\s]", "", value.lower())).strip()
        if not norm(corrected) or norm(corrected) == norm(original):
            continue
        pattern = re.sub(r"[^a-z0-9]+", "-", norm(original)).strip("-")[:100]
        if not pattern:
            continue
        ref = f"writing:{pattern}"
        explanation = f"{issue.get('message', '')} {issue.get('suggestion', '')} 来自你的写作，原片段：{original}".strip()
        row = conn.execute("SELECT id FROM mistakes WHERE kind='writing' AND ref_id=? ORDER BY id DESC LIMIT 1", (ref,)).fetchone()
        if row:
            conn.execute(
                "UPDATE mistakes SET prompt=?, user_answer=?, correct_answer=?, explanation=?, next_review=?, review_count=0, resolved_at=NULL WHERE id=?",
                (original, original, corrected, explanation, tomorrow, row["id"]),
            )
        else:
            conn.execute(
                "INSERT INTO mistakes(kind, ref_id, prompt, user_answer, correct_answer, explanation, created_at, next_review) VALUES (?,?,?,?,?,?,?,?)",
                ("writing", ref, original, original, corrected, explanation, db.now(), tomorrow),
            )
        queued += 1
    return queued


def _project(row) -> dict:
    d = dict(row)
    d["template"] = next((t["key"] for t in TEMPLATES if t["title"] == d["title"]), "custom")
    return d


def _versions(conn, project_id: int) -> list[dict]:
    rows = conn.execute("SELECT * FROM writing_versions WHERE project_id=? ORDER BY version_no", (project_id,)).fetchall()
    out, prev_words = [], set()
    for row in rows:
        d = dict(row)
        d["feedback"] = json.loads(d.pop("feedback_json")) if d.get("feedback_json") else None
        d["ai_review"] = ai_reviews.get(conn, "writing", d["id"], ai_reviews.content_hash(d["content"])) if d.get("content", "").strip() else None
        words = _words(d["content"])
        d["word_count"] = len(words)
        d["sentence_count"] = _sentences(d["content"])
        d["is_empty"] = not d["content"].strip()
        current = {w.lower() for w in words}
        d["changes"] = {"added_words": sorted(current - prev_words)[:15], "removed_words": sorted(prev_words - current)[:15]} if prev_words else None
        prev_words = current
        out.append(d)
    return out


@growth_bp.get("/api/growth/writing")
def writing_home():
    conn = db.get_db()
    rows = conn.execute("SELECT * FROM writing_projects ORDER BY updated_at DESC, id DESC LIMIT 20").fetchall()
    items = []
    for row in rows:
        p = _project(row)
        versions = _versions(conn, row["id"])
        latest = versions[-1] if versions else None
        p.update({"latest_word_count": len(_words(latest["content"])) if latest else 0, "version_count": len(versions), "has_feedback": bool(latest and latest.get("feedback"))})
        items.append(p)
    return jsonify({"templates": TEMPLATES, "projects": items, "principles": ["先自己写，再看反馈。", "不把 AI 的整篇范文当作你的答案。", "每次只改一两处，保留原意和自己的声音。", "本地规则只检查明确模式；它不声称能判断所有语法和表达优劣。"]})


@growth_bp.post("/api/growth/writing/projects")
def writing_create():
    data = _json()
    tpl = next((t for t in TEMPLATES if t["key"] == data.get("template")), None)
    if tpl:
        fields = {"task_key": tpl["key"], "title": tpl["title"], "genre": tpl["genre"], "prompt": tpl["prompt"], "audience": tpl["audience"], "purpose": tpl["purpose"], "word_target": tpl["word_target"]}
    elif data.get("custom") or data.get("title"):
        title = str(data.get("title", "")).strip()[:80]
        prompt = str(data.get("prompt", "")).strip()[:1000]
        if not title or not prompt:
            return jsonify({"error": "自定义写作至少要有题目和具体要求。"}), 400
        try:
            target = max(20, min(400, int(data.get("word_target", 80))))
        except (TypeError, ValueError):
            target = 80
        fields = {"task_key": "custom", "title": title, "genre": str(data.get("genre", "自由写作"))[:30] or "自由写作", "prompt": prompt, "audience": str(data.get("audience", "读者"))[:60], "purpose": str(data.get("purpose", "表达清楚"))[:120], "word_target": target}
    else:
        return jsonify({"error": "请选择一个写作任务，或填写自己的题目。"}), 400
    now = db.now()
    conn = db.get_db()
    cur = conn.execute("INSERT INTO writing_projects(task_key,title,genre,prompt,audience,purpose,word_target,status,current_version,created_at,updated_at) VALUES (?,?,?,?,?,?,?,?,?,?,?)", (fields["task_key"], fields["title"], fields["genre"], fields["prompt"], fields["audience"], fields["purpose"], fields["word_target"], "draft", 1, now, now))
    conn.commit()
    return jsonify({"project": _project(conn.execute("SELECT * FROM writing_projects WHERE id=?", (cur.lastrowid,)).fetchone()), "versions": []})


@growth_bp.get("/api/growth/writing/projects/<int:project_id>")
def writing_detail(project_id):
    conn = db.get_db()
    row = conn.execute("SELECT * FROM writing_projects WHERE id=?", (project_id,)).fetchone()
    if not row:
        return jsonify({"error": "没有找到这份写作。"}), 404
    return jsonify({"project": _project(row), "versions": _versions(conn, project_id), "template": next((t for t in TEMPLATES if t["key"] == row["task_key"]), None), "ai_configured": ai_reviews.configured()})


@growth_bp.post("/api/growth/writing/projects/<int:project_id>/draft")
def writing_draft(project_id):
    conn = db.get_db()
    project = conn.execute("SELECT * FROM writing_projects WHERE id=?", (project_id,)).fetchone()
    if not project:
        return jsonify({"error": "没有找到这份写作。"}), 404
    text = str(_json().get("content", "")).replace("\r\n", "\n").strip()[:12000]
    if not text:
        return jsonify({"error": "先写下你想表达的内容，再保存。"}), 400
    rows = conn.execute("SELECT * FROM writing_versions WHERE project_id=? ORDER BY version_no DESC", (project_id,)).fetchall()
    now = db.now()
    if not rows:
        conn.execute("INSERT INTO writing_versions(project_id,version_no,content,created_at) VALUES (?,?,?,?)", (project_id, 1, text, now))
        status = "draft"
    elif not rows[0]["content"].strip():
        conn.execute("UPDATE writing_versions SET content=?, created_at=? WHERE id=?", (text, now, rows[0]["id"]))
        status = "draft"
    elif rows[0]["content"].strip() == text:
        status = project["status"]
    elif rows[0]["feedback_json"]:
        conn.execute("INSERT INTO writing_versions(project_id,version_no,content,created_at) VALUES (?,?,?,?)", (project_id, rows[0]["version_no"] + 1, text, now))
        status = "revising"
    else:
        # Unsent edits stay in the same draft; a version is born after feedback.
        conn.execute("UPDATE writing_versions SET content=?, created_at=? WHERE id=?", (text, now, rows[0]["id"]))
        status = "draft"
    conn.execute("UPDATE writing_projects SET status=?, current_version=(SELECT MAX(version_no) FROM writing_versions WHERE project_id=?), updated_at=? WHERE id=?", (status, project_id, now, project_id))
    conn.commit()
    return jsonify({"project": _project(conn.execute("SELECT * FROM writing_projects WHERE id=?", (project_id,)).fetchone()), "versions": _versions(conn, project_id)})


@growth_bp.post("/api/growth/writing/projects/<int:project_id>/feedback")
def writing_feedback(project_id):
    conn = db.get_db()
    project = conn.execute("SELECT * FROM writing_projects WHERE id=?", (project_id,)).fetchone()
    if not project:
        return jsonify({"error": "没有找到这份写作。"}), 404
    row = conn.execute("SELECT * FROM writing_versions WHERE project_id=? ORDER BY version_no DESC LIMIT 1", (project_id,)).fetchone()
    if not row or len(_words(row["content"])) < 2:
        return jsonify({"error": "先保存至少两个英文词，再来查看反馈。"}), 400
    text = row["content"]
    revised, issues = offline_rules.apply_rules(text)
    wc, sc = len(_words(text)), _sentences(text)
    strengths = [f"你已经独立写下约 {wc} 个英文词、{sc} 个句子——先有真实草稿，反馈才有用。"]
    cats = {"grammar": [], "word_choice": [], "cohesion": [], "organization": []}
    mapping = {"句首与专有名词大写": "organization", "句末标点": "organization", "中文标点与英文标点": "organization", "逗号、句号后的空格": "organization", "常见拼写": "word_choice", "高频拼写": "word_choice"}
    for issue in issues:
        cat = issue.get("category", "")
        if "搭配" in cat:
            group = "word_choice"
        elif "连接" in cat:
            group = "cohesion"
        elif "组织" in cat or "主题" in cat:
            group = "organization"
        else:
            group = "grammar"
        cats[group].append(issue.get("message", ""))
    if not issues:
        strengths.append("本地规则没有发现明确的模板错误；这说明基础形式较整洁，但不等于文章已经完美。")
    elif len(issues) == 1:
        strengths.append("绝大多数句子没有被本地规则拦下，先把一个明确的问题改好。")
    else:
        strengths.append("你已经在尝试把想法写成完整段落，接下来不用重写全部，只改最影响理解的地方。")
    local_issues = [{"category": i.get("category", "语法"), "original": i.get("original", ""), "message": i.get("message", ""), "suggestion": i.get("suggestion", "")} for i in issues[:10]]
    review_items = _queue_writing_mistakes(conn, project_id, local_issues)
    feedback = {
        "source": "local",
        "word_count": wc, "sentence_count": sc,
        "strengths": strengths,
        "issues": local_issues,
        "categories": {k: ("；".join(v)[:320] if v else "本地规则没有发现这一类的明确问题；这不是全面鉴定。") for k, v in cats.items()},
        "revised_text": revised if revised.strip() != text.strip() else None,
        "next_step": (("先把第一处修改落实到自己的句子里，再把改后版本保存为下一稿。" if local_issues else "自己读两遍：每句有没有主语和动作？能否用更准确的词替换一个模糊词？改一处再存下一稿。")),
        "disclaimer": "本地反馈只检查有限、明确的规则；不评价全部语法、思想深度或考试分数。",
        "review_items": review_items,
    }
    conn.execute("UPDATE writing_versions SET feedback_json=? WHERE id=?", (json.dumps(feedback, ensure_ascii=False), row["id"]))
    conn.execute("UPDATE writing_projects SET status=CASE WHEN status IN ('final','draft') THEN 'reviewed' ELSE status END, updated_at=? WHERE id=?", (db.now(), project_id))
    conn.commit()
    return jsonify({"project": _project(conn.execute("SELECT * FROM writing_projects WHERE id=?", (project_id,)).fetchone()), "versions": _versions(conn, project_id), "feedback": feedback})


@growth_bp.post("/api/growth/writing/projects/<int:project_id>/versions/<int:version_id>/ai-feedback")
def writing_ai_feedback(project_id, version_id):
    """Deep AI feedback, only after the learner explicitly submits this version."""
    if _json().get("confirm") is not True:
        return jsonify({"error": "需要你明确确认，才会把这篇草稿发送给 AI 深评。"}), 400
    conn = db.get_db()
    project = conn.execute("SELECT * FROM writing_projects WHERE id=?", (project_id,)).fetchone()
    row = conn.execute("SELECT * FROM writing_versions WHERE id=? AND project_id=?", (version_id, project_id)).fetchone()
    if not project or not row:
        return jsonify({"error": "没有找到这一稿。"}), 404
    latest = conn.execute("SELECT id FROM writing_versions WHERE project_id=? ORDER BY version_no DESC LIMIT 1", (project_id,)).fetchone()
    if not latest or latest["id"] != version_id:
        return jsonify({"error": "只能对当前最新一稿手动请 AI 深评，先保存新稿后再提交。"}), 400
    if len(_words(row["content"])) < 2 or not row["feedback_json"]:
        return jsonify({"error": "先完成本地批改并保存至少两个英文词，再另行选择 AI 深评。"}), 400
    text = row["content"]
    digest = ai_reviews.content_hash(text)
    existing = ai_reviews.get(conn, "writing", version_id, digest)
    if existing:
        return jsonify({"project": _project(project), "versions": _versions(conn, project_id), "ai_review": existing, "cached": True})
    messages = [
        {"role": "system", "content": "你是温和严谨的中文英语写作教师。学生已独立完成草稿，并主动选择让你深评。请只返回JSON：{overall:'一句中文总评',strengths:[2到4条具体中文肯定],issues:[{category:'语法'|'用词'|'句子连接'|'内容组织'|'任务完成',original:'学生原文片段',message:'问题和原因',suggestion:'具体改法'}],next_step:'一个可独立完成的修改动作',example:'保留学生原意的最小修改示例'}。先肯定再提具体问题，每次只指出最影响理解的2到4处；不要整篇换成教师自己的文章，不要编造学生没写的内容；不评价考试分数。"},
        {"role": "user", "content": f"题目：{project['prompt']}\n读者：{project['audience']}；目的：{project['purpose']}；建议词数：{project['word_target']}\n学生本稿原文：\n{text}"},
    ]
    try:
        review = ai_reviews.ask(messages, issue_keys=("category", "original", "message", "suggestion"), purpose="写作 AI 深评", max_tokens=1800, timeout=55, temperature=0.25, allow_example=True)
    except ai.AIError as exc:
        return jsonify({"error": str(exc), "local_saved": True}), 503
    except Exception:
        return jsonify({"error": "AI 深评暂时不可用；这一稿和本地反馈都已保存，可以稍后再手动提交。", "local_saved": True}), 503
    review.update({"word_count": len(_words(text)), "disclaimer": "AI 只对本次主动提交的文字给建议，可能误判；不是考试分数，不替代教师或完整语法鉴定。", "version_id": version_id, "version_no": row["version_no"]})
    saved = ai_reviews.save(conn, "writing", version_id, digest, review)
    return jsonify({"project": _project(project), "versions": _versions(conn, project_id), "ai_review": saved})


@growth_bp.post("/api/growth/writing/projects/<int:project_id>/final")
def writing_final(project_id):
    conn = db.get_db()
    project = conn.execute("SELECT * FROM writing_projects WHERE id=?", (project_id,)).fetchone()
    if not project:
        return jsonify({"error": "没有找到这份写作。"}), 404
    latest = conn.execute("SELECT * FROM writing_versions WHERE project_id=? ORDER BY version_no DESC LIMIT 1", (project_id,)).fetchone()
    if not latest or len(_versions(conn, project_id)) < 2:
        return jsonify({"error": "先保存一稿、查看反馈，再改出第二稿，才能标为定稿。"}), 400
    conn.execute("UPDATE writing_projects SET status='final', updated_at=? WHERE id=?", (db.now(), project_id))
    conn.commit()
    return jsonify({"project": _project(conn.execute("SELECT * FROM writing_projects WHERE id=?", (project_id,)).fetchone()), "message": "已标为定稿；修改前后的版本都留在档案里。"})


def register(app):
    app.register_blueprint(bp)
