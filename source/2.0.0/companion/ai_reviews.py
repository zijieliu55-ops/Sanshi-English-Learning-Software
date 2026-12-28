"""Explicit, opt-in AI reviews for local learning artefacts.

Local grading/feedback never imports this module.  A review is requested only
by a separate, confirmed action, is tied to the exact text that was submitted,
and is cached so an identical submission does not spend tokens twice.
"""
from __future__ import annotations

import hashlib
import json

from . import ai, db


def content_hash(value) -> str:
    if not isinstance(value, str):
        value = json.dumps(value, ensure_ascii=False, sort_keys=True)
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def configured() -> bool:
    try:
        return bool(ai.config().get("configured"))
    except Exception:
        return False


def get(conn, target_type: str, target_id: int, digest: str) -> dict | None:
    row = conn.execute(
        "SELECT feedback_json FROM ai_reviews WHERE target_type=? AND target_id=? AND content_hash=? AND status='completed'",
        (target_type, target_id, digest),
    ).fetchone()
    if not row:
        return None
    try:
        value = json.loads(row["feedback_json"] or "{}")
    except (TypeError, ValueError):
        return None
    return value or None


def save(conn, target_type: str, target_id: int, digest: str, feedback: dict) -> dict:
    now = db.now()
    payload = dict(feedback)
    payload["reviewed_at"] = now
    conn.execute(
        """INSERT INTO ai_reviews(target_type,target_id,content_hash,status,feedback_json,created_at,updated_at)
           VALUES (?,?,?,?,?,?,?)
           ON CONFLICT(target_type,target_id,content_hash) DO UPDATE SET
             status='completed', feedback_json=excluded.feedback_json, updated_at=excluded.updated_at""",
        (target_type, target_id, digest, "completed", json.dumps(payload, ensure_ascii=False), now, now),
    )
    conn.commit()
    return payload


def require_config() -> None:
    if not configured():
        raise ai.AIError("还没有配置 AI。请先到“设置”填写兼容 OpenAI 的服务地址和模型；本地记录已保存，配置后可再手动选择这项批改。")


def strings(value, limit: int = 4, max_chars: int = 360) -> list[str]:
    if not isinstance(value, list):
        return []
    out = []
    for item in value[:limit]:
        if isinstance(item, (str, int, float)):
            text = str(item).strip()
            if text:
                out.append(text[:max_chars])
    return out


def objects(value, keys: tuple[str, ...], limit: int = 6, max_chars: int = 360) -> list[dict]:
    if not isinstance(value, list):
        return []
    out = []
    for item in value[:limit]:
        if not isinstance(item, dict):
            continue
        row = {key: str(item.get(key, "")).strip()[:max_chars] for key in keys}
        if any(row.values()):
            out.append(row)
    return out


def normalize(parsed: dict, issue_keys: tuple[str, ...], *, allow_example: bool = False) -> dict:
    if not isinstance(parsed, dict):
        raise ai.AIError("AI 返回的结构不符合预期，请重试；已保存的本地记录不会改变。")
    feedback = {
        "source": "ai",
        "strengths": strings(parsed.get("strengths"), 5, 320),
        "issues": objects(parsed.get("issues"), issue_keys, 6, 360),
        "next_step": str(parsed.get("next_step", "")).strip()[:400],
        "overall": str(parsed.get("overall", "")).strip()[:500],
    }
    if allow_example:
        feedback["example"] = str(parsed.get("example", parsed.get("revised_text", ""))).strip()[:3000]
    if not feedback["strengths"] and not feedback["issues"] and not feedback["overall"]:
        raise ai.AIError("AI 没有返回可用的具体反馈，请重试；本地记录仍保留。")
    return {key: value for key, value in feedback.items() if value not in ("", [], None)}


def ask(messages: list[dict], *, issue_keys: tuple[str, ...], purpose: str, max_tokens: int, timeout: int, temperature: float = 0.2, allow_example: bool = False) -> dict:
    require_config()
    reply = ai.chat(
        messages,
        temperature=temperature,
        max_tokens=max_tokens,
        timeout=timeout,
        purpose=purpose,
    )
    return normalize(ai.parse_json(reply), issue_keys, allow_example=allow_example)
