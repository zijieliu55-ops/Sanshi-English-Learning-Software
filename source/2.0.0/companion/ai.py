"""Optional OpenAI-compatible helper. It only runs when the learner explicitly uses an AI action."""

from __future__ import annotations

import json
import os
import re
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import date

from . import db

ENV_BASE = "ENGLISH_COMPANION_AI_BASE"
ENV_MODEL = "ENGLISH_COMPANION_AI_MODEL"
ENV_KEY = "ENGLISH_COMPANION_AI_KEY"


class AIError(Exception):
    """A learner-readable error. It never includes an API key."""


def config(include_key: bool = False) -> dict:
    stored_base = db.setting("ai_base_url", "") or ""
    stored_model = db.setting("ai_model", "") or ""
    stored_key = db.setting("ai_api_key", "") or ""
    env_base = os.environ.get(ENV_BASE, "").strip()
    env_model = os.environ.get(ENV_MODEL, "").strip()
    env_key = os.environ.get(ENV_KEY, "").strip()
    base_url = env_base or stored_base
    model = env_model or stored_model
    key = env_key or stored_key
    last_ok = db.setting("ai_last_test_ok", "") or ""
    connection = {
        "status": "connected" if last_ok == "1" else ("failed" if last_ok == "0" else "untested"),
        "tested_at": db.setting("ai_last_test_at", "") or "",
        "tested_model": db.setting("ai_last_test_model", "") or "",
        "message": db.setting("ai_last_test_message", "") or "",
    }
    if connection["status"] == "connected" and (connection["tested_model"] != model or not base_url):
        connection["status"] = "untested"
        connection["tested_at"] = ""
        connection["message"] = ""
    data = {
        "base_url": base_url,
        "model": model,
        "configured": bool(base_url.strip() and model.strip()),
        "has_key": bool(key.strip()),
        "env_override": bool(env_base or env_model or env_key),
        "key_source": "environment" if env_key else ("local" if stored_key else "none"),
        "connection": connection,
    }
    if include_key:
        data["api_key"] = key
    return data


def save_config(base_url: str, model: str, api_key: str | None = None, clear_key: bool = False) -> dict:
    before = config()
    base_url = (base_url or "").strip()
    model = (model or "").strip()
    if len(base_url) > 500 or len(model) > 160:
        raise AIError("服务地址或模型名称太长，请检查后再保存。")
    if base_url and not re.match(r"^https?://", base_url, re.I):
        raise AIError("服务地址需要以 http:// 或 https:// 开头。")
    db.set_setting("ai_base_url", base_url.rstrip("/"))
    db.set_setting("ai_model", model)
    if clear_key:
        db.set_setting("ai_api_key", "")
    elif api_key is not None and api_key.strip():
        db.set_setting("ai_api_key", api_key.strip())
    changed = before["base_url"] != base_url.rstrip("/") or before["model"] != model
    if changed or clear_key or (api_key is not None and api_key.strip()):
        db.set_setting("ai_last_test_ok", "")
        db.set_setting("ai_last_test_at", "")
        db.set_setting("ai_last_test_model", "")
        db.set_setting("ai_last_test_message", "")
    return config()


def _endpoint(base_url: str) -> str:
    base = base_url.strip().rstrip("/")
    if base.endswith("/chat/completions"):
        return base
    return base + "/chat/completions"


def _uses_optional_thinking(base_url: str, model: str) -> bool:
    """DeepSeek's official API enables thinking unless the request opts out.

    Grading and proofreading need a short visible answer, not a long internal
    reasoning trace charged against the same output budget.  Other
    OpenAI-compatible services may reject an unknown ``thinking`` field, so
    only opt out on DeepSeek's official host and only for general-purpose
    models (an explicitly named reasoner keeps its intended behaviour).
    """
    host = (urllib.parse.urlsplit(base_url).hostname or "").lower()
    official = host == "api.deepseek.com" or host.endswith(".api.deepseek.com")
    explicit_reasoner = bool(re.search(r"(?:^|[-_/])(?:reasoner|r1)(?:$|[-_/])", model.lower()))
    return official and not explicit_reasoner


def _record_usage(usage, purpose: str, cfg: dict) -> None:
    if not isinstance(usage, dict):
        usage = {}
    try:
        prompt = max(0, int(usage.get("prompt_tokens") or 0))
        completion = max(0, int(usage.get("completion_tokens") or 0))
        total = max(0, int(usage.get("total_tokens") or prompt + completion))
    except (TypeError, ValueError):
        prompt = completion = total = 0
    try:
        conn = db.get_db()
        conn.execute(
            "INSERT INTO ai_usage(created_at, purpose, model, base_url, prompt_tokens, completion_tokens, total_tokens) VALUES (?, ?, ?, ?, ?, ?, ?)",
            (db.now(), str(purpose or "AI 辅助")[:60], str(cfg.get("model") or "")[:120], str(cfg.get("base_url") or "")[:300], prompt, completion, total),
        )
        conn.commit()
    except Exception:
        # Usage accounting must never erase a reply the learner already paid for.
        pass


