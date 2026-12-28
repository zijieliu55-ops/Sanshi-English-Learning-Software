"""Speaking studio: local recordings, playback, optional transcripts and guided role-play."""
from __future__ import annotations

import json
import re
import uuid
from difflib import SequenceMatcher
from pathlib import Path

from flask import Blueprint, current_app, jsonify, request, send_file

from . import ai, ai_reviews, db
from .growth import bp as growth_bp

bp = Blueprint("speaking", __name__)

TASKS = [
    {"key": "greet", "kind": "repeat", "level": "入门", "title": "先打个招呼", "prompt": "Hello. I am a student.", "zh": "你好，我是一名学生。", "tips": ["Hello 的 h 要送气，不要把 /h/ 吞掉。", "student 重音在第一个音节 STU-dent。"]},
    {"key": "morning", "kind": "repeat", "level": "基础", "title": "说一句早晨", "prompt": "I get up at six and go to work by bus.", "zh": "我六点起床，然后坐公交车去上班。", "tips": ["get up 连起来读，up 的 p 轻收。", "在 and 后停半拍，再读 go to work by bus。"]},
    {"key": "reason", "kind": "repeat", "level": "进阶", "title": "带原因的长句", "prompt": "Last night I read a short story because I wanted to relax.", "zh": "昨晚我读了一篇短篇故事，因为我想放松一下。", "tips": ["主句读完在 because 前短暂换气。", "wanted 结尾的 /d/ 轻，不要多加一个音节。"]},
    {"key": "mornings", "kind": "describe", "level": "入门", "title": "用 3–5 句说说你的早晨", "prompt": "用英语说 3–5 句：几点起床、做什么、怎么去上班或上学、感觉如何。", "zh": "先想好中文，再用学过的短句说。不会的词就换简单说法。", "tips": ["先说清楚 Time：I get up at …", "再说 Action：I eat breakfast / go to work …", "不会说的词可以换成 you know / a thing，但尽量用学过的词。"]},
    {"key": "workday", "kind": "describe", "level": "基础", "title": "40 秒说说你的一天", "prompt": "用英语说 5–7 句，带两个时间连接词（first, then, after that）。", "zh": "不用写作文，只要能连续说出来，卡顿也没关系。", "tips": ["按时间顺序说，不用每句都用高级词。", "记得第三人称不是你现在要担心的事；说自己的事用一般现在时即可。"]},
]

SCENARIOS = [
    {"key": "greet", "emoji": "👋", "title": "第一次见面", "scene": "新同事在茶水间向你问候。", "opening": "Hi! I'm Alex. Nice to meet you.", "role": "友好的新同事 Alex", "turns": [{"tip": "回应问候，并介绍自己的名字。", "example": "Nice to meet you, Alex. I'm {name}."}, {"tip": "回答你来自哪里或在哪工作。", "example": "I'm from China. I work in a school."}, {"tip": "问对方一个简单问题。", "example": "What do you do, Alex?"}, {"tip": "礼貌结束对话。", "example": "Nice talking to you. See you later!"}]},
    {"key": "cafe", "emoji": "☕", "title": "在咖啡店点单", "scene": "你走进一家咖啡店，服务生朝你微笑。", "opening": "Good morning! What can I get for you?", "role": "咖啡店店员", "turns": [{"tip": "点一种饮料。", "example": "I'd like a coffee, please."}, {"tip": "回答大小杯。", "example": "A small one, please."}, {"tip": "店员问堂食还是带走：For here or to go?", "example": "To go, please."}, {"tip": "问多少钱。", "example": "How much is it?"}]},
    {"key": "directions", "emoji": "🧭", "title": "向路人问路", "scene": "你想去最近的地铁站，但是手机没电了。", "opening": "Excuse me? You look a little lost. Can I help?", "role": "热心的路人", "turns": [{"tip": "先说 Excuse me，再问地铁站怎么走。", "example": "Excuse me. How can I get to the subway station?"}, {"tip": "请对方说慢一点或再说一次。", "example": "Could you say that again, please?"}, {"tip": "确认怎么走。", "example": "Go straight and turn left at the bank?"}, {"tip": "道谢。", "example": "Thank you so much for your help."}]},
    {"key": "hotel", "emoji": "🏨", "title": "酒店入住", "scene": "你到达酒店前台，拿出预订信息。", "opening": "Good evening! Welcome. Do you have a reservation?", "role": "酒店前台", "turns": [{"tip": "回答是的，预订名字是 Li Ming。", "example": "Yes, I do. The name is Li Ming."}, {"tip": "说出需要住两晚。", "example": "I'd like to stay for two nights."}, {"tip": "前台问要不要早餐：Would you like breakfast?", "example": "Yes, please. What time is breakfast?"}, {"tip": "问 Wi-Fi 密码。", "example": "Could I have the Wi-Fi password, please?"}]},
]


