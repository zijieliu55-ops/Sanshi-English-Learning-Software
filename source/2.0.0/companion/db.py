"""SQLite storage. One small local file; no ORM and no schema migration framework."""

from __future__ import annotations

import json
import sqlite3
from datetime import datetime
from pathlib import Path

from flask import current_app, g


SCHEMA = """
CREATE TABLE IF NOT EXISTS settings (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS profile (
    id INTEGER PRIMARY KEY CHECK (id = 1),
    name TEXT NOT NULL DEFAULT '',
    goal TEXT NOT NULL DEFAULT '两个月建立英语基础',
    daily_minutes INTEGER NOT NULL DEFAULT 110,
    track_override TEXT NOT NULL DEFAULT 'auto',
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS diagnostics (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    created_at TEXT NOT NULL,
    answers_json TEXT NOT NULL,
    result_json TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS plan_days (
    day_no INTEGER PRIMARY KEY,
    title TEXT NOT NULL,
    focus TEXT NOT NULL,
    target_minutes INTEGER NOT NULL,
    blocks_json TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS vocab_progress (
    word_id TEXT PRIMARY KEY,
    correct_count INTEGER NOT NULL DEFAULT 0,
    wrong_count INTEGER NOT NULL DEFAULT 0,
    streak INTEGER NOT NULL DEFAULT 0,
    interval_days INTEGER NOT NULL DEFAULT 0,
    next_review TEXT,
    last_result TEXT,
    last_seen TEXT,
    learned_at TEXT
);
CREATE TABLE IF NOT EXISTS grammar_progress (
    lesson_id TEXT PRIMARY KEY,
    attempted_json TEXT NOT NULL DEFAULT '[]',
    correct_json TEXT NOT NULL DEFAULT '[]',
    completed_at TEXT,
    updated_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS attempts (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    kind TEXT NOT NULL,
    ref_id TEXT NOT NULL,
    correct INTEGER NOT NULL,
    total INTEGER NOT NULL,
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS ai_usage (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    created_at TEXT NOT NULL,
    purpose TEXT NOT NULL,
    model TEXT,
    base_url TEXT,
    prompt_tokens INTEGER NOT NULL DEFAULT 0,
    completion_tokens INTEGER NOT NULL DEFAULT 0,
    total_tokens INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS study_time (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    day_no INTEGER,
    block_id TEXT,
    kind TEXT,
    seconds INTEGER NOT NULL,
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS generated_items (
    id TEXT PRIMARY KEY,
    kind TEXT NOT NULL,
    day_no INTEGER NOT NULL,
    pace INTEGER NOT NULL,
    tags_json TEXT NOT NULL DEFAULT '[]',
    payload_json TEXT NOT NULL,
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS reading_positions (
    passage_id TEXT PRIMARY KEY,
    section_index INTEGER NOT NULL DEFAULT 0,
    updated_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS bonus_completions (
    day_no INTEGER NOT NULL,
    block_id TEXT NOT NULL,
    completed_at TEXT NOT NULL,
    PRIMARY KEY (day_no, block_id)
);
CREATE TABLE IF NOT EXISTS mistakes (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    kind TEXT NOT NULL,
    ref_id TEXT NOT NULL,
    prompt TEXT NOT NULL,
    user_answer TEXT NOT NULL,
    correct_answer TEXT NOT NULL,
    explanation TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL,
    review_count INTEGER NOT NULL DEFAULT 0,
    next_review TEXT NOT NULL,
    resolved_at TEXT
);
CREATE TABLE IF NOT EXISTS writing_submissions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    prompt_id TEXT NOT NULL,
    content TEXT NOT NULL,
    feedback_json TEXT NOT NULL,
    ai_json TEXT,
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS reading_progress (
    passage_id TEXT PRIMARY KEY,
    answered_json TEXT NOT NULL DEFAULT '{}',
    updated_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS translation_history (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    item_id TEXT NOT NULL,
    answer TEXT NOT NULL,
    score REAL NOT NULL,
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS material_files (
    file_name TEXT PRIMARY KEY,
    kind TEXT NOT NULL,
    size_bytes INTEGER NOT NULL,
    status TEXT NOT NULL,
    chunks INTEGER NOT NULL DEFAULT 0,
    note TEXT NOT NULL DEFAULT '',
    updated_at TEXT
);
CREATE TABLE IF NOT EXISTS material_chunks (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    file_name TEXT NOT NULL,
    locator TEXT NOT NULL,
    heading TEXT NOT NULL DEFAULT '',
    body TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_chunks_file ON material_chunks(file_name);
CREATE TABLE IF NOT EXISTS chat_messages (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    role TEXT NOT NULL CHECK(role IN ('user','assistant')),
    content TEXT NOT NULL,
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS day_evaluations (
    day_no INTEGER PRIMARY KEY,
    evaluated_at TEXT NOT NULL,
    metrics_json TEXT NOT NULL,
    decision_json TEXT NOT NULL
);
-- Growth layer: goals, speaking studio, writing projects, curriculum and band checks.
CREATE TABLE IF NOT EXISTS growth_goals (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    goal_type TEXT NOT NULL,
    title TEXT NOT NULL,
    description TEXT NOT NULL DEFAULT '',
    target_date TEXT,
    exam_date TEXT,
    target_score TEXT NOT NULL DEFAULT '',
    current_level TEXT NOT NULL DEFAULT '',
    daily_minutes INTEGER NOT NULL DEFAULT 60,
    status TEXT NOT NULL DEFAULT 'active',
    milestones_json TEXT NOT NULL DEFAULT '[]',
    plan_note TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS speaking_attempts (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    task_key TEXT NOT NULL DEFAULT '',
    stage TEXT NOT NULL DEFAULT 'repeat',
    prompt_text TEXT NOT NULL DEFAULT '',
    transcript TEXT NOT NULL DEFAULT '',
    duration_seconds REAL NOT NULL DEFAULT 0,
    audio_name TEXT,
    mime_type TEXT NOT NULL DEFAULT '',
    session_token TEXT,
    status TEXT NOT NULL DEFAULT 'draft',
    feedback_json TEXT NOT NULL DEFAULT '{}',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS roleplay_sessions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    scenario_key TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'active',
    turns_json TEXT NOT NULL DEFAULT '[]',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS writing_projects (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    task_key TEXT NOT NULL DEFAULT '',
    title TEXT NOT NULL,
    genre TEXT NOT NULL DEFAULT '实用短文',
    prompt TEXT NOT NULL DEFAULT '',
    audience TEXT NOT NULL DEFAULT '',
    purpose TEXT NOT NULL DEFAULT '',
    word_target INTEGER NOT NULL DEFAULT 60,
    status TEXT NOT NULL DEFAULT 'draft',
    current_version INTEGER NOT NULL DEFAULT 1,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS writing_versions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    project_id INTEGER NOT NULL,
    version_no INTEGER NOT NULL,
    content TEXT NOT NULL,
    feedback_json TEXT,
    source TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS curriculum_progress (
    item_key TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'not_started',
    evidence_json TEXT NOT NULL DEFAULT '{}',
    updated_at TEXT NOT NULL,
    PRIMARY KEY (item_key)
);
CREATE TABLE IF NOT EXISTS band_assessments (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    band TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'active',
    answers_json TEXT NOT NULL DEFAULT '{}',
    result_json TEXT,
    expression_json TEXT,
    started_at TEXT NOT NULL,
    completed_at TEXT
);
CREATE TABLE IF NOT EXISTS ai_reviews (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    target_type TEXT NOT NULL,
    target_id INTEGER NOT NULL,
    content_hash TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'completed',
    feedback_json TEXT NOT NULL DEFAULT '{}',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    UNIQUE(target_type, target_id, content_hash)
);
"""


