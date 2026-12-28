"""叁拾英语：只在本机运行的英语起步学习应用。

运行：python app.py
默认仅监听 127.0.0.1:8765；学习记录与资料索引保存在本应用目录的 data 文件夹。
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

from flask import Flask, jsonify, request, send_from_directory

from companion import db, growth, learning, materials, planner, studio

ROOT = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent))


def default_data_path() -> Path:
    """可写位置：源码运行放项目 data；exe 放当前用户的 LocalAppData。"""
    if not getattr(sys, "frozen", False):
        return ROOT / "data" / "learning.sqlite3"
    base = os.environ.get("LOCALAPPDATA") or (Path.home() / "AppData" / "Local")
    return Path(base) / "EnglishCompanion" / "data" / "learning.sqlite3"


def default_materials_dir() -> Path:
    """只读查资料：exe 同目录、或其上一级有学习资料时使用，不搬动原件。"""
    override = os.environ.get("ENGLISH_COMPANION_MATERIALS")
    if override:
        return Path(override).expanduser()
    if not getattr(sys, "frozen", False):
        return ROOT.parent
    exe_dir = Path(sys.executable).resolve().parent
    for candidate in (exe_dir, exe_dir.parent):
        if any(candidate.glob("*.epub")) or any(candidate.glob("*.pdf")):
            return candidate
    return exe_dir


def create_app(test_config: dict | None = None) -> Flask:
    app = Flask(__name__, static_folder=str(ROOT / "static"), static_url_path="/static")
    app.config.update(
        DATABASE=os.environ.get("ENGLISH_COMPANION_DB", str(default_data_path())),
        MATERIALS_DIR=str(default_materials_dir()),
        JSON_AS_ASCII=False,
        MAX_CONTENT_LENGTH=25 * 1024 * 1024,
    )
    if test_config:
        app.config.update(test_config)
    app.json.ensure_ascii = False
    Path(app.config["DATABASE"]).parent.mkdir(parents=True, exist_ok=True)
    db.init_db(app.config["DATABASE"])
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
        response = send_from_directory(app.static_folder, "index.html")
        response.headers["Cache-Control"] = "no-store"
        return response

    @app.after_request
    def headers(response):
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("X-Frame-Options", "DENY")
        response.headers.setdefault("Referrer-Policy", "no-referrer")
        if request.path.startswith("/api/"):
            response.headers["Cache-Control"] = "no-store"
        return response

    @app.errorhandler(404)
    def not_found(_error):
        if request.path.startswith("/api/"):
            return jsonify({"error": "接口不存在，请刷新页面后再试。"}), 404
        return send_from_directory(app.static_folder, "index.html")

    @app.errorhandler(413)
    def too_large(_error):
        return jsonify({"error": "提交的内容过长，请缩短后再试。"}), 413

    @app.errorhandler(500)
    def server_error(_error):
        if request.path.startswith("/api/"):
            return jsonify({"error": "应用遇到了一点问题。你的学习记录没有被清空，请刷新后重试。"}), 500
        return "应用暂时无法打开，请查看终端。", 500

    return app


app = create_app()

if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description="叁拾英语本地学习应用")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--debug", action="store_true")
    args = parser.parse_args()
    print(f"\n叁拾英语已启动：http://{args.host}:{args.port}\n按 Ctrl+C 停止。\n")
    app.run(host=args.host, port=args.port, debug=args.debug, use_reloader=args.debug, threaded=True)
