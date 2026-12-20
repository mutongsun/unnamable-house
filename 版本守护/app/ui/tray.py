"""托盘图标与通知：关窗口只收进托盘，监听继续跑。

图标用代码画：橙红圆角方块 + 三层叠纸的线条，和「版本」的意思对上。
"""

from __future__ import annotations

from PyQt5.QtCore import QPointF, Qt
from PyQt5.QtGui import QColor, QIcon, QPainter, QPen, QPixmap
from PyQt5.QtWidgets import QAction, QMenu, QSystemTrayIcon


def make_icon(size: int = 64) -> QIcon:
    pm = QPixmap(size, size)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing)
    p.setPen(Qt.NoPen)
    p.setBrush(QColor("#E2572B"))
    p.drawRoundedRect(2, 2, size - 4, size - 4, size * 0.26, size * 0.26)

    pen = QPen(QColor("#FFFFFF"))
    pen.setWidth(max(2, int(size * 0.07)))
    pen.setCapStyle(Qt.RoundCap)
    pen.setJoinStyle(Qt.RoundJoin)
    p.setPen(pen)
    s = size
    p.drawPolyline(
        QPointF(s * 0.28, s * 0.40),
        QPointF(s * 0.50, s * 0.29),
        QPointF(s * 0.72, s * 0.40),
        QPointF(s * 0.50, s * 0.51),
        QPointF(s * 0.28, s * 0.40),
    )
    p.drawPolyline(
        QPointF(s * 0.28, s * 0.54),
        QPointF(s * 0.50, s * 0.65),
        QPointF(s * 0.72, s * 0.54),
    )
    p.drawPolyline(
        QPointF(s * 0.28, s * 0.66),
        QPointF(s * 0.50, s * 0.77),
        QPointF(s * 0.72, s * 0.66),
    )
    p.end()
    return QIcon(pm)


class Tray(QSystemTrayIcon):
    def __init__(self, on_open, on_scan, on_folder, on_quit, parent=None) -> None:
        super().__init__(make_icon(), parent)
        self._on_open = on_open
        self.setToolTip("版本守护 · 作业版本归类与对比")
        self.setIcon(make_icon())

        menu = QMenu()
        act_open = QAction("打开面板", menu)
        act_open.triggered.connect(on_open)
        menu.addAction(act_open)

        act_scan = QAction("立即扫描", menu)
        act_scan.triggered.connect(on_scan)
        menu.addAction(act_scan)

        act_folder = QAction("打开作业文件夹", menu)
        act_folder.triggered.connect(on_folder)
        menu.addAction(act_folder)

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