def chat(messages: list[dict], *, temperature: float = 0.2, max_tokens: int = 1500, timeout: int = 40, purpose: str = "") -> str:
    cfg = config(include_key=True)
    if not cfg["configured"]:
        raise AIError("AI 尚未配置。请到“设置”填写服务地址和模型；不配置也可以使用全部本地练习与记录。")
    payload = {
        "model": cfg["model"],
        "messages": messages,
        "temperature": temperature,
        "max_tokens": max_tokens,
        "stream": False,
    }
    if _uses_optional_thinking(cfg["base_url"], cfg["model"]):
        # DeepSeek's OpenAI-format endpoints default to thinking enabled.
        # Without this opt-out, feedback requests can spend the whole output
        # allowance on hidden reasoning and return an empty ``content``.
        payload["thinking"] = {"type": "disabled"}
    request = urllib.request.Request(
        _endpoint(cfg["base_url"]),
        data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
        headers={"Content-Type": "application/json", "Accept": "application/json"},
        method="POST",
    )
    if cfg.get("api_key"):
        request.add_header("Authorization", "Bearer " + cfg["api_key"])
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            raw = response.read(2_000_000).decode("utf-8", errors="replace")
    except urllib.error.HTTPError as error:
        detail = ""
        try:
            detail = error.read(500).decode("utf-8", errors="replace")
        except Exception:
            pass
        if error.code in (401, 403):
            message = "AI 服务拒绝了密钥或没有访问权限（HTTP {}）。请到设置检查密钥，或暂时继续用本地练习。".format(error.code)
        elif error.code == 404:
            message = "AI 接口地址不对（HTTP 404）。请检查服务地址是否包含正确的 /v1 或 /chat/completions。"
        elif error.code == 429:
            message = "AI 服务提示请求太频繁或额度不足（HTTP 429）。可以稍后再试，本地功能不受影响。"
        else:
            message = "AI 服务返回错误（HTTP {}）。{}".format(error.code, detail[:160])
        raise AIError(message) from error
    except (urllib.error.URLError, TimeoutError, OSError) as error:
        raise AIError("连不上 AI 服务或请求超时。请检查网络、服务地址和代理；本次本地练习与记录已经保留。") from error
    try:
        body = json.loads(raw)
        choice = body["choices"][0]
        message = choice["message"]
        content = message["content"]
        if isinstance(content, list):
            content = "".join(part.get("text", "") for part in content if isinstance(part, dict))
        if not isinstance(content, str) or not content.strip():
            # Reasoning models may put only a thought summary in reasoning_content
            # and leave the actual answer empty when the output budget is spent.
            # Never show hidden reasoning as if it were a checked final answer.
            if message.get("reasoning_content") and choice.get("finish_reason") == "length":
                raise AIError(
                    "模型把本次输出额度用在了思考上，还没有给出最终答案。请重试；"
                    "若你使用的是支持关闭思考的模型，可关闭思考后再试。"
                    "本次本地反馈与记录不受影响。"
                )
            if message.get("reasoning_content"):
                raise AIError(
                    "AI 只返回了思考过程，没有给出可用的最终答复。请重试，"
                    "或检查所用模型是否默认开启思考；"
                    "本次本地反馈与记录不受影响。"
                )
            raise ValueError("empty content")
        if choice.get("finish_reason") == "length":
            raise AIError(
                "AI 回复达到本次长度上限，内容可能不完整。请重试；"
                "若反复出现，请改用不开启思考的模型。"
                "你的本地反馈与记录已保留。"
            )
        _record_usage(body.get("usage"), purpose, cfg)
        return content.strip()
    except AIError:
        raise
    except (ValueError, KeyError, IndexError, TypeError) as error:
        raise AIError("AI 返回的内容格式不符合预期，无法读取。可以重试或先用本地反馈。") from error


def parse_json(text: str) -> dict:
    candidate = re.sub(r"^```(?:json)?\s*|\s*```$", "", text.strip(), flags=re.I)
    try:
        value = json.loads(candidate)
    except json.JSONDecodeError:
        start, end = candidate.find("{"), candidate.rfind("}")
        if start < 0 or end <= start:
            raise AIError("AI 的回复不是可读取的 JSON，请重试。")
        try:
            value = json.loads(candidate[start:end + 1])
        except json.JSONDecodeError as error:
            raise AIError("AI 的回复不是可读取的 JSON，请重试。") from error
    if not isinstance(value, dict):
        raise AIError("AI 回复的结构不符合预期，请重试。")
    return value


