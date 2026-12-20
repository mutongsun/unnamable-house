"""托盘图标与通知：关窗口只收进托盘，连播和检查继续跑。

图标用代码画：橙红圆角方块 + 白色播放三角 + 底部进度线。
"""

from __future__ import annotations

from PyQt5.QtCore import QPointF, Qt
from PyQt5.QtGui import QColor, QIcon, QPainter, QPen, QPixmap, QPolygonF
from PyQt5.QtWidgets import QAction, QMenu, QSystemTrayIcon


def make_icon(size: int = 64) -> QIcon:
    pm = QPixmap(size, size)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing)
    p.setPen(Qt.NoPen)
    p.setBrush(QColor("#E2572B"))
    p.drawRoundedRect(2, 2, size - 4, size - 4, size * 0.26, size * 0.26)

    s = size
    p.setBrush(QColor("#FFFFFF"))
    p.drawPolygon(QPolygonF([
        QPointF(s * 0.40, s * 0.30),
        QPointF(s * 0.40, s * 0.64),
        QPointF(s * 0.70, s * 0.47),
    ]))

    pen = QPen(QColor("#FFFFFF"))
    pen.setWidth(max(2, int(size * 0.06)))
    pen.setCapStyle(Qt.RoundCap)
    p.setPen(pen)
    p.drawLine(QPointF(s * 0.28, s * 0.78), QPointF(s * 0.72, s * 0.78))
    p.end()
    return QIcon(pm)


class Tray(QSystemTrayIcon):
    def __init__(self, on_open, on_refresh, on_start, on_quit, parent=None) -> None:
        super().__init__(make_icon(), parent)
        self._on_open = on_open
        self.setToolTip("视刷守护 · 学习通视频任务点守护")
        self.setIcon(make_icon())

        menu = QMenu()
        act_open = QAction("打开面板", menu)
        act_open.triggered.connect(on_open)
        menu.addAction(act_open)

        act_refresh = QAction("立即刷新任务点", menu)
        act_refresh.triggered.connect(on_refresh)
        menu.addAction(act_refresh)

        act_start = QAction("开始连播", menu)
        act_start.triggered.connect(on_start)
        menu.addAction(act_start)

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