def _json():
    return request.get_json(silent=True) or {}


def _dir() -> Path:
    configured = current_app.config.get("GROWTH_RECORDINGS")
    p = Path(configured) if configured else Path(current_app.config["DATABASE"]).parent / "recordings"
    p.mkdir(parents=True, exist_ok=True)
    return p


def _norm(text: str) -> str:
    return " ".join(re.findall(r"[a-z0-9']+", text.lower().replace("’", "'")))


def _attempt(row) -> dict:
    d = dict(row)
    d["has_audio"] = bool(d.get("session_token") and (_dir() / f"{d['session_token']}.webm").exists())
    d["audio_url"] = f"/api/growth/speaking/audio/{d['session_token']}" if d["has_audio"] else None
    d["feedback"] = json.loads(d.pop("feedback_json", "{}") or "{}")
    if d.get("transcript"):
        d["ai_review"] = ai_reviews.get(db.get_db(), "speaking", d["id"], ai_reviews.content_hash(d["transcript"]))
    return d


@growth_bp.get("/api/growth/speaking/tasks")
def speaking_tasks():
    rows = db.get_db().execute("SELECT * FROM speaking_attempts ORDER BY id DESC LIMIT 30").fetchall()
    return jsonify({"tasks": TASKS, "attempts": [_attempt(r) for r in rows], "scenarios": [{k: v for k, v in s.items() if k != "turns"} for s in SCENARIOS], "ai_configured": ai_reviews.configured()})


@growth_bp.post("/api/growth/speaking/record")
def speaking_record():
    """Append a MediaRecorder chunk. Repeated calls with one token make a single take."""
    form = request.form
    token = str(form.get("token", "")).strip().lower()
    if not re.fullmatch(r"[a-f0-9]{12,40}", token):
        token = uuid.uuid4().hex[:24]
    row = db.get_db().execute("SELECT * FROM speaking_attempts WHERE session_token = ?", (token,)).fetchone()
    mime = str(form.get("mime_type", ""))[:80]
    audio = request.files.get("audio")
    path = _dir() / f"{token}.webm"
    if audio:
        blob = audio.read(3 * 1024 * 1024 + 1)
        if len(blob) > 3 * 1024 * 1024:
            return jsonify({"error": "这一段录音片段太大了，请缩短后再录。"}), 413
        if blob:
            with path.open("ab") as fh:
                fh.write(blob)
    if path.exists() and path.stat().st_size > 22 * 1024 * 1024:
        path.unlink(missing_ok=True)
        return jsonify({"error": "一次录音请控制在约 2 分钟内，再试一次。"}), 413
    duration = max(0.0, min(900.0, float(form.get("duration", 0) or 0)))
    final = str(form.get("final", "")).lower() in {"1", "true", "yes"}
    now = db.now()
    conn = db.get_db()
    if row:
        # Never overwrite a finished take if a delayed chunk arrives.
        if row["status"] not in {"recording", "draft"}:
            return jsonify({"attempt": _attempt(row), "ignored": True})
        status = "recorded" if final and path.exists() and path.stat().st_size > 44 else row["status"]
        conn.execute("UPDATE speaking_attempts SET duration_seconds=?, audio_name=?, mime_type=?, status=?, updated_at=? WHERE id=?", (duration, f"{token}.webm" if status != "recording" else None, mime, status, now, row["id"]))
        attempt_id = row["id"]
    else:
        status = "recorded" if final and path.exists() and path.stat().st_size > 44 else "recording"
        cur = conn.execute("INSERT INTO speaking_attempts(task_key,stage,prompt_text,transcript,duration_seconds,audio_name,mime_type,session_token,status,created_at,updated_at) VALUES (?,?,?,?,?,?,?,?,?,?,?)", (str(form.get("task_key", ""))[:40], str(form.get("stage", "repeat"))[:20], str(form.get("prompt", ""))[:1500], str(form.get("transcript", ""))[:4000], duration, f"{token}.webm" if status != "recording" else None, mime, token, status, now, now))
        attempt_id = cur.lastrowid
    conn.commit()
    return jsonify({"attempt": _attempt(conn.execute("SELECT * FROM speaking_attempts WHERE id=?", (attempt_id,)).fetchone())})