def test_connection() -> dict:
    reply = chat(
        [{"role": "user", "content": "你是连接测试助手。只回复四个字：连接正常。"}],
        temperature=0,
        # Reasoning models spend tokens thinking before the short visible reply.
        max_tokens=512,
        timeout=45,
        purpose="连接测试",
    )
    cfg = config()
    db.set_setting("ai_last_test_ok", "1")
    db.set_setting("ai_last_test_at", db.now())
    db.set_setting("ai_last_test_model", cfg["model"])
    db.set_setting("ai_last_test_message", "模型已回复，连接可用。")
    cfg = config()
    return {"ok": True, "reply": reply[:120], "message": f"已连接至 {cfg['model']}（{cfg['base_url']}）。模型回复：{reply[:80]}", "config": cfg}


def record_test_failure(message: str) -> None:
    """Remember a failed connection attempt without ever storing a key."""
    cfg = config()
    db.set_setting("ai_last_test_ok", "0")
    db.set_setting("ai_last_test_at", db.now())
    db.set_setting("ai_last_test_model", cfg["model"])
    db.set_setting("ai_last_test_message", str(message)[:300])


def balance_info(force: bool = False) -> dict:
    """Return provider balance only where an official balance endpoint exists.

    Token counts are recorded locally for every OpenAI-compatible reply.  A
    balance is different: there is no portable API for it, so we never guess
    or show a fabricated amount for third-party services.
    """
    cfg = config(include_key=True)
    if not cfg["configured"] or not cfg["has_key"]:
        return {"available": False, "reason": "还没有连接模型服务，暂时查不到余额。"}
    host = (urllib.parse.urlsplit(cfg["base_url"]).hostname or "").lower()
    if host != "api.deepseek.com" and not host.endswith(".api.deepseek.com"):
        return {"available": False, "reason": "当前是通用 OpenAI 兼容接口，没有统一的余额查询方式。本机仍会记录每次 AI 调用的 token 用量；余额请到你使用的服务商控制台查看。"}
    if not force:
        try:
            cached = json.loads(db.setting("ai_balance_cache", "{}") or "{}")
            if cached.get("available") is not None and time.time() - float(cached.get("ts", 0)) < 60:
                return {k: v for k, v in cached.items() if k != "ts"}
        except (TypeError, ValueError, json.JSONDecodeError):
            pass
    request = urllib.request.Request(
        "https://api.deepseek.com/user/balance",
        headers={"Authorization": "Bearer " + cfg["api_key"], "Accept": "application/json"},
        method="GET",
    )
    result = {"available": False, "checked_at": db.now()}
    try:
        with urllib.request.urlopen(request, timeout=8) as response:
            body = json.loads(response.read(200_000).decode("utf-8"))
        infos = []
        for item in body.get("balance_infos", []) if isinstance(body.get("balance_infos"), list) else []:
            if isinstance(item, dict):
                infos.append({"currency": str(item.get("currency", "")), "total": str(item.get("total_balance", "")), "granted": str(item.get("granted_balance", "")), "topped_up": str(item.get("topped_up_balance", ""))})
        result = {"available": True, "is_available": bool(body.get("is_available")), "balances": infos, "checked_at": db.now()}
        if not infos:
            result["reason"] = "服务已返回，但没有可读取的余额明细。"
    except urllib.error.HTTPError as error:
        result["reason"] = "余额查询失败（HTTP {}）。本地 token 统计不受影响，仍可在服务商控制台核对。".format(error.code)
    except Exception:
        result["reason"] = "暂时连不上余额查询接口。本地 token 统计不受影响，稍后可刷新重试。"
    db.set_setting("ai_balance_cache", json.dumps({**result, "ts": time.time()}, ensure_ascii=False))
    return result


