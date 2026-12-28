"""Read the small, original teaching library shipped with the application."""

from __future__ import annotations

import json
import sys
from functools import lru_cache
from pathlib import Path

CONTENT_DIR = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent.parent)) / "content"


@lru_cache(maxsize=None)
def load(name: str):
    with (CONTENT_DIR / f"{name}.json").open("r", encoding="utf-8") as handle:
        return json.load(handle)


def words_data():
    """Curated 55-word starter bank plus the expanded everyday bank."""
    data = load("words")
    try:
        extra = load("words_extra")
    except (FileNotFoundError, ValueError):
        extra = []
    if isinstance(extra, dict):
        extra = extra.get("words", [])
    existing = {w["id"] for w in data["words"]}
    data["words"] = list(data["words"]) + [w for w in extra if w.get("id") not in existing]
    return data


def words_by_id():
    return {word["id"]: word for word in words_data()["words"]}


def grammar_lessons():
    return load("grammar")


def grammar_by_id():
    return {item["id"]: item for item in grammar_lessons()}


def readings():
    return load("readings")


def reading_by_id():
    return {item["id"]: item for item in readings()}


def clozes():
    return load("cloze")


def cloze_by_id():
    return {item["id"]: item for item in clozes()}


def translations():
    return load("translations")


def translation_by_id():
    return {item["id"]: item for item in translations()}


def writing_prompts():
    return load("writing")


def writing_by_id():
    return {item["id"]: item for item in writing_prompts()}


def register_generated(kind: str, item: dict) -> None:
    """Make a persisted, generated lesson visible to every existing endpoint.

    The original static library stays first and untouched.  Generated items
    have their own ids, so progress and mistakes can reference them exactly
    like a built-in lesson.
    """
    if kind == "vocabulary":
        sets = words_data()["sets"]
        # The in-memory library is shared across app instances in tests, and a
        # stale persisted set may have been registered during an earlier
        # hydrate. Always refresh this generated id: once ensure_item decides
        # to rebuild stale vocabulary, the served endpoint must see the new
        # word ids rather than keep the first cached list forever.
        sets[item["id"]] = {"title": item["title"], "level": item.get("level", 1), "word_ids": item["word_ids"]}
        return
    loaders = {
        "grammar": grammar_lessons, "reading": readings, "cloze": clozes,
        "translation": translations, "writing": writing_prompts,
    }
    target = loaders.get(kind)
    if target is None:
        return
    items = target()
    if not any(x["id"] == item["id"] for x in items):
        items.append(item)