@growth_bp.get("/api/growth/speaking/audio/<token>")
def speaking_audio(token):
    if not re.fullmatch(r"[a-f0-9]{12,40}", token):
        return jsonify({"error": "录音不存在。"}), 404
    path = _dir() / f"{token}.webm"
    if not path.exists():
        return jsonify({"error": "这条录音尚未保存或已被清理。"}), 404
    response = send_file(path, mimetype="audio/webm", conditional=True, max_age=0)
    response.headers["Cache-Control"] = "no-store"
    return response


@growth_bp.post("/api/growth/speaking/<int:attempt_id>/feedback")
def speaking_feedback(attempt_id):
    conn = db.get_db()
    row = conn.execute("SELECT * FROM speaking_attempts WHERE id=?", (attempt_id,)).fetchone()
    if not row:
        return jsonify({"error": "没有找到这条录音。"}), 404
    data = _json()
    transcript = str(data.get("transcript", row["transcript"] or "")).strip()[:4000]
    if len(transcript) < 2:
        return jsonify({"error": "请先回放录音，把听到的句子（或关键词）写进转写框。离线版不做假语音识别。"}), 400
    task = next((t for t in TASKS if t["kind"] == "repeat" and t["prompt"] == row["prompt_text"]), None)
    local = _local_speech_feedback(row["prompt_text"], transcript, task, bool(row["prompt_text"]))
    feedback = local
    feedback["transcript"] = transcript
    conn.execute("UPDATE speaking_attempts SET transcript=?, feedback_json=?, status='evaluated', updated_at=? WHERE id=?", (transcript, json.dumps(feedback, ensure_ascii=False), db.now(), attempt_id))
    conn.commit()
    return jsonify({"attempt": _attempt(conn.execute("SELECT * FROM speaking_attempts WHERE id=?", (attempt_id,)).fetchone()), "feedback": feedback})


