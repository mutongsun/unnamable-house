"""网页版主窗口：用内嵌浏览器直接显示「火花守护-web」那套界面。

本地 webapi 只在 127.0.0.1 上跑，页面里的接口请求和页面同源，所以不用处理 CORS。
保留了进桌面版的入口（校准、少量高级项只在桌面版里有）。
"""

from __future__ import annotations

from PyQt5.QtCore import Qt, QUrl, pyqtSignal
from PyQt5.QtWebEngineWidgets import QWebEngineView
from PyQt5.QtWidgets import QAction, QLabel, QMainWindow, QToolBar

from ..version import APP_NAME, VERSION


class WebWindow(QMainWindow):
    # 点「桌面版」时由 main.py 决定怎么打开（懒加载，不重复创建）
    desktop_requested = pyqtSignal()

    def __init__(self, url: str, log=None) -> None:
        super().__init__()
        self.url = url
        self.log = log

        self.setWindowTitle("%s v%s — 抖音续火花本地工具（非官方）" % (APP_NAME, VERSION))
        self.resize(1360, 900)

        bar = QToolBar("工具栏")
        bar.setMovable(False)
        bar.setToolButtonStyle(Qt.ToolButtonTextOnly)
        self.addToolBar(bar)

        title = QLabel("  %s v%s  " % (APP_NAME, VERSION))
        title.setStyleSheet("font-weight:600;")
        bar.addWidget(title)
        bar.addSeparator()

        self.act_refresh = QAction("刷新", self)
        self.act_refresh.setShortcut("F5")
        self.act_refresh.triggered.connect(self.reload)
        bar.addAction(self.act_refresh)

        self.act_browser = QAction("在浏览器打开", self)
        self.act_browser.triggered.connect(self._open_browser)
        bar.addAction(self.act_browser)

        self.act_desktop = QAction("桌面版（校准）", self)
        self.act_desktop.setToolTip("需要校准界面或调整高级参数时使用")
        self.act_desktop.triggered.connect(self.desktop_requested.emit)
        bar.addAction(self.act_desktop)

        self.view = QWebEngineView(self)
        self.view.loadFinished.connect(self._on_loaded)
        self.setCentralWidget(self.view)
        self.view.load(QUrl(url))

        self.statusBar().showMessage("本地服务：%s" % url)

    # ---------------- 行为 ----------------

    def reload(self) -> None:
        self.view.reload()

    def _open_browser(self) -> None:
        from PyQt5.QtGui import QDesktopServices

        QDesktopServices.openUrl(QUrl(self.url))

    def _on_loaded(self, ok: bool) -> None:
        if ok:
            return
        if self.log:
            self.log.info("网页版加载失败：%s" % self.url)
        self.view.setHtml(
            "<html><head><meta charset='utf-8'></head>"
            "<body style=\"font-family:'Microsoft YaHei UI',sans-serif;padding:40px;color:#333\">"
            "<h2>网页版没能加载出来</h2>"
            "<p>本地服务地址：%s</p>"
            "<p>可以点工具栏的「刷新」重试，或用「在浏览器打开」查看原因；"
            "桌面版功能不受影响，点「桌面版（校准）」即可。</p>"
            "</body></html>" % self.url
        )
