"""面板窗口：内嵌浏览器显示本地页面。"""

from __future__ import annotations

from PyQt5.QtCore import Qt, QUrl
from PyQt5.QtWebEngineWidgets import QWebEngineView
from PyQt5.QtWidgets import QAction, QLabel, QMainWindow, QToolBar

from ..version import APP_NAME, VERSION


class WebWindow(QMainWindow):
    def __init__(self, url: str, log=None, on_close=None) -> None:
        super().__init__()
        self.url = url
        self.log = log
        self.on_close = on_close

        self.setWindowTitle("%s v%s — 作业版本归类与对比" % (APP_NAME, VERSION))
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

        self.act_folder = QAction("打开作业文件夹", self)
        self.act_folder.triggered.connect(self._open_folder)
        bar.addAction(self.act_folder)

        self.view = QWebEngineView(self)
        self.view.loadFinished.connect(self._on_loaded)
        self.setCentralWidget(self.view)
        self.view.load(QUrl(url))

        self.statusBar().showMessage("本地服务：%s" % url)

    def reload(self) -> None:
        self.view.reload()

    def closeEvent(self, event) -> None:  # noqa: N802
        if self.on_close:
            event.ignore()
            self.hide()
            self.on_close()
            return
        super().closeEvent(event)

    def _open_browser(self) -> None:
        from PyQt5.QtGui import QDesktopServices

        QDesktopServices.openUrl(QUrl(self.url))

    def _open_folder(self) -> None:
        import os

        from ..config import Config

        cfg = Config.load()
        for folder in cfg.folders:
            if folder.enabled and os.path.isdir(folder.path):
                os.startfile(folder.path)  # noqa: S606
                return

    def _on_loaded(self, ok: bool) -> None:
        if ok:
            return
        if self.log:
            self.log.info("面板加载失败：%s" % self.url)
        self.view.setHtml(
            "<html><head><meta charset='utf-8'></head>"
            "<body style=\"font-family:'Microsoft YaHei UI',sans-serif;padding:40px;color:#333\">"
            "<h2>面板没能加载出来</h2><p>本地服务地址：%s</p>"
            "<p>点工具栏「刷新」重试，或用「在浏览器打开」查看原因。</p></body></html>" % self.url
        )
