"""叁拾英语的 Windows 桌面入口。

双击 exe 后只在本机启动学习服务，打开一个小控制窗；学习页面使用 Edge
的应用窗口（没有则退回默认浏览器）。学习记录写入当前用户的
LocalAppData，学习资料留在原处，只读使用。
"""
from __future__ import annotations

import argparse
import json
import os
import socket
import subprocess
import sys
import threading
import traceback
import urllib.request
from datetime import datetime
from pathlib import Path

APP_NAME = "叁拾英语"
APP_USER_MODEL_ID = "Sanshi.English.Study"
DEFAULT_PORT = 8765


def bundle_root() -> Path:
    return Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent))


def app_home() -> Path:
    base = os.environ.get("LOCALAPPDATA") or (Path.home() / "AppData" / "Local")
    return Path(base) / "EnglishCompanion"


def log_message(message: str) -> None:
    try:
        folder = app_home() / "logs"
        folder.mkdir(parents=True, exist_ok=True)
        with (folder / "desktop.log").open("a", encoding="utf-8") as handle:
            handle.write(f"{datetime.now().isoformat(timespec='seconds')} {message}\n")
    except OSError:
        pass


def is_our_server(url: str) -> bool:
    """只把能返回本应用结构的服务当作已运行的自己。"""
    try:
        with urllib.request.urlopen(url + "/api/home", timeout=0.8) as response:
            data = json.load(response)
        return isinstance(data, dict) and "card" in data and "today" in data
    except Exception:
        return False


def port_is_open(port: int) -> bool:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.settimeout(0.35)
        return sock.connect_ex(("127.0.0.1", port)) == 0


def configure_data(materials: str | None = None) -> None:
    """在导入应用前固定可写目录，避免把记录写进临时解包目录。"""
    data_dir = app_home() / "data"
    data_dir.mkdir(parents=True, exist_ok=True)
    os.environ["ENGLISH_COMPANION_DB"] = str(data_dir / "learning.sqlite3")
    if materials:
        resolved = Path(materials).expanduser().resolve()
        if not resolved.is_dir():
            raise ValueError(f"找不到资料文件夹：{resolved}")
        os.environ["ENGLISH_COMPANION_MATERIALS"] = str(resolved)
    elif not os.environ.get("ENGLISH_COMPANION_MATERIALS"):
        # 源码直接运行桌面入口时，资料仍是上一级的用户原始资料夹。
        if not getattr(sys, "frozen", False):
            os.environ["ENGLISH_COMPANION_MATERIALS"] = str(
                Path(__file__).resolve().parent.parent
            )


def find_edge() -> Path | None:
    candidates = [
        Path(os.environ.get("PROGRAMFILES(X86)", r"C:\Program Files (x86)"))
        / "Microsoft/Edge/Application/msedge.exe",
        Path(os.environ.get("PROGRAMFILES", r"C:\Program Files"))
        / "Microsoft/Edge/Application/msedge.exe",
        Path(os.environ.get("LOCALAPPDATA", "")) / "Microsoft/Edge/Application/msedge.exe",
    ]
    return next((path for path in candidates if path.is_file()), None)


def open_study(url: str) -> None:
    """优先用 Edge 应用窗口；找不到 Edge 时交给系统默认浏览器。"""
    edge = find_edge()
    if edge:
        try:
            subprocess.Popen(
                [str(edge), f"--app={url}", "--no-first-run"],
                close_fds=True,
            )
            return
        except OSError:
            pass
    import webbrowser

    webbrowser.open(url, new=2)


