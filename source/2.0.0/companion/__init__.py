"""叁拾英语：一个只在本机运行的英语起步练习工具。"""

from __future__ import annotations

import os
from pathlib import Path

from flask import Flask, jsonify


def default_data_dir() -> Path:
    override = os.environ.get("ENGLISH_COMPANION_DATA")
    if override:
        return Path(override).expanduser()
    base = os.environ.get("LOCALAPPDATA") or (Path.home() / "AppData" / "Local")
    return Path(base) / "EnglishCompanion"


def create_app(test_config: dict | None = None) -> Flask:
    """Application factory. Tests may inject a database and materials folder."""
    app = Flask(__name__, static_folder="../static", static_url_path="/static")
    app.config.from_mapping(
        DATABASE=str(default_data_dir() / "companion.db"),
        MATERIALS_DIR=str(Path(__file__).resolve().parent.parent.parent),
        JSON_AS_ASCII=False,
    )
    if test_config:
        app.config.update(test_config)

    db_path = Path(app.config["DATABASE"])
    db_path.parent.mkdir(parents=True, exist_ok=True)
    app.config["DATABASE"] = str(db_path)
    app.config["MATERIALS_DIR"] = str(Path(app.config["MATERIALS_DIR"]).resolve())
    app.json.ensure_ascii = False
    app.json.sort_keys = False

    from . import db, growth, learning, materials, planner, studio

    db.init_db(db_path)
    with app.app_context():
        studio.hydrate()
        studio.rollout_refresh()
    app.teardown_appcontext(db.close_db)
    app.register_blueprint(planner.bp)
    app.register_blueprint(learning.bp)
    app.register_blueprint(materials.bp)
    growth.register(app)

    @app.get("/")
    def index():
        return app.send_static_file("index.html")

    @app.errorhandler(404)
    def not_found(_error):
        return jsonify({"error": "没有找到这个内容，可能还未生成或地址有误。"}), 404

    @app.errorhandler(413)
    def too_large(_error):
        return jsonify({"error": "提交的文字太长了，请缩短后再试。"}), 413

    @app.errorhandler(500)
    def server_error(_error):
        return jsonify({"error": "应用遇到内部错误，请查看启动窗口的提示；你的学习记录仍保存在本机。"}), 500

    return app