def usage_summary() -> dict:
    conn = db.get_db()
    today = date.today().isoformat()

    def totals(where: str = "", params=()):
        row = conn.execute("SELECT COUNT(*) calls, COALESCE(SUM(prompt_tokens),0) prompt, COALESCE(SUM(completion_tokens),0) completion, COALESCE(SUM(total_tokens),0) total FROM ai_usage " + where, params).fetchone()
        return {"calls": int(row["calls"] or 0), "prompt_tokens": int(row["prompt"] or 0), "completion_tokens": int(row["completion"] or 0), "total_tokens": int(row["total"] or 0)}

    purpose_labels = {"连接测试": "连接测试", "阅读逐句解析": "阅读逐句解析", "写作逐句精评": "写作精评", "翻译精评": "翻译精评", "每日变式备课": "每日备课", "AI 对话": "其他 AI 协助"}
    by_purpose = []
    for row in conn.execute("SELECT purpose, COUNT(*) calls, COALESCE(SUM(total_tokens),0) tokens FROM ai_usage GROUP BY purpose ORDER BY tokens DESC, calls DESC").fetchall():
        by_purpose.append({"purpose": row["purpose"], "label": purpose_labels.get(row["purpose"], row["purpose"]), "calls": int(row["calls"] or 0), "tokens": int(row["tokens"] or 0)})
    daily = []
    for offset in range(6, -1, -1):
        from datetime import timedelta
        day = (date.today() - timedelta(days=offset)).isoformat()
        values = totals("WHERE date(created_at) = ?", (day,))
        daily.append({"date": day, **values})
    return {**totals(), "today": totals("WHERE date(created_at) = ?", (today,)), "by_purpose": by_purpose, "daily": daily, "note": "token 是模型服务返回的计费用量，不等同于金额；不同模型单价不同，请以服务商账单为准。"}


def dashboard() -> dict:
    return {"config": config(), "usage": usage_summary(), "balance": balance_info()}


_LIVE_PROBE_CACHE = {"fingerprint": None, "at": 0.0, "connection": None}


def live_connection(force: bool = False) -> dict:
    """Probe the configured endpoint automatically without spending chat tokens.

    A successful model-list request is enough to show that the service is
    reachable and the saved key was accepted.  The cache is in memory only:
    the API key is never copied into it or returned to the browser.
    """
    cfg = config(include_key=True)
    base, model, key = cfg["base_url"].strip(), cfg["model"].strip(), cfg["api_key"].strip()
    if not cfg["configured"]:
        return {"status": "untested", "tested_at": "", "tested_model": "", "message": "还没有填写服务地址和模型。"}
    from urllib.parse import urlsplit
    parsed = urlsplit(base)
    if parsed.scheme not in {"http", "https"} or not parsed.netloc:
        return {"status": "failed", "tested_at": db.now(), "tested_model": model, "message": "服务地址格式不正确，需要以 http:// 或 https:// 开头。"}
    fingerprint = (base.rstrip("/"), model, key)
    now = time.time()
    cached = _LIVE_PROBE_CACHE
    if not force and cached.get("fingerprint") == fingerprint and cached.get("connection") is not None and now - float(cached.get("at", 0)) < 45:
        return dict(cached["connection"])
    url = base.rstrip("/") + "/models"
    headers = {"Accept": "application/json", "User-Agent": "EnglishCompanion-LiveStatus/1.0"}
    if key:
        headers["Authorization"] = "Bearer " + key
    connection = {"status": "failed", "tested_at": db.now(), "tested_model": model, "message": ""}
    try:
        req = urllib.request.Request(url, headers=headers, method="GET")
        with urllib.request.urlopen(req, timeout=4) as response:
            status = getattr(response, "status", 200)
        if 200 <= int(status) < 300:
            connection.update(status="connected", message="自动检查：服务响应正常，密钥已通过校验。" if key else "自动检查：服务响应正常（本地服务无需密钥）。")
    except urllib.error.HTTPError as error:
        if error.code in {404, 405}:
            # Some compatible services do not implement GET /models.  Their
            # response still proves the network endpoint exists; do not claim
            # that a key or a real answer was verified.
            connection.update(status="connected", message="自动检查：服务可达（该服务不支持模型列表；实际密钥与额度以使用时为准）。")
        elif error.code in {401, 403}:
            connection["message"] = f"自动检查失败：密钥被服务拒绝（HTTP {error.code}）。请检查或更换密钥。"
        elif error.code == 429:
            connection["message"] = "自动检查受限：服务提示请求过多或额度不足（HTTP 429）。本地练习仍可使用。"
        else:
            connection["message"] = f"自动检查失败：服务返回 HTTP {error.code}。可稍后重试，本地练习不受影响。"
    except (urllib.error.URLError, TimeoutError, OSError):
        connection["message"] = "自动检查暂时连不上：请检查网络或服务地址。离线内容仍可使用，稍后会自动重试。"
    except Exception:
        connection["message"] = "自动检查没有完成。本地练习不受影响，稍后会自动重试。"
    _LIVE_PROBE_CACHE.update(fingerprint=fingerprint, at=now, connection=dict(connection))
    return connection