@growth_bp.post("/api/growth/speaking/<int:attempt_id>/ai-feedback")
def speaking_ai_feedback(attempt_id):
    """Send a previously saved transcript to AI only after an explicit click."""
    data = _json()
    if data.get("confirm") is not True:
        return jsonify({"error": "需要你明确确认，才会把这条转写发送给 AI。"}), 400
    conn = db.get_db()
    row = conn.execute("SELECT * FROM speaking_attempts WHERE id=?", (attempt_id,)).fetchone()
    if not row:
        return jsonify({"error": "没有找到这条口语记录。"}), 404
    transcript = str(row["transcript"] or "").strip()
    if len(transcript) < 2 or row["status"] != "evaluated" or not row["feedback_json"]:
        return jsonify({"error": "请先点“本地检查并保存转写”，有本地记录后才能另行选择 AI 批改。"}), 400
    digest = ai_reviews.content_hash(transcript)
    existing = ai_reviews.get(conn, "speaking", attempt_id, digest)
    if existing:
        return jsonify({"attempt": _attempt(row), "ai_review": existing, "cached": True})
    messages = [
        {"role": "system", "content": "你是温和、具体的中文英语口语教练。你只看到学生回放后写下的英文转写，并没有听到录音，绝不能假装听到了音频、评价发音音色或流利度。请先给1到3条具体肯定，再指出最多3处文字/表达问题，并给一个30秒内能完成的小练习。仅返回JSON：{overall:'一句中文总评',strengths:[中文],issues:[{point:'具体问题（可引用转写中的词句）',suggestion:'一个可执行改法'}],next_step:'一个小练习'}。不要代写整段答案。"},
        {"role": "user", "content": f"口语任务：{row['prompt_text'] or '自由短回答'}\n学生回放后保存的转写：{transcript}"},
    ]
    try:
        review = ai_reviews.ask(messages, issue_keys=("point", "suggestion"), purpose="口语转写 AI 批改", max_tokens=1100, timeout=45)
    except ai.AIError as exc:
        return jsonify({"error": str(exc), "local_saved": True}), 503
    except Exception:
        return jsonify({"error": "AI 批改暂时不可用；转写和本地检查都已保留，可以稍后再手动提交。", "local_saved": True}), 503
    review.update({"transcript": transcript, "disclaimer": "AI 仅依据你保存的转写文本给建议，没有听到音频；不评价发音、流利度或口音，也不是口语考试评分。"})
    saved = ai_reviews.save(conn, "speaking", attempt_id, digest, review)
    return jsonify({"attempt": _attempt(conn.execute("SELECT * FROM speaking_attempts WHERE id=?", (attempt_id,)).fetchone()), "ai_review": saved})


def _local_speech_feedback(expected: str, transcript: str, task, repeat: bool) -> dict:
    words = _norm(transcript).split()
    strengths = ["你已经保存了可回放的录音，并愿意把听到的内容写下来——这两步让练习可检查、可重来。"]
    issues = []
    if repeat and expected:
        ratio = SequenceMatcher(None, _norm(expected).split(), words).ratio()
        if ratio >= 0.94:
            strengths.append("转写与示范句基本一致，关键词和顺序都抓到了。")
        else:
            exp = _norm(expected).split()
            missing = [w for w in exp if w not in words]
            issues.append({"point": "转写与示范句不完全一致。", "suggestion": "先只重听一遍，再逐词核对你听成了什么；这里的本地检查只看文字，不能判断你的真实发音。"})
            if missing:
                strengths.append("至少写出了部分内容，先从漏掉的词里挑一个短词多听几遍。")
                issues.append({"point": "可能漏掉或写错了这些词：" + "、".join(dict.fromkeys(missing))[:120], "suggestion": "只跟读包含这些词的半句两遍，再完整说一遍并重新录音。"})
    else:
        n = len(re.findall(r"[.!?]", transcript))
        if len(words) >= 15:
            strengths.append(f"转写里有约 {len(words)} 个英文词，已经超过只答一两个词。")
        if n == 0:
            issues.append({"point": "还没有句末标点，难以看出停顿。", "suggestion": "把转写按你说的话补上句号和问号，再检查是否每句都有主语和动作。"})
        if not issues:
            strengths.append("你写出了若干完整意思的短句；下一步重点是把它们连起来说顺。")
    return {"source": "local", "strengths": strengths[:4], "issues": issues[:4], "next_step": "再听一次自己的录音，只改一个最想改的地方，然后重录同一个任务；不用一次追求完美。", "transcript": transcript, "disclaimer": "本地检查基于你输入的转写，不评价真实发音、流利度或口音；这不是口语考试评分。"}


