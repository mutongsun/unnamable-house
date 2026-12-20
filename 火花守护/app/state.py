"""每日发送状态机。

状态口径（全部指「我方」这一侧）：
- PENDING    待发      今天我方还没发
- SENT       我方已发   已确认出现新气泡
- UNVERIFIED 待核对    点了发送但没能确认气泡，不再自动重发
- FAILED     待核对    发送动作本身失败（找不到会话/窗口异常），同样不自动重发

核心规则：同一天对同一目标最多自动尝试一次。只要留下了记录，
无论 SENT / UNVERIFIED / FAILED 都不会被自动重复发送。
"""

from __future__ import annotations

import datetime as _dt
import os
import sqlite3
from dataclasses import dataclass
from typing import Dict, List, Optional

PENDING = "PENDING"
SENT = "SENT"
UNVERIFIED = "UNVERIFIED"
FAILED = "FAILED"

STATUS_LABELS = {
    PENDING: "待发",
    SENT: "我方已发",
    UNVERIFIED: "待核对",
    FAILED: "待核对",
}

AUTO_SEND_STATUSES = {PENDING}


@dataclass
class DayRow:
    day: str
    target: str
    status: str
    method: str = ""
    sent_at: str = ""
    attempts: int = 0
    note: str = ""

    @property
    def label(self) -> str:
        return STATUS_LABELS.get(self.status, self.status)


def today_str() -> str:
    return _dt.date.today().strftime("%Y-%m-%d")


def now_str() -> str:
    return _dt.datetime.now().strftime("%Y-%m-%d %H:%M:%S")


class StateStore:
    def __init__(self, path: str) -> None:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        self.path = path
        self._conn = sqlite3.connect(path, check_same_thread=False, timeout=10)
        self._conn.execute(
            """
            CREATE TABLE IF NOT EXISTS daily_state (
                day      TEXT NOT NULL,
                target   TEXT NOT NULL,
                status   TEXT NOT NULL,
                method   TEXT DEFAULT '',
                sent_at  TEXT DEFAULT '',
                attempts INTEGER DEFAULT 0,
                note     TEXT DEFAULT '',
                PRIMARY KEY (day, target)
            )
            """
        )
        self._conn.execute(
            """
            CREATE TABLE IF NOT EXISTS run_log (
                id     INTEGER PRIMARY KEY AUTOINCREMENT,
                ts     TEXT NOT NULL,
                method TEXT DEFAULT '',
                object TEXT DEFAULT '',
                result TEXT DEFAULT '',
                note   TEXT DEFAULT ''
            )
            """
        )
        self._conn.commit()

    # ---------- 读 ----------

    def get(self, target: str, day: Optional[str] = None) -> Optional[DayRow]:
        day = day or today_str()
        cur = self._conn.execute(
            "SELECT day, target, status, method, sent_at, attempts, note "
            "FROM daily_state WHERE day=? AND target=?",
            (day, target),
        )
        row = cur.fetchone()
        return DayRow(*row) if row else None

    def rows(self, day: Optional[str] = None) -> List[DayRow]:
        day = day or today_str()
        cur = self._conn.execute(
            "SELECT day, target, status, method, sent_at, attempts, note "
            "FROM daily_state WHERE day=? ORDER BY sent_at",
            (day,),
        )
        return [DayRow(*r) for r in cur.fetchall()]

    def counts(self, day: Optional[str] = None) -> Dict[str, int]:
        out = {PENDING: 0, SENT: 0, UNVERIFIED: 0, FAILED: 0}
        for row in self.rows(day):
            out[row.status] = out.get(row.status, 0) + 1
        return out

    def can_auto_send(self, target: str, day: Optional[str] = None) -> bool:
        row = self.get(target, day)
        return row is None or row.status in AUTO_SEND_STATUSES

    # ---------- 写 ----------

    def set_status(
        self,
        target: str,
        status: str,
        method: str = "",
        note: str = "",
        day: Optional[str] = None,
    ) -> DayRow:
        day = day or today_str()
        prev = self.get(target, day)
        attempts = (prev.attempts if prev else 0) + 1 if status != PENDING else (prev.attempts if prev else 0)
        sent_at = now_str() if status in (SENT, UNVERIFIED, FAILED) else (prev.sent_at if prev else "")
        method = method or (prev.method if prev else "")
        self._conn.execute(
            "INSERT INTO daily_state(day,target,status,method,sent_at,attempts,note) "
            "VALUES(?,?,?,?,?,?,?) ON CONFLICT(day,target) DO UPDATE SET "
            "status=excluded.status, method=excluded.method, sent_at=excluded.sent_at, "
            "attempts=excluded.attempts, note=excluded.note",
            (day, target, status, method, sent_at, attempts, note),
        )
        self._conn.commit()
        return DayRow(day, target, status, method, sent_at, attempts, note)

    def reset_day(self, day: Optional[str] = None) -> None:
        day = day or today_str()
        self._conn.execute("DELETE FROM daily_state WHERE day=?", (day,))
        self._conn.commit()

    # ---------- 运行记录 ----------

    def add_run(self, method: str, object_: str, result: str, note: str) -> None:
        self._conn.execute(
            "INSERT INTO run_log(ts, method, object, result, note) VALUES(?,?,?,?,?)",
            (now_str(), method, object_, result, note),
        )
        self._conn.commit()

    def logs(self, limit: int = 200) -> List[Dict[str, str]]:
        cur = self._conn.execute(
            "SELECT id, ts, method, object, result, note FROM run_log ORDER BY id DESC LIMIT ?",
            (int(limit),),
        )
        out = []
        for rid, ts, method, obj, result, note in cur.fetchall():
            out.append(
                {
                    "id": "l%d" % rid,
                    "time": (ts or "")[5:19],
                    "method": method or "",
                    "object": obj or "—",
                    "result": result or "",
                    "note": note or "",
                }
            )
        return out

    def close(self) -> None:
        try:
            self._conn.close()
        except Exception:  # noqa: BLE001
            pass
