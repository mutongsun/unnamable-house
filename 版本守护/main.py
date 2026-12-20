"""版本守护 启动入口（源码版 / 打包版通用）。

python main.py 会起本地面板（http://127.0.0.1:8789），在窗口里显示，
并常驻托盘继续监听——关掉窗口只是收进托盘，不会停止归组。
"""

from __future__ import annotations

import os
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from app.config import LOG_DIR  # noqa: E402
from app.logger import LogBus  # noqa: E402
from app.version import VERSION_LABEL  # noqa: E402


def _is_ascii(text: str) -> bool:
    return all(ord(ch) < 128 for ch in text)


def _relaunch_via_ascii_link() -> bool:
    """打包版装在中文目录时，QtWebEngine 读资源会失败，用英文目录联接重启一次。"""
    if os.environ.get("VERSIONGUARD_RELAUNCHED"):
        return False
    app_dir = os.path.dirname(os.path.abspath(sys.executable))
    root = os.environ.get("PROGRAMDATA") or os.environ.get("PUBLIC")
    if not root or not _is_ascii(root):
        return False
    link = os.path.join(root, "VersionGuard", "app")
    if not _is_ascii(link):
        return False
    try:
        os.makedirs(os.path.dirname(link), exist_ok=True)
        if os.path.isdir(link):
            if os.path.realpath(link).lower() != app_dir.lower():
                os.rmdir(link)
    except OSError:
        return False
    if not os.path.isdir(link):
        try:
            import _winapi

            _winapi.CreateJunction(app_dir, link)
        except Exception:  # noqa: BLE001
            return False
    exe = os.path.join(link, os.path.basename(sys.executable))
    if not os.path.isfile(exe):
        return False
    try:
        env = dict(os.environ)
        env["VERSIONGUARD_RELAUNCHED"] = "1"
        env["VERSIONGUARD_HOME"] = app_dir  # 数据仍写回真实安装目录
        subprocess.Popen([exe] + sys.argv[1:], cwd=link, env=env, close_fds=True)
        return True
    except Exception:  # noqa: BLE001
        return False


def main() -> int:
    frozen = bool(getattr(sys, "frozen", False))
    if frozen and not _is_ascii(os.path.dirname(os.path.abspath(sys.executable))):
        if _relaunch_via_ascii_link():
            return 0

    from PyQt5.QtCore import Qt
    from PyQt5.QtWidgets import QApplication, QMessageBox

    from PyQt5 import QtWebEngineWidgets  # noqa: F401  必须在 QApplication 之前

    QApplication.setAttribute(Qt.AA_EnableHighDpiScaling, True)
    QApplication.setAttribute(Qt.AA_UseHighDpiPixmaps, True)

    app = QApplication(sys.argv)
    app.setApplicationName("VersionGuard")
    app.setQuitOnLastWindowClosed(False)  # 关窗口只收进托盘

    log = LogBus(LOG_DIR)
    log.info("启动 版本守护 %s" % VERSION_LABEL)

    from app.webapi import DEFAULT_PORT, start_in_thread, stop_server

    httpd = start_in_thread(DEFAULT_PORT, log)
    if httpd is None:
        QMessageBox.warning(
            None, "版本守护",
            "本地面板没能启动（端口 %d 可能被占用）。\n"
            "可以先关掉占用端口的程序再试。" % DEFAULT_PORT,
        )
        return 1

    api = getattr(httpd, "versionguard_api", None)

    from app.ui.tray import Tray
    from app.ui.web_window import WebWindow

    win = WebWindow("http://127.0.0.1:%d/" % DEFAULT_PORT, log)
    win.show()

    def open_panel() -> None:
        win.showNormal()
        win.raise_()
        win.activateWindow()

    def do_scan() -> None:
        if api:
            api.scheduler.scan_async()

    def open_folder() -> None:
        from app.config import Config

        cfg = Config.load()
        for folder in cfg.folders:
            if folder.enabled and os.path.isdir(folder.path):
                os.startfile(folder.path)  # noqa: S606
                return

    def quit_app() -> None:
        tray.hide()
        app.quit()

    tray = Tray(open_panel, do_scan, open_folder, quit_app)
    tray.show()
    tray.notify("版本守护已启动", "正在后台整理作业版本；关掉窗口也会继续，点托盘图标可重新打开。", 4000)

    def on_result(stats) -> None:
        if not stats:
            return
        parts = []
        if stats.get("new_groups"):
            parts.append("新分组 %d 组" % stats["new_groups"])
        if stats.get("new_versions"):
            parts.append("新版本 %d 个" % stats["new_versions"])
        if stats.get("duplicates"):
            parts.append("重复文件 %d 个" % stats["duplicates"])
        if not parts:
            return
        tray.notify("版本守护 · 有新变化", "，".join(parts) + "，点开面板看看。")

    if api:
        api.scheduler.on_result = on_result

    win.on_close = lambda: tray.notify(
        "版本守护还在后台", "窗口已收进托盘，监听继续；点托盘图标可以重新打开。", 3000
    )

    code = app.exec_()
    tray.hide()
    stop_server(httpd)
    return code


if __name__ == "__main__":
    raise SystemExit(main())