@growth_bp.get("/api/growth/roleplay")
def roleplay_list():
    conn = db.get_db()
    rows = conn.execute("SELECT * FROM roleplay_sessions ORDER BY id DESC LIMIT 12").fetchall()
    sessions = []
    for r in rows:
        turns = json.loads(r["turns_json"] or "[]")
        item = dict(r, turns=turns)
        item["ai_review"] = ai_reviews.get(conn, "roleplay", r["id"], ai_reviews.content_hash(turns)) if r["status"] == "completed" else None
        sessions.append(item)
    return jsonify({"scenarios": SCENARIOS, "sessions": sessions, "ai_configured": ai_reviews.configured()})


@growth_bp.post("/api/growth/roleplay/start")
def roleplay_start():
    key = str(_json().get("scenario", ""))
    sc = next((s for s in SCENARIOS if s["key"] == key), None)
    if not sc:
        return jsonify({"error": "没有找到这个对话场景。"}), 404
    turns = [{"role": "assistant", "text": sc["opening"]}]
    now = db.now()
    conn = db.get_db()
    cur = conn.execute("INSERT INTO roleplay_sessions(scenario_key,status,turns_json,created_at,updated_at) VALUES (?,?,?,?,?)", (key, "active", json.dumps(turns, ensure_ascii=False), now, now))
    conn.commit()
    return jsonify({"session": dict(conn.execute("SELECT * FROM roleplay_sessions WHERE id=?", (cur.lastrowid,)).fetchone(), turns=turns), "scenario": sc})


