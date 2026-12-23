"""火花守护 启动入口。

必须以管理员身份运行：抖音电脑版以更高权限运行，
非管理员进程连窗口置前和截图都会被 UIPI 拒绝。
"""

from __future__ import annotations

import os
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from app import winapi  # noqa: E402  先设 DPI 感知
from app.config import DB_PATH, LOG_DIR, Config  # noqa: E402
from app.logger import LogBus  # noqa: E402
from app.state import StateStore  # noqa: E402
from app.version import VERSION  # noqa: E402


def _is_ascii(text: str) -> bool:
    return all(ord(ch) < 128 for ch in text)


def _relaunch_via_ascii_link() -> bool:
    """程序装在中文目录时，Qt 内嵌浏览器读 ICU 数据会失败（进程直接退出）。

    这里用英文目录联接（junction）把安装目录映射成纯英文路径，再从那里重启自己。
    启动后所有路径都是英文，内嵌浏览器就正常了。
    """
    if os.environ.get("SPARKGUARD_RELAUNCHED"):
        return False
    app_dir = os.path.dirname(os.path.abspath(sys.executable))
    root = os.environ.get("PROGRAMDATA") or os.environ.get("PUBLIC")
    if not root or not _is_ascii(root):
        return False
    link = os.path.join(root, "SparkGuard", "app")
    if not _is_ascii(link):
        return False
    try:
        os.makedirs(os.path.dirname(link), exist_ok=True)
        if os.path.isdir(link):
            if os.path.realpath(link).lower() == app_dir.lower():
                pass  # 联接已指向当前目录，直接用
            else:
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
        env["SPARKGUARD_RELAUNCHED"] = "1"
        subprocess.Popen([exe] + sys.argv[1:], cwd=link, env=env, close_fds=True)
        return True
    except Exception:  # noqa: BLE001
        return False


def main() -> int:
    if not winapi.is_admin():
        print("需要管理员权限（抖音以较高权限运行），正在请求提权…")
        if winapi.relaunch_as_admin():
            return 0
        print("提权被拒绝。请右键 main.py / run.bat 选择「以管理员身份运行」。")
        return 1

    # 中文安装路径 + 内嵌浏览器 = 启动即退出，先换成英文路径再继续
    frozen = bool(getattr(sys, "frozen", False))
    webview_ok = True
    if frozen and not _is_ascii(os.path.dirname(os.path.abspath(sys.executable))):
        if _relaunch_via_ascii_link():
            return 0
        webview_ok = False

    from PyQt5.QtCore import Qt
    from PyQt5.QtWidgets import QApplication

    # 内嵌浏览器必须在 QApplication 创建前 import，否则 QtWebEngine 起不来
    try:
        from PyQt5 import QtWebEngineWidgets  # noqa: F401
        HAS_WEBENGINE = True
    except Exception:  # noqa: BLE001
        HAS_WEBENGINE = False

    QApplication.setAttribute(Qt.AA_EnableHighDpiScaling, True)
    QApplication.setAttribute(Qt.AA_UseHighDpiPixmaps, True)

    app = QApplication(sys.argv)
    app.setApplicationName("SparkGuard")

    cfg = Config.load()
    log = LogBus(LOG_DIR)
    store = StateStore(DB_PATH)
    log.info("启动 %s v%s" % ("火花守护", VERSION))

    # 网页版随主程序一起起来（后台线程，端口被占用就跳过，不影响桌面功能）
    from app.webapi import DEFAULT_PORT, start_in_thread, stop_server

    web = start_in_thread(DEFAULT_PORT, log)
    web_url = ("http://127.0.0.1:%d/" % DEFAULT_PORT) if web else None

    from app.ui.main_window import MainWindow

    desktop: dict = {"win": None}

    def open_desktop() -> None:
        if desktop["win"] is None:
            desktop["win"] = MainWindow(cfg, store, log, web_url=web_url)
            desktop["win"].setAttribute(Qt.WA_DeleteOnClose, False)
        desktop["win"].show()
        desktop["win"].raise_()
        desktop["win"].activateWindow()

    if web_url and HAS_WEBENGINE and webview_ok:
        from app.ui.web_window import WebWindow

        win = WebWindow(web_url, log)
        win.desktop_requested.connect(open_desktop)
        win.show()
    else:
        log.info("网页版不可用，使用桌面版界面")
        open_desktop()

    code = app.exec_()
    stop_server(web)
    store.close()
    return code


if __name__ == "__main__":
    raise SystemExit(main())