class ControlWindow:
    BG = "#f8f3e7"
    CARD = "#fffdf8"
    INK = "#1b3d36"
    GREEN = "#1f5147"
    ORANGE = "#d8753c"
    MUTED = "#6d766d"

    def __init__(self, url: str, materials_dir: str, port: int):
        import tkinter as tk
        from tkinter import font as tkfont

        self.tk = tk
        self.url = url
        self.closing = False
        self.server = None
        self.root = tk.Tk()
        self.root.title(APP_NAME)
        self.root.configure(bg=self.BG)
        self.root.geometry("500x344")
        self.root.minsize(500, 344)
        self.root.resizable(False, False)
        icon = bundle_root() / "assets" / "sanshi.ico"
        if icon.is_file():
            try:
                self.root.iconbitmap(default=str(icon))
            except tk.TclError:
                pass
        family = "Microsoft YaHei UI"
        self.font_brand = tkfont.Font(family=family, size=20, weight="bold")
        self.font_title = tkfont.Font(family=family, size=15, weight="bold")
        self.font_body = tkfont.Font(family=family, size=10)
        self.font_small = tkfont.Font(family=family, size=9)
        self.font_button = tkfont.Font(family=family, size=10, weight="bold")
        self.build(materials_dir)
        self.root.protocol("WM_DELETE_WINDOW", self.close)
        self.root.after(350, lambda: self.root.lift())

    def build(self, materials_dir: str) -> None:
        tk = self.tk
        outer = tk.Frame(self.root, bg=self.BG, padx=28, pady=23)
        outer.pack(fill="both", expand=True)

        brand_row = tk.Frame(outer, bg=self.BG)
        brand_row.pack(fill="x")
        self.mark_image = tk.PhotoImage(file=str(bundle_root() / "assets" / "icons" / "sanshi-64.png"))
        mark = tk.Label(brand_row, image=self.mark_image, bg=self.BG, borderwidth=0)
        mark.pack(side="left")
        names = tk.Frame(brand_row, bg=self.BG, padx=13)
        names.pack(side="left")
        tk.Label(names, text=APP_NAME, bg=self.BG, fg=self.INK, font=self.font_title).pack(anchor="w")
        tk.Label(names, text="每天走一小阶 · 本地学习软件", bg=self.BG, fg=self.MUTED, font=self.font_small).pack(anchor="w", pady=(3, 0))

        card = tk.Frame(outer, bg=self.CARD, highlightthickness=1, highlightbackground="#ded6c5", padx=18, pady=15)
        card.pack(fill="x", pady=(18, 0))
        self.status = tk.Label(card, text="●  学习服务已就绪", bg=self.CARD, fg=self.GREEN, font=self.font_button)
        self.status.pack(anchor="w")
        tk.Label(
            card,
            text="学习窗口会自动打开；关掉网页不会丢进度。\n下次双击，再从上次停下的那一小节继续。",
            bg=self.CARD, fg=self.INK, font=self.font_body, justify="left", pady=7,
        ).pack(anchor="w")
        tk.Label(card, text=self.url.replace("http://", "本机地址  "), bg=self.CARD, fg=self.MUTED, font=self.font_small).pack(anchor="w")

        buttons = tk.Frame(outer, bg=self.BG)
        buttons.pack(fill="x", pady=(17, 0))
        self.open_button = tk.Button(
            buttons, text="打开学习窗口", command=self.reopen, bg=self.ORANGE, fg="white",
            activebackground="#c56733", activeforeground="white", font=self.font_button,
            relief="flat", bd=0, padx=22, pady=9, cursor="hand2",
        )
        self.open_button.pack(side="left")
        self.close_button = tk.Button(
            buttons, text="退出", command=self.close, bg=self.BG, fg=self.INK,
            activebackground="#ece3d2", font=self.font_button, relief="flat", bd=0,
            padx=20, pady=9, cursor="hand2",
        )
        self.close_button.pack(side="left", padx=(10, 0))
        tk.Label(
            buttons, text="只在当前电脑运行 · 不上传记录", bg=self.BG, fg=self.MUTED, font=self.font_small,
        ).pack(side="right")

        footer = tk.Frame(outer, bg=self.BG)
        footer.pack(fill="x", pady=(14, 0))
        materials_text = f"资料：只读使用 {materials_dir}" if materials_dir else "资料：未找到同目录资料，内置起步课程仍可使用"
        if len(materials_text) > 58:
            materials_text = "资料：" + ("已找到同目录学习资料（只读）" if materials_dir else "未找到，内置课程仍可使用")
        tk.Label(footer, text=materials_text, bg=self.BG, fg=self.MUTED, font=self.font_small).pack(anchor="w")
        tk.Label(footer, text="完成诊断后，学习记录只保存在这台电脑。", bg=self.BG, fg=self.MUTED, font=self.font_small).pack(anchor="w", pady=(2, 0))

    def reopen(self) -> None:
        try:
            open_study(self.url)
        except Exception as error:
            log_message(f"open browser failed: {error!r}")
            self.status.config(text="浏览器没有打开，请退出后重新双击。", fg="#b24f30")

    def auto_open(self) -> None:
        if not self.closing:
            self.reopen()

    def set_server(self, server) -> None:
        self.server = server

    def close(self) -> None:
        if self.closing:
            return
        self.closing = True
        self.status.config(text="正在保存进度并退出…", fg=self.ORANGE)
        self.open_button.config(state="disabled")
        self.close_button.config(state="disabled")
        server = self.server

        def stop() -> None:
            try:
                if server is not None:
                    server.shutdown()
                    server.server_close()
            except Exception:
                log_message(traceback.format_exc())
            finally:
                self.root.after(0, self.root.destroy)

        threading.Thread(target=stop, daemon=True).start()


def main() -> int:
    parser = argparse.ArgumentParser(add_help=False)
    parser.add_argument("--materials", help="只读资料目录，默认查找 exe 同目录或上一级")
    parser.add_argument("--no-browser", action="store_true", help="启动但不打开学习窗口")
    parser.add_argument("--no-window", action="store_true", help="只提供本机服务，不创建控制窗（测试用）")
    args, _unknown = parser.parse_known_args()
    try:
        import ctypes

        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(APP_USER_MODEL_ID)
    except (AttributeError, OSError):
        pass
    log_message("launch")
    default_url = f"http://127.0.0.1:{DEFAULT_PORT}"
    if is_our_server(default_url):
        # 同机再次启动时复用已经在运行的服务；数据仍在同一个 LocalAppData。
        if not args.no_browser:
            open_study(default_url)
        return 0

    try:
        configure_data(args.materials)
        from werkzeug.serving import make_server

        import app as application

        # 优先固定端口；被其他程序占用时使用空闲端口，不干扰别的软件。
        preferred = DEFAULT_PORT if not port_is_open(DEFAULT_PORT) else 0
        server = make_server("127.0.0.1", preferred, application.app, threaded=True)
        port = server.server_port
        url = f"http://127.0.0.1:{port}"
        thread = threading.Thread(target=server.serve_forever, name="sanshi-english", daemon=True)
        thread.start()
        log_message(f"server {url}; data={application.app.config['DATABASE']}; materials={application.app.config['MATERIALS_DIR']}")

        if args.no_window:
            thread.join()
            return 0

        window = ControlWindow(url, application.app.config["MATERIALS_DIR"], port)
        window.set_server(server)
        if not args.no_browser:
            window.root.after(550, window.auto_open)
        window.root.mainloop()
        return 0
    except Exception as error:
        log_message(traceback.format_exc())
        if not args.no_window:
            try:
                from tkinter import messagebox

                messagebox.showerror(
                    APP_NAME + " 暂时没有启动",
                    "启动时遇到问题。\n\n"
                    + str(error)
                    + "\n\n请确认磁盘可写，再重新双击。\n日志："
                    + str(app_home() / "logs" / "desktop.log"),
                )
            except Exception:
                pass
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