@growth_bp.post("/api/growth/roleplay/<int:session_id>/turn")
def roleplay_turn(session_id):
    conn = db.get_db()
    row = conn.execute("SELECT * FROM roleplay_sessions WHERE id=?", (session_id,)).fetchone()
    if not row:
        return jsonify({"error": "没有找到这个对话。"}), 404
    if row["status"] != "active":
        return jsonify({"error": "这轮对话已结束，可以另开一个新场景。"}), 400
    text = str(_json().get("text", "")).strip()[:1000]
    if len(text) < 1:
        return jsonify({"error": "先写或说出至少一句回应。"}), 400
    sc = next((s for s in SCENARIOS if s["key"] == row["scenario_key"]), SCENARIOS[0])
    turns = json.loads(row["turns_json"] or "[]")
    user_turn_index = sum(1 for t in turns if t.get("role") == "user")
    turns.append({"role": "user", "text": text})
    tip = sc["turns"][min(user_turn_index, len(sc["turns"]) - 1)]
    # Local rehearsal is deterministic: every reply keeps the conversation moving.
    local_replies = {
        "greet": ["Nice to meet you too! I'm from Canada. What do you do?", "That sounds interesting! I work at a hospital. Do you like your job?", "I'm a nurse. It's busy, but I like helping people. How about you?", "See you later! Have a good day."],
        "cafe": ["Sure. What size would you like: small, medium or large?", "Anything to eat with that? A sandwich or a cake?", "For here or to go?", "That's twenty yuan. Cash or card?", "Thank you. Your coffee will be ready in a minute."],
        "directions": ["Sure. Go straight for two blocks, then turn left at the bank.", "No problem. Go straight for two blocks, then turn left at the bank. The station is next to the post office.", "Yes, exactly. It's about a five-minute walk.", "You're welcome. Have a nice day!"],
        "hotel": ["Welcome, Li Ming. We have your reservation for two nights. Could I see your ID, please?", "Would you like a room with one big bed or two small beds?", "Breakfast is from seven to ten in the dining room on the first floor.", "Of course. It's on your key card. Your room is 302 on the third floor."],
    }[sc["key"]]
    reply = local_replies[min(user_turn_index + 1, len(local_replies) - 1)]
    coach = {"tip": tip["tip"], "example": tip["example"], "source": "local"}
    done = user_turn_index + 1 >= len(sc["turns"])
    source = "local"
    # Optional real dialogue: only runs when the learner has configured AI.
    # Offline rehearsal stays deterministic and never waits on a network.
    cfg = ai.config()
    if cfg.get("configured"):
        try:
            profile = db.get_db().execute("SELECT * FROM profile WHERE id=1").fetchone()
            level = dict(profile).get("level", "起步") if profile else "起步"
            transcript = "\n".join(f"{'Learner' if t.get('role') == 'user' else 'Partner'}: {t.get('text', '')}" for t in turns)
            guide = "\n".join(f"第{i+1}轮目标：{x['tip']}；可供借用但不要照抄的参考：{x['example']}" for i, x in enumerate(sc["turns"]))
            messages = [
                {"role": "system", "content": "你是英语口语角色扮演伙伴，不是评分器。只返回JSON对象：{reply:'下一句自然、简短、符合场景的英文回应',tip:'一句中文提示，告诉学生下一轮要完成什么',example:'一句可借用的英文参考，保留学生自己的信息',completed:true或false}。reply 用1到2个短句，必须回应学生最后说的话并继续场景；遇到听不懂或跑题不要责骂，用简单英语追问或给选项。tip 和 example 是给学生的教练提示，不要放进 reply。学生水平可能很低，优先用常见词和短句。不要把 tip 写成答案评分。"},
                {"role": "user", "content": f"场景：{sc['title']}——{sc['scene']}\n你的角色：{sc['role']}\n学生水平：{level}\n完整对话：\n{transcript}\n\n本轮可参考的目标（已经完成轮数 {user_turn_index + 1}/{len(sc['turns'])}）：\n{guide}\n请根据学生最后一句生成下一句回复和下一步提示；学生已完成足够轮次且对话自然收尾时 completed 设为 true。"},
            ]
            parsed = ai.parse_json(ai.chat(messages, temperature=0.55, max_tokens=450, timeout=22, purpose="口语角色扮演"))
            ai_reply = str(parsed.get("reply", "")).strip()
            if ai_reply:
                reply = ai_reply[:600]
                ai_tip = str(parsed.get("tip", "")).strip()[:240]
                ai_example = str(parsed.get("example", "")).strip()[:280]
                coach = {"tip": ai_tip or tip["tip"], "example": ai_example or tip["example"], "source": "ai"}
                source = "ai"
                if isinstance(parsed.get("completed"), bool):
                    # The model may finish once the scenario's minimum turns are
                    # met, or extend for a little free conversation, with a hard cap.
                    done = (parsed["completed"] and user_turn_index + 1 >= len(sc["turns"])) or user_turn_index + 1 >= len(sc["turns"]) * 2
        except Exception as exc:
            # A slow or malformed model must not break local rehearsal.
            coach["fallback_note"] = f"AI 暂时没有接上，已改用本地对话：{str(exc)[:90]}"
    turns.append({"role": "assistant", "text": reply, "source": source})
    status = "completed" if done else "active"
    conn.execute("UPDATE roleplay_sessions SET turns_json=?, status=?, updated_at=? WHERE id=?", (json.dumps(turns, ensure_ascii=False), status, db.now(), session_id))
    conn.commit()
    return jsonify({"session": dict(conn.execute("SELECT * FROM roleplay_sessions WHERE id=?", (session_id,)).fetchone(), turns=turns), "coach": coach, "completed": done})


