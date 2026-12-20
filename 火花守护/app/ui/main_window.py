"""主界面。"""

from __future__ import annotations

import copy
import time
from html import escape

from PyQt5.QtCore import Qt, QThread, QTimer, QUrl, pyqtSignal
from PyQt5.QtGui import QDesktopServices, QFont
from PyQt5.QtWidgets import (
    QAbstractItemView,
    QCheckBox,
    QComboBox,
    QDoubleSpinBox,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QSpinBox,
    QTableWidget,
    QTableWidgetItem,
    QTabWidget,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from .. import state as st
from .. import winapi
from ..config import Config, Target, merge_for_save
from ..douyin import DouyinDriver, DriverError
from ..runner import Runner
from ..version import APP_NAME, PLATFORM, TARGET_APP, VERSION
from .calibrate_dialog import CalibrateDialog

KIND_LABELS = {"friend": "好友", "group": "群聊"}
METHOD_LABELS = {"emoji": "续火花表情", "text": "文字消息"}


class RunWorker(QThread):
    event = pyqtSignal(str, object)
    finished_result = pyqtSignal(object)

    def __init__(self, runner: Runner, dry_run: bool, limit=None) -> None:
        super().__init__()
        self.runner = runner
        self.dry_run = dry_run
        self.limit = limit

    def run(self) -> None:
        try:
            result = self.runner.run_round(
                dry_run=self.dry_run,
                on_event=lambda k, p: self.event.emit(k, p),
                limit=self.limit,
            )
        except Exception as exc:  # noqa: BLE001
            result = {"ok": False, "stopped": "异常：%s" % exc}
        self.finished_result.emit(result)


class MainWindow(QMainWindow):
    def __init__(self, cfg: Config, store: st.StateStore, log, web_url: str = None) -> None:
        super().__init__()
        self.cfg = cfg
        self.store = store
        self.log = log
        self.web_url = web_url
        self.runner = Runner(cfg, store, log)
        self.worker = None
        self._building = False
        self._loaded_times_text = ", ".join(cfg.schedule.times)
        self._loaded_names = {t.name for t in cfg.targets}

        self.setWindowTitle("%s v%s — 抖音续火花本地工具（非官方）" % (APP_NAME, VERSION))
        self.resize(1180, 820)

        log.bind(self._on_log)

        central = QWidget()
        self.setCentralWidget(central)
        root = QVBoxLayout(central)

        root.addLayout(self._build_header())
        root.addWidget(self._build_tabs(), 1)

        self._load_log_history()
        self.statusBar().showMessage("就绪")

        self.timer = QTimer(self)
        self.timer.timeout.connect(self._tick)
        self.timer.start(20000)

        self.ui_timer = QTimer(self)
        self.ui_timer.timeout.connect(self.refresh_status)
        self.ui_timer.start(5000)

        self.refresh_status()
        self.reload_targets()

    # ---------------- 头部 ----------------

    def _build_header(self):
        row = QHBoxLayout()
        title = QLabel("%s v%s" % (APP_NAME, VERSION))
        f = QFont()
        f.setPointSize(15)
        f.setBold(True)
        title.setFont(f)
        row.addWidget(title)

        sub = QLabel("非官方 · 界面自动化 · %s · %s" % (PLATFORM, TARGET_APP))
        sub.setStyleSheet("color:#7c879f;")
        row.addWidget(sub)
        row.addStretch(1)

        self.lbl_admin = QLabel()
        self.lbl_window = QLabel()
        for w in (self.lbl_admin, self.lbl_window):
            w.setStyleSheet("padding:3px 10px;border-radius:9px;background:#1b2440;")
            row.addWidget(w)

        btn_cal = QPushButton("校准界面")
        btn_cal.clicked.connect(self.open_calibrate)
        row.addWidget(btn_cal)

        if self.web_url:
            btn_web = QPushButton("网页版")
            btn_web.setToolTip(self.web_url)
            btn_web.clicked.connect(lambda: QDesktopServices.openUrl(QUrl(self.web_url)))
            row.addWidget(btn_web)

        btn_save = QPushButton("保存配置")
        btn_save.clicked.connect(self.save_config)
        row.addWidget(btn_save)
        return row

    # ---------------- Tabs ----------------

    def _build_tabs(self) -> QTabWidget:
        tabs = QTabWidget()
        tabs.addTab(self._build_run_tab(), "运行")
        tabs.addTab(self._build_target_tab(), "名单")
        tabs.addTab(self._build_schedule_tab(), "调度与安全")
        tabs.addTab(self._build_log_tab(), "日志")
        return tabs

    def _build_run_tab(self) -> QWidget:
        w = QWidget()
        lay = QVBoxLayout(w)

        cards = QHBoxLayout()
        self.card_pending = self._card("待发", "0", "#f5c451")
        self.card_sent = self._card("我方已发", "0", "#3ddc97")
        self.card_unverified = self._card("待核对", "0", "#ff8f6b")
        for c in (self.card_pending, self.card_sent, self.card_unverified):
            cards.addWidget(c)
        lay.addLayout(cards)

        row = QHBoxLayout()
        self.btn_run = QPushButton("立即执行一轮")
        self.btn_run.setMinimumHeight(40)
        self.btn_run.clicked.connect(lambda: self.start_run(False))
        self.btn_dry = QPushButton("演练（不发送）")
        self.btn_dry.setMinimumHeight(40)
        self.btn_dry.clicked.connect(lambda: self.start_run(True))
        self.btn_stop = QPushButton("停止")
        self.btn_stop.setMinimumHeight(40)
        self.btn_stop.setEnabled(False)
        self.btn_stop.clicked.connect(self.stop_run)
        row.addWidget(self.btn_run)
        row.addWidget(self.btn_dry)
        row.addWidget(self.btn_stop)
        lay.addLayout(row)

        self.lbl_progress = QLabel("尚未执行")
        self.lbl_progress.setStyleSheet("color:#8b97b4;")
        lay.addWidget(self.lbl_progress)

        self.tbl_today = QTableWidget(0, 4)
        self.tbl_today.setHorizontalHeaderLabels(["目标", "方式", "今日状态", "备注"])
        self.tbl_today.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.tbl_today.setEditTriggers(QAbstractItemView.NoEditTriggers)
        lay.addWidget(self.tbl_today, 1)

        note = QLabel(
            "口径说明：这里的状态全部指「我方」是否已把消息发出去；确认出现新气泡即记为「我方已发」，"
            "不要求对方回复，也不会因为对方没回或火花没亮而重发。"
        )
        note.setWordWrap(True)
        note.setStyleSheet("color:#7c879f;")
        lay.addWidget(note)
        return w

    def _card(self, title: str, value: str, color: str) -> QGroupBox:
        box = QGroupBox(title)
        lay = QVBoxLayout(box)
        lbl = QLabel(value)
        f = QFont()
        f.setPointSize(22)
        f.setBold(True)
        lbl.setFont(f)
        lbl.setStyleSheet("color:%s;" % color)
        lbl.setAlignment(Qt.AlignCenter)
        lay.addWidget(lbl)
        box._value = lbl  # type: ignore[attr-defined]
        return box

    def _build_target_tab(self) -> QWidget:
        w = QWidget()
        lay = QVBoxLayout(w)

        row = QHBoxLayout()
        btn_add = QPushButton("添加一行")
        btn_add.clicked.connect(self.add_target_row)
        btn_del = QPushButton("删除选中")
        btn_del.clicked.connect(self.remove_target_rows)
        btn_scan = QPushButton("扫描私信列表")
        btn_scan.clicked.connect(self.scan_list)
        for b in (btn_add, btn_del, btn_scan):
            row.addWidget(b)
        row.addStretch(1)
        lay.addLayout(row)

        self.tbl_targets = QTableWidget(0, 6)
        self.tbl_targets.setHorizontalHeaderLabels(["启用", "名称", "类型", "方式", "文字内容", "今日状态"])
        self.tbl_targets.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.tbl_targets.verticalHeader().setVisible(False)
        lay.addWidget(self.tbl_targets, 1)
        return w

    def _build_schedule_tab(self) -> QWidget:
        w = QWidget()
        lay = QVBoxLayout(w)

        box = QGroupBox("每日定时")
        form = QFormLayout(box)
        self.chk_schedule = QCheckBox("启用每日自动执行")
        self.chk_schedule.setChecked(self.cfg.schedule.enabled)
        form.addRow(self.chk_schedule)

        self.ed_times = QLineEdit(", ".join(self.cfg.schedule.times))
        self.ed_times.setPlaceholderText("例如 09:30, 20:30")
        form.addRow("执行时间点（逗号分隔）", self.ed_times)

        self.sp_max = QSpinBox()
        self.sp_max.setRange(1, 200)
        self.sp_max.setValue(self.cfg.schedule.max_per_round)
        form.addRow("每轮最多处理", self.sp_max)

        delay_row = QHBoxLayout()
        self.sp_delay_min = QDoubleSpinBox()
        self.sp_delay_min.setRange(0.5, 120)
        self.sp_delay_min.setValue(float(self.cfg.schedule.random_delay[0]))
        self.sp_delay_max = QDoubleSpinBox()
        self.sp_delay_max.setRange(0.5, 300)
        self.sp_delay_max.setValue(float(self.cfg.schedule.random_delay[1]))
        delay_row.addWidget(QLabel("最小"))
        delay_row.addWidget(self.sp_delay_min)
        delay_row.addWidget(QLabel("最大（秒）"))
        delay_row.addWidget(self.sp_delay_max)
        delay_row.addStretch(1)
        form.addRow("目标间随机延迟", delay_row)
        lay.addWidget(box)

        box2 = QGroupBox("安全与行为")
        form2 = QFormLayout(box2)
        self.chk_current = QCheckBox("只对当前打开的会话发送（不需要校准会话列表）")
        self.chk_current.setChecked(self.cfg.behavior.only_current_chat)
        form2.addRow(self.chk_current)

        self.sp_fail = QSpinBox()
        self.sp_fail.setRange(1, 20)
        self.sp_fail.setValue(self.cfg.safety.consecutive_fail_stop)
        form2.addRow("连续失败几次熔断", self.sp_fail)

        self.sp_verify = QDoubleSpinBox()
        self.sp_verify.setRange(2.0, 60.0)
        self.sp_verify.setValue(self.cfg.behavior.verify_timeout)
        form2.addRow("发送后确认气泡超时（秒）", self.sp_verify)

        self.sp_diff = QDoubleSpinBox()
        self.sp_diff.setDecimals(4)
        self.sp_diff.setSingleStep(0.002)
        self.sp_diff.setRange(0.0005, 0.2)
        self.sp_diff.setValue(self.cfg.behavior.diff_threshold)
        form2.addRow("新气泡判定阈值（像素差异比）", self.sp_diff)
        lay.addWidget(box2)

        tip = QLabel(
            "建议：低频使用（每天 1 次即可），不要把延迟调到 1 秒以内，"
            "列表里只放真正的互关好友/群聊。"
        )
        tip.setWordWrap(True)
        tip.setStyleSheet("color:#7c879f;")
        lay.addWidget(tip)
        lay.addStretch(1)
        return w

    def _build_log_tab(self) -> QWidget:
        w = QWidget()
        lay = QVBoxLayout(w)
        self.txt_log = QTextEdit()
        self.txt_log.setReadOnly(True)
        self.txt_log.setFont(QFont("Cascadia Mono", 9))
        self.txt_log.document().setMaximumBlockCount(3000)
        lay.addWidget(self.txt_log, 1)

        row = QHBoxLayout()
        self.lbl_log_hint = QLabel("已加载最近 200 行历史")
        self.lbl_log_hint.setStyleSheet("color:#8a847c;")
        row.addWidget(self.lbl_log_hint)
        row.addStretch(1)
        btn_clear = QPushButton("清空")
        btn_clear.clicked.connect(self.txt_log.clear)
        row.addWidget(btn_clear)
        lay.addLayout(row)
        return w

    # ---------------- 日志 / 状态 ----------------

    LOG_COLORS = {"信息": "#3a3a3a", "警告": "#b45309", "错误": "#c0392b", "调试": "#6b7280"}
    LOG_TIME_COLOR = "#9aa3af"

    def _append_log(self, level: str, text: str, stamp: str = "") -> None:
        if not hasattr(self, "txt_log"):
            return
        color = self.LOG_COLORS.get(level, "#3a3a3a")
        body = escape(text)
        if stamp:
            html = ('<span style="color:%s">%s</span>&nbsp;&nbsp;'
                    '<span style="color:%s">[%s]</span> %s'
                    % (self.LOG_TIME_COLOR, escape(stamp), color, escape(level), body))
        else:
            html = '<span style="color:%s">[%s]</span> %s' % (color, escape(level), body)
        self.txt_log.append(html)

    def _load_log_history(self) -> None:
        """启动时把最近 200 行历史日志读进「日志」页，并按级别着色。"""
        rows = self.log.recent_lines(200)
        if not rows:
            self.lbl_log_hint.setText("暂无历史日志")
            return
        for level, stamp, text in rows:
            self._append_log(level, text, stamp)
        self.lbl_log_hint.setText("已加载最近 %d 行历史（含本次启动）" % len(rows))

    def _on_log(self, line: str) -> None:
        # LogBus 传来的格式是「[信息] 正文」
        level, text = "信息", line
        if line.startswith("[") and "]" in line:
            level, text = line[1:].split("]", 1)
            text = text.strip()
        self._append_log(level.strip(), text)

    def refresh_status(self) -> None:
        admin = winapi.is_admin()
        self.lbl_admin.setText("管理员：%s" % ("是" if admin else "否（必须提权）"))
        self.lbl_admin.setStyleSheet(
            "padding:3px 10px;border-radius:9px;background:%s;"
            % ("#14352a" if admin else "#3a1c22")
        )
        hwnd = winapi.find_window(self.cfg.window.class_name, self.cfg.window.title)
        self.lbl_window.setText("抖音窗口：%s" % ("已找到" if hwnd else "未找到"))
        self.lbl_window.setStyleSheet(
            "padding:3px 10px;border-radius:9px;background:%s;"
            % ("#14352a" if hwnd else "#2b2f45")
        )

        counts = self.store.counts()
        rows = self.store.rows()
        done = counts.get(st.SENT, 0) + counts.get(st.UNVERIFIED, 0) + counts.get(st.FAILED, 0)
        pending = len([t for t in self.cfg.targets if t.enabled]) - done
        self.card_pending._value.setText(str(max(pending, 0)))  # type: ignore[attr-defined]
        self.card_sent._value.setText(str(counts.get(st.SENT, 0)))  # type: ignore[attr-defined]
        self.card_unverified._value.setText(
            str(counts.get(st.UNVERIFIED, 0) + counts.get(st.FAILED, 0))
        )  # type: ignore[attr-defined]

        by_name = {r.target: r for r in rows}
        self.tbl_today.setRowCount(len(self.cfg.targets))
        for i, t in enumerate(self.cfg.targets):
            row = by_name.get(t.name)
            self.tbl_today.setItem(i, 0, QTableWidgetItem(t.name))
            self.tbl_today.setItem(i, 1, QTableWidgetItem(METHOD_LABELS.get(t.method, t.method)))
            self.tbl_today.setItem(i, 2, QTableWidgetItem(row.label if row else "待发"))
            self.tbl_today.setItem(i, 3, QTableWidgetItem(row.note if row else ""))

    # ---------------- 名单 ----------------

    def reload_targets(self) -> None:
        self._building = True
        self.tbl_targets.setRowCount(0)
        for t in self.cfg.targets:
            self.add_target_row(t)
        self._building = False

    def add_target_row(self, target=None) -> None:
        t = target or Target(name="", kind="friend", method="emoji", text="续火花～")
        r = self.tbl_targets.rowCount()
        self.tbl_targets.insertRow(r)

        chk = QCheckBox()
        chk.setChecked(bool(getattr(t, "enabled", True)))
        chk.setStyleSheet("margin-left:12px;")
        self.tbl_targets.setCellWidget(r, 0, chk)

        self.tbl_targets.setItem(r, 1, QTableWidgetItem(t.name))

        cb_kind = QComboBox()
        cb_kind.addItems(list(KIND_LABELS.values()))
        cb_kind.setCurrentIndex(list(KIND_LABELS.keys()).index(t.kind)
                                if t.kind in KIND_LABELS else 0)
        self.tbl_targets.setCellWidget(r, 2, cb_kind)

        cb_method = QComboBox()
        cb_method.addItems(list(METHOD_LABELS.values()))
        cb_method.setCurrentIndex(list(METHOD_LABELS.keys()).index(t.method)
                                  if t.method in METHOD_LABELS else 0)
        self.tbl_targets.setCellWidget(r, 3, cb_method)

        self.tbl_targets.setItem(r, 4, QTableWidgetItem(t.text))

        row = self.store.get(t.name) if t.name else None
        status_item = QTableWidgetItem(row.label if row else "待发")
        status_item.setFlags(status_item.flags() & ~Qt.ItemIsEditable)
        self.tbl_targets.setItem(r, 5, status_item)

    def remove_target_rows(self) -> None:
        rows = sorted({i.row() for i in self.tbl_targets.selectedIndexes()}, reverse=True)
        for r in rows:
            self.tbl_targets.removeRow(r)

    def sync_from_table(self) -> None:
        targets = []
        kind_keys = list(KIND_LABELS.keys())
        method_keys = list(METHOD_LABELS.keys())
        for r in range(self.tbl_targets.rowCount()):
            name_item = self.tbl_targets.item(r, 1)
            name = (name_item.text() if name_item else "").strip()
            if not name:
                continue
            chk = self.tbl_targets.cellWidget(r, 0)
            cb_kind = self.tbl_targets.cellWidget(r, 2)
            cb_method = self.tbl_targets.cellWidget(r, 3)
            text_item = self.tbl_targets.item(r, 4)
            targets.append(
                Target(
                    name=name,
                    kind=kind_keys[cb_kind.currentIndex()] if cb_kind else "friend",
                    method=method_keys[cb_method.currentIndex()] if cb_method else "emoji",
                    text=(text_item.text() if text_item else "").strip() or "续火花～",
                    enabled=bool(chk.isChecked()) if chk else True,
                )
            )
        self.cfg.targets = targets

    def save_config(self) -> None:
        self.sync_from_table()

        # 先在内存副本上套用界面上的值，再和磁盘上的最新配置合并
        ui = copy.deepcopy(self.cfg)
        ui.schedule.enabled = self.chk_schedule.isChecked()
        ui.schedule.times = [s.strip() for s in self.ed_times.text().split(",") if s.strip()]
        ui.schedule.max_per_round = self.sp_max.value()
        lo = min(self.sp_delay_min.value(), self.sp_delay_max.value())
        hi = max(self.sp_delay_min.value(), self.sp_delay_max.value())
        ui.schedule.random_delay = [lo, hi]
        ui.behavior.only_current_chat = self.chk_current.isChecked()
        ui.safety.consecutive_fail_stop = self.sp_fail.value()
        ui.behavior.verify_timeout = self.sp_verify.value()
        ui.behavior.diff_threshold = self.sp_diff.value()

        times_dirty = self.ed_times.text().strip() != self._loaded_times_text
        merged = merge_for_save(
            Config.load(), ui, times_dirty=times_dirty, loaded_names=self._loaded_names
        )
        self.cfg = merged
        self.runner.cfg = merged
        merged.save()
        self._loaded_times_text = ", ".join(merged.schedule.times)
        self._loaded_names = {t.name for t in merged.targets}

        self.log.info("配置已保存（%d 个目标）" % len(self.cfg.targets))
        self.refresh_status()

    # ---------------- 运行 ----------------

    def start_run(self, dry_run: bool) -> None:
        if self.worker and self.worker.isRunning():
            return
        self.sync_from_table()
        self.cfg.save()
        if not self.cfg.targets:
            QMessageBox.information(self, "名单为空", "请先在「名单」页添加至少一个目标。")
            return
        if dry_run:
            resp = QMessageBox.question(
                self, "演练确认",
                "演练会对每个目标走一遍「切换会话」流程，但不会发送任何消息。继续？",
            )
            if resp != QMessageBox.Yes:
                return
        self.btn_run.setEnabled(False)
        self.btn_dry.setEnabled(False)
        self.btn_stop.setEnabled(True)
        self.lbl_progress.setText("执行中…")
        self.log.info("开始%s" % ("演练" if dry_run else "执行"))

        self.worker = RunWorker(self.runner, dry_run)
        self.worker.event.connect(self._on_event)
        self.worker.finished_result.connect(self._on_finished)
        self.worker.start()

    def stop_run(self) -> None:
        self.runner.abort()
        self.log.warn("已请求停止，本轮在当前目标结束后退出")

    def _on_event(self, kind: str, payload) -> None:
        payload = payload or {}
        if kind == "target_start":
            self.lbl_progress.setText(
                "正在处理 %s（%s/%s）" % (payload.get("name"), payload.get("index"),
                                       payload.get("total"))
            )
        elif kind == "target_done":
            self.lbl_progress.setText("%s → %s" % (payload.get("name"), payload.get("status")))
        elif kind == "stop":
            self.lbl_progress.setText("已停止：%s" % payload.get("reason"))
        elif kind == "error":
            self.lbl_progress.setText("错误：%s" % payload.get("message"))

    def _on_finished(self, result) -> None:
        self.btn_run.setEnabled(True)
        self.btn_dry.setEnabled(True)
        self.btn_stop.setEnabled(False)
        r = result or {}
        self.lbl_progress.setText(
            "完成：已发 %s / 待核对 %s / 失败 %s / 跳过 %s%s"
            % (r.get("sent", 0), r.get("unverified", 0), r.get("failed", 0),
               r.get("skipped", 0), ("（%s）" % r["stopped"]) if r.get("stopped") else "")
        )
        self.refresh_status()

    def _tick(self) -> None:
        if self.worker and self.worker.isRunning():
            return
        if self.runner.due_now():
            self.log.info("到达定时点，自动开始执行")
            self.start_run(False)

    # ---------------- 校准 / 扫描 ----------------

    def open_calibrate(self) -> None:
        dlg = CalibrateDialog(self.cfg, self.log, self)
        if dlg.exec_():
            self.log.info("校准完成")
        self.refresh_status()

    def scan_list(self) -> None:
        self.sync_from_table()
        driver = DouyinDriver(self.cfg, self.log)
        try:
            driver.ensure_ready()
            names = driver.scan_candidates()
        except DriverError as exc:
            QMessageBox.warning(self, "扫描失败", str(exc))
            return
        existing = {t.name for t in self.cfg.targets}
        added = 0
        for name in names:
            if name in existing:
                continue
            self.add_target_row(Target(name=name, kind="friend", method="emoji"))
            existing.add(name)
            added += 1
        self.log.info("扫描到 %d 条文本，新增 %d 个候选" % (len(names), added))
        QMessageBox.information(self, "扫描完成",
                                "扫描到 %d 条文本，新增 %d 个候选。\n请在名单里删掉不需要的。" % (
                                    len(names), added))