def now() -> str:
    return datetime.now().isoformat(timespec="seconds")


def connect(path: str | Path) -> sqlite3.Connection:
    conn = sqlite3.connect(str(path), timeout=20)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    conn.execute("PRAGMA busy_timeout = 5000")
    return conn


def init_db(path: str | Path) -> None:
    conn = connect(path)
    try:
        conn.executescript(SCHEMA)
        columns = {row["name"] for row in conn.execute("PRAGMA table_info(study_time)")}
        if "block_id" not in columns:
            conn.execute("ALTER TABLE study_time ADD COLUMN block_id TEXT")
        if "kind" not in columns:
            conn.execute("ALTER TABLE study_time ADD COLUMN kind TEXT")
        attempt_columns = {row["name"] for row in conn.execute("PRAGMA table_info(attempts)")}
        if "day_no" not in attempt_columns:
            conn.execute("ALTER TABLE attempts ADD COLUMN day_no INTEGER")
        if "block_id" not in attempt_columns:
            conn.execute("ALTER TABLE attempts ADD COLUMN block_id TEXT")
        plan_columns = {row["name"] for row in conn.execute("PRAGMA table_info(plan_days)")}
        if "meta_json" not in plan_columns:
            conn.execute("ALTER TABLE plan_days ADD COLUMN meta_json TEXT NOT NULL DEFAULT '{}'")
        band_columns = {row["name"] for row in conn.execute("PRAGMA table_info(band_assessments)")}
        if "expression_json" not in band_columns:
            conn.execute("ALTER TABLE band_assessments ADD COLUMN expression_json TEXT")
        conn.execute(
            "INSERT OR IGNORE INTO profile(id, created_at) VALUES (1, ?)", (now(),)
        )
        conn.commit()
    finally:
        conn.close()


