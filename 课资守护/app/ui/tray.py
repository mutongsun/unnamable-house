"""托盘图标与通知。

课资守护要常驻监听，所以关窗口只是收进托盘，不退出程序。
图标用代码画，不依赖外部资源文件。
"""

from __future__ import annotations

from PyQt5.QtCore import QPointF, Qt
from PyQt5.QtGui import QColor, QIcon, QPainter, QPen, QPixmap
from PyQt5.QtWidgets import QAction, QMenu, QSystemTrayIcon


def make_icon(size: int = 64) -> QIcon:
    """橙红圆角方块 + 白色对勾，和面板里的品牌色一致。"""
    pm = QPixmap(size, size)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing)
    p.setPen(Qt.NoPen)
    p.setBrush(QColor("#E2572B"))
    p.drawRoundedRect(2, 2, size - 4, size - 4, size * 0.26, size * 0.26)

    pen = QPen(QColor("#FFFFFF"))
    pen.setWidth(max(3, int(size * 0.085)))
    pen.setCapStyle(Qt.RoundCap)
    pen.setJoinStyle(Qt.RoundJoin)
    p.setPen(pen)
    p.drawPolyline(
        QPointF(size * 0.28, size * 0.52),
        QPointF(size * 0.44, size * 0.68),
        QPointF(size * 0.72, size * 0.34),
    )
    p.end()
    return QIcon(pm)


class Tray(QSystemTrayIcon):
    """托盘：菜单只有四件事，双击也能打开面板。"""

    def __init__(self, on_open, on_scan, on_library, on_quit, parent=None) -> None:
        super().__init__(make_icon(), parent)
        self._on_open = on_open
        self.setToolTip("课资守护 · 课程资料追更")
        self.setIcon(make_icon())

        menu = QMenu()
        act_open = QAction("打开面板", menu)
        act_open.triggered.connect(on_open)
        menu.addAction(act_open)

        act_scan = QAction("立即扫描", menu)
        act_scan.triggered.connect(on_scan)
        menu.addAction(act_scan)

        act_lib = QAction("打开课资库", menu)
        act_lib.triggered.connect(on_library)
        menu.addAction(act_lib)

        menu.addSeparator()
        act_quit = QAction("退出", menu)
        act_quit.triggered.connect(on_quit)
        menu.addAction(act_quit)

        self.setContextMenu(menu)
        self.activated.connect(self._activated)

    def _activated(self, reason) -> None:
        if reason in (QSystemTrayIcon.Trigger, QSystemTrayIcon.DoubleClick):
            self._on_open()

    def notify(self, title: str, message: str, ms: int = 6000) -> None:
        self.showMessage(title, message, QSystemTrayIcon.Information, ms)