@growth_bp.post("/api/growth/roleplay/<int:session_id>/end")
def roleplay_end(session_id):
    conn = db.get_db()
    row = conn.execute("SELECT * FROM roleplay_sessions WHERE id=?", (session_id,)).fetchone()
    if not row:
        return jsonify({"error": "没有找到这个对话。"}), 404
    turns = json.loads(row["turns_json"] or "[]")
    user_turns = [t for t in turns if t.get("role") == "user"]
    words = sum(len(_norm(t.get("text", "")).split()) for t in user_turns)
    feedback = {"source": "local", "turns": len(user_turns), "words": words, "strengths": ["你完成了对话尝试。" if user_turns else "你打开了场景，准备好就能开口。", f"共回应 {len(user_turns)} 轮。"], "issues": [] if len(user_turns) >= 3 else [{"point": "还可以多说几轮，让对话更完整。", "suggestion": "从参考句里选一句最顺口的，换成自己的信息再说一遍。"}], "next_step": "挑一轮自己最不满意的回应，用更短的句子重说，并录下来对照。", "disclaimer": "本地只统计对话轮数和词数，不假装评价发音或实际口语水平。"}
    conn.execute("UPDATE roleplay_sessions SET status='completed', updated_at=? WHERE id=?", (db.now(), session_id))
    conn.commit()
    saved = ai_reviews.get(conn, "roleplay", session_id, ai_reviews.content_hash(turns))
    return jsonify({"feedback": feedback, "ai_review": saved})


@growth_bp.post("/api/growth/roleplay/<int:session_id>/ai-review")
def roleplay_ai_review(session_id):
    """Review a finished dialogue's learner turns; never triggered automatically."""
    if _json().get("confirm") is not True:
        return jsonify({"error": "需要你明确确认，才会把这段对话里的文字发送给 AI 复盘。"}), 400
    conn = db.get_db()
    row = conn.execute("SELECT * FROM roleplay_sessions WHERE id=?", (session_id,)).fetchone()
    if not row:
        return jsonify({"error": "没有找到这段对话。"}), 404
    if row["status"] != "completed":
        return jsonify({"error": "先结束这轮对话并查看本地复盘，再手动选择是否请 AI 复盘。"}), 400
    turns = json.loads(row["turns_json"] or "[]")
    user_turns = [t for t in turns if t.get("role") == "user" and str(t.get("text", "")).strip()]
    if not user_turns:
        return jsonify({"error": "这段对话里还没有你的英文回应，无法做 AI 复盘。"}), 400
    digest = ai_reviews.content_hash(turns)
    existing = ai_reviews.get(conn, "roleplay", session_id, digest)
    if existing:
        return jsonify({"ai_review": existing, "cached": True})
    sc = next((s for s in SCENARIOS if s["key"] == row["scenario_key"]), SCENARIOS[0])
    transcript = "\n".join(f"{'Learner' if t.get('role') == 'user' else 'Partner'}: {t.get('text', '')}" for t in turns)
    messages = [
        {"role": "system", "content": "你是温和、具体的中文英语口语表达教练。你只评价学生在角色扮演里写下的英文回应，不知道真实发音，也绝不评价口音或发音标准。不要评价对话伙伴的话。只指出最影响表达的1到3处问题。仅返回JSON：{overall:'一句中文总评',strengths:[1到3条具体肯定，引用学生原句],issues:[{point:'具体问题',original:'学生原句',suggestion:'一个更自然的说法并说明原因'}],next_step:'一个可在3分钟内完成的复述或重写练习'}。不替学生重写整段。"},
        {"role": "user", "content": f"场景：{sc['title']}——{sc['scene']}\n学生扮演：来办理事情的人；伙伴是：{sc['role']}\n完整对话：\n{transcript}\n请只根据学生实际说出的英文回应给出复盘。"},
    ]
    try:
        review = ai_reviews.ask(messages, issue_keys=("point", "original", "suggestion"), purpose="口语角色扮演 AI 复盘", max_tokens=1200, timeout=45)
    except ai.AIError as exc:
        return jsonify({"error": str(exc), "local_saved": True}), 503
    except Exception:
        return jsonify({"error": "AI 复盘暂时不可用；对话记录和本地复盘都已保留，可以稍后再手动提交。", "local_saved": True}), 503
    review.update({"disclaimer": "AI 只根据对话文字复盘，没有听到你的声音；不评价发音或流利度，不是口语考试分数。"})
    saved = ai_reviews.save(conn, "roleplay", session_id, digest, review)
    return jsonify({"ai_review": saved})


def register(app):
    app.register_blueprint(bp)