def get_db() -> sqlite3.Connection:
    if "db" not in g:
        g.db = connect(current_app.config["DATABASE"])
    return g.db


def close_db(_error=None) -> None:
    conn = g.pop("db", None)
    if conn is not None:
        conn.close()


def setting(key: str, default=None):
    row = get_db().execute("SELECT value FROM settings WHERE key = ?", (key,)).fetchone()
    return row["value"] if row else default


def set_setting(key: str, value: str) -> None:
    conn = get_db()
    conn.execute(
        "INSERT INTO settings(key, value) VALUES (?, ?) "
        "ON CONFLICT(key) DO UPDATE SET value = excluded.value",
        (key, value),
    )
    conn.commit()


def log_attempt(kind: str, ref_id: str, correct: bool, total: int = 1,
                day_no: int | None = None, block_id: str | None = None) -> None:
    conn = get_db()
    # Attach each answer to the day/block the learner was actually working on.
    # This makes next-day planning use first attempts from that day, never an
    # estimate based on calendar dates or page-close time.
    if day_no is None:
        for row in conn.execute("SELECT day_no, blocks_json FROM plan_days ORDER BY day_no"):
            blocks = json.loads(row["blocks_json"])
            if any(not block.get("done") for block in blocks):
                day_no = int(row["day_no"])
                break
    kind_map = {"vocab": "vocab", "grammar": "grammar", "reading": "reading",
                "cloze": "cloze", "translation": "translation"}
    if block_id is None and day_no is not None:
        row = conn.execute("SELECT blocks_json FROM plan_days WHERE day_no = ?", (day_no,)).fetchone()
        if row:
            for block in json.loads(row["blocks_json"]):
                if block.get("type") == kind_map.get(kind) and not block.get("done"):
                    block_id = block.get("id")
                    break
    conn.execute(
        "INSERT INTO attempts(kind, ref_id, correct, total, created_at, day_no, block_id) VALUES (?, ?, ?, ?, ?, ?, ?)",
        (kind, str(ref_id), int(bool(correct)), max(1, int(total)), now(), day_no, block_id),
    )
    conn.commit()


def add_mistake(
    kind: str,
    ref_id: str,
    prompt: str,
    user_answer: str,
    correct_answer: str,
    explanation: str,
    next_review: str | None = None,
) -> None:
    from datetime import date, timedelta

    review_day = next_review or (date.today() + timedelta(days=1)).isoformat()
    conn = get_db()
    conn.execute(
        "INSERT INTO mistakes(kind, ref_id, prompt, user_answer, correct_answer, explanation, created_at, next_review) "
        "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
        (kind, str(ref_id), prompt, user_answer, correct_answer, explanation, now(), review_day),
    )
    conn.commit()
