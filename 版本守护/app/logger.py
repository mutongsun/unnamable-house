"""日志：同时写文件 + 推给界面，与姊妹工具保持一致的用法。"""

from __future__ import annotations

import logging
import os
import re
from logging.handlers import RotatingFileHandler
from typing import Callable, List, Tuple

LEVEL_LABELS = {"INFO": "信息", "WARNING": "警告", "ERROR": "错误", "DEBUG": "调试", "CRITICAL": "错误"}
_LINE_RE = re.compile(r"^(\d{4}-\d{2}-\d{2}) (\d{2}:\d{2}:\d{2}),\d+ \| (\w+)\s*\| (.*)$")


class LogBus:
    def __init__(self, log_dir: str) -> None:
        os.makedirs(log_dir, exist_ok=True)
        self.log_dir = log_dir
        self.log_path = os.path.join(log_dir, "versionguard.log")
        self.logger = logging.getLogger("versionguard")
        self.logger.setLevel(logging.INFO)
        self.logger.propagate = False
        if not self.logger.handlers:
            handler = RotatingFileHandler(
                self.log_path, maxBytes=2 * 1024 * 1024, backupCount=5, encoding="utf-8"
            )
            handler.setFormatter(logging.Formatter("%(asctime)s | %(levelname)-5s | %(message)s"))
            self.logger.addHandler(handler)
        self._listeners: List[Callable[[str], None]] = []

    # ---------- 读 ----------

    def recent_lines(self, limit: int = 200) -> List[Tuple[str, str, str]]:
        if not os.path.exists(self.log_path):
            return []
        try:
            with open(self.log_path, "r", encoding="utf-8", errors="replace") as f:
                rows = f.readlines()[-limit:]
        except OSError:
            return []
        out: List[Tuple[str, str, str]] = []
        for raw in rows:
            line = raw.rstrip("\r\n")
            if not line.strip():
                continue
            m = _LINE_RE.match(line)
            if m:
                level = LEVEL_LABELS.get(m.group(3), m.group(3))
                stamp = "%s %s" % (m.group(1)[5:], m.group(2))
                out.append((level, stamp, m.group(4)))
            else:
                out.append(("信息", "", line))
        return out

    # ---------- 写 ----------

    def bind(self, fn: Callable[[str], None]) -> None:
        self._listeners.append(fn)

    def _emit(self, level: str, msg: str) -> None:
        line = "[%s] %s" % (level, msg)
        for fn in list(self._listeners):
            try:
                fn(line)
            except Exception:  # noqa: BLE001
                pass

    def info(self, msg: str) -> None:
        self.logger.info(msg)
        self._emit("信息", msg)

    def warn(self, msg: str) -> None:
        self.logger.warning(msg)
        self._emit("警告", msg)

    def error(self, msg: str) -> None:
        self.logger.error(msg)
        self._emit("错误", msg)
