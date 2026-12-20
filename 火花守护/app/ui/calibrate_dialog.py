"""校准向导：抓一张抖音窗口截图，点哪儿认哪儿。

抖音界面改版或换分辨率后，只要在这里重新点一遍，工具就能继续用。
"""

from __future__ import annotations

import os

from PyQt5.QtCore import Qt, QPoint
from PyQt5.QtGui import QImage, QPainter, QPen, QPixmap, QColor
from PyQt5.QtWidgets import (
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QHBoxLayout,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QMessageBox,
    QPushButton,
    QVBoxLayout,
)

from .. import winapi
from ..config import ANCHOR_LABELS, TEMPLATE_DIR, Anchor, Config
from ..vision import anchor_from_point, imread, resolve_point

TEMPLATE_ITEMS = {
    "smiley": ("表情按钮（笑脸图标）", 48),
    "flame": ("续火花火焰表情", 76),
    "placeholder": ("输入框占位文字「发送消息」", 100),
    "send": ("发送按钮（红色圆箭头）", 44),
    "msg_nav": ("顶部「消息」入口图标", 44),
    "list_search": ("会话列表顶部「搜索」框", 160),
}


class CalibrateDialog(QDialog):
    def __init__(self, cfg: Config, log, parent=None) -> None:
        super().__init__(parent)
        self.cfg = cfg
        self.log = log
        self.hwnd = None
        self.rect = None
        self.img = None
        self.scale = 1.0
        self.pixmap = None

        self.setWindowTitle("校准向导 — 点选界面元素")
        self.resize(1180, 760)

        root = QHBoxLayout(self)

        left = QVBoxLayout()
        left.addWidget(QLabel("① 先选一个目标，② 抓图，③ 在右图上点它"))
        self.list = QListWidget()
        for key, label in ANCHOR_LABELS.items():
            it = QListWidgetItem("")
            it.setData(Qt.UserRole, ("anchor", key))
            self.list.addItem(it)
        self.list.addItem(QListWidgetItem("———— 模板（影响识别） ————"))
        self.list.item(self.list.count() - 1).setFlags(Qt.NoItemFlags)
        for key, (label, _size) in TEMPLATE_ITEMS.items():
            it = QListWidgetItem("")
            it.setData(Qt.UserRole, ("template", key))
            self.list.addItem(it)
        self.list.currentRowChanged.connect(lambda _r: self._refresh_list())
        left.addWidget(self.list, 1)

        row = QHBoxLayout()
        self.btn_grab = QPushButton("抓取抖音当前画面")
        self.btn_grab.clicked.connect(self.grab_window)
        row.addWidget(self.btn_grab)
        left.addLayout(row)
        left.addWidget(QLabel("提示：抓图会把抖音窗口置前并最大化，属正常行为。"))

        right = QVBoxLayout()
        self.hint = QLabel("还没抓图。先点「抓取抖音当前画面」。")
        self.hint.setWordWrap(True)
        right.addWidget(self.hint)
        self.canvas = QLabel()
        self.canvas.setAlignment(Qt.AlignCenter)
        self.canvas.setStyleSheet("background:#0b1020;border:1px solid #253052;")
        self.canvas.setMinimumSize(760, 560)
        self.canvas.mousePressEvent = self._canvas_click  # type: ignore
        right.addWidget(self.canvas, 1)

        root.addLayout(left, 0)
        root.addLayout(right, 1)

        btns = QDialogButtonBox(QDialogButtonBox.Save | QDialogButtonBox.Cancel)
        btns.button(QDialogButtonBox.Save).setText("保存校准")
        btns.accepted.connect(self.save)
        btns.rejected.connect(self.reject)
        right.addWidget(btns)

        self.list.setCurrentRow(0)
        self._refresh_list()

    # ---------------- 列表 ----------------

    def _refresh_list(self) -> None:
        for i in range(self.list.count()):
            it = self.list.item(i)
            data = it.data(Qt.UserRole)
            if not data:
                continue
            kind, key = data
            if kind == "anchor":
                anchor = self.cfg.anchor(key)
                mark = "✔" if anchor.is_set() else "○"
                it.setText("%s %s" % (mark, ANCHOR_LABELS[key]))
            else:
                label, _ = TEMPLATE_ITEMS[key]
                exists = os.path.exists(os.path.join(TEMPLATE_DIR, key + ".png"))
                it.setText("%s 【模板】%s" % ("✔" if exists else "○", label))

    def _current(self):
        it = self.list.currentItem()
        return it.data(Qt.UserRole) if it else None

    # ---------------- 抓图 ----------------

    def grab_window(self) -> None:
        hwnd = winapi.find_window(self.cfg.window.class_name, self.cfg.window.title)
        if not hwnd:
            QMessageBox.warning(self, "找不到窗口", "没找到抖音窗口，请先打开抖音电脑版。")
            return
        try:
            self.rect = winapi.activate(hwnd, maximize=True)
            self.hwnd = hwnd
            self.img = winapi.grab(hwnd)
        except Exception as exc:  # noqa: BLE001
            QMessageBox.critical(self, "抓图失败", str(exc))
            return
        self._render()
        self.hint.setText("已抓图 %d×%d。现在在左表选目标，然后在图上点它的位置。"
                          % (self.img.shape[1], self.img.shape[0]))

    def _render(self) -> None:
        if self.img is None:
            return
        h, w = self.img.shape[:2]
        qimg = QImage(self.img.data, w, h, 3 * w, QImage.Format_RGB888).copy()
        pm = QPixmap.fromImage(qimg)
        aw = max(self.canvas.width() - 8, 320)
        ah = max(self.canvas.height() - 8, 240)
        self.scale = min(aw / w, ah / h, 1.0)
        pm = pm.scaled(int(w * self.scale), int(h * self.scale),
                       Qt.KeepAspectRatio, Qt.SmoothTransformation)

        painter = QPainter(pm)
        painter.setRenderHint(QPainter.Antialiasing)
        for key, anchor in self.cfg.anchors.items():
            if not anchor.is_set() or self.rect is None:
                continue
            pt = resolve_point(self.rect, anchor)
            if not pt:
                continue
            x = (pt[0] - self.rect.left) * self.scale
            y = (pt[1] - self.rect.top) * self.scale
            painter.setPen(QPen(QColor("#3ddc97"), 2))
            painter.drawEllipse(QPoint(int(x), int(y)), 10, 10)
            painter.drawLine(int(x) - 14, int(y), int(x) + 14, int(y))
            painter.drawLine(int(x), int(y) - 14, int(x), int(y) + 14)
        painter.end()
        self.pixmap = pm
        self.canvas.setPixmap(pm)

    # ---------------- 点击 ----------------

    def _canvas_click(self, event) -> None:  # noqa: ANN001
        if self.img is None or self.rect is None:
            return
        # QLabel 居中显示，需要扣掉留白
        off_x = (self.canvas.width() - self.pixmap.width()) // 2 if self.pixmap else 0
        off_y = (self.canvas.height() - self.pixmap.height()) // 2 if self.pixmap else 0
        ix = int((event.pos().x() - off_x) / self.scale)
        iy = int((event.pos().y() - off_y) / self.scale)
        h, w = self.img.shape[:2]
        if ix < 0 or iy < 0 or ix >= w or iy >= h:
            return

        cur = self._current()
        if not cur:
            return
        kind, key = cur
        if kind == "anchor":
            origin = self.cfg.anchor(key).origin
            ax, ay = anchor_from_point(self.rect, self.rect.left + ix, self.rect.top + iy, origin)
            self.cfg.anchors[key] = Anchor(ax, ay, origin)
            self.hint.setText("已记录「%s」：距右边缘 %d px，距%s边缘 %d px"
                              % (ANCHOR_LABELS[key], ax,
                                 "上" if origin == "right-top" else "下", ay))
        else:
            size = TEMPLATE_ITEMS[key][1]
            half = size // 2
            x1, y1 = max(0, ix - half), max(0, iy - half)
            x2, y2 = min(w, x1 + size), min(h, y1 + size)
            crop = self.img[y1:y2, x1:x2]
            os.makedirs(TEMPLATE_DIR, exist_ok=True)
            path = os.path.join(TEMPLATE_DIR, key + ".png")
            import cv2  # 局部导入，避免启动开销

            cv2.imwrite(path, crop[:, :, ::-1])
            self.hint.setText("已保存模板 %s（%d×%d）" % (key, crop.shape[1], crop.shape[0]))

        self._refresh_list()
        self._render()

    # ---------------- 保存 ----------------

    def save(self) -> None:
        self.cfg.save()
        self.log.info("校准已保存")
        self.accept()
