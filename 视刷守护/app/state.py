"""本地状态库：任务点快照与事件记录。

只存在本机 data/state.db，不上报任何内容；只记录状态，不碰学习通里的数据。
"""

from __future__ import annotations

import json
import os
import sqlite3
import threading
import time
from typing import Any, Dict, List, Optional

SCHEMA = """
CREATE TABLE IF NOT EXISTS nodes (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    course_id   TEXT,
    course_name TEXT,
    title       TEXT,
    url         TEXT,
    done        INTEGER DEFAULT 0,
    pend        INTEGER DEFAULT 0,
    missing     INTEGER DEFAULT 0,
    order_no    INTEGER DEFAULT 0,
    first_seen  TEXT,
    updated     TEXT,
    done_at     TEXT DEFAULT '',
    UNIQUE(course_id, title)
);
CREATE INDEX IF NOT EXISTS idx_nodes_course ON nodes(course_id);

CREATE TABLE IF NOT EXISTS events (
    id        INTEGER PRIMARY KEY AUTOINCREMENT,
    time      TEXT,
    action    TEXT,
    name      TEXT,
    note      TEXT
);
CREATE INDEX IF NOT EXISTS idx_events_time ON events(time);

CREATE TABLE IF NOT EXISTS kv (
    key   TEXT PRIMARY KEY,
    value TEXT
);
"""


def _now() -> str:
    return time.strftime("%Y-%m-%d %H:%M:%S")


def _today() -> str:
    return time.strftime("%Y-%m-%d")


class StateStore:
    def __init__(self, path: str) -> None:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        self.path = path
        self.lock = threading.RLock()
        self.conn = sqlite3.connect(path, check_same_thread=False)
        self.conn.row_factory = sqlite3.Row
        with self.lock:
            self.conn.executescript(SCHEMA)
            self._migrate()
            self.conn.commit()

    def _migrate(self) -> None:
        """老库补列：missing 标记最新章节页里已经找不到的任务点。"""
        cols = {row["name"] for row in self.conn.execute("PRAGMA table_info(nodes)")}
        if "missing" not in cols:
            self.conn.execute("ALTER TABLE nodes ADD COLUMN missing INTEGER DEFAULT 0")

    def close(self) -> None:
        with self.lock:
            self.conn.close()

    # ---------- 任务点 ----------

    def upsert_node(self, course_id: str, course_name: str, title: str, url: str,
                    done: bool, pend: int = 0, order_no: int = 0) -> str:
        """写入/更新一个任务点，返回变化：new / done / reopen / progress / none。"""
        now = _now()
        with self.lock:
            row = self.conn.execute(
                "SELECT id, done, pend FROM nodes WHERE course_id=? AND title=?",
                (course_id, title),
            ).fetchone()
            if row is None:
                self.conn.execute(
                    "INSERT INTO nodes (course_id,course_name,title,url,done,pend,order_no,"
                    "first_seen,updated,done_at,missing) VALUES (?,?,?,?,?,?,?,?,?,?,0)",
                    (course_id, course_name, title, url, 1 if done else 0, int(pend or 0),
                     int(order_no), now, now, now if done else ""),
                )
                self.conn.commit()
                return "new"

            was_done = bool(row["done"])
            old_pend = int(row["pend"] or 0)
            change = "none"
            if done and not was_done:
                change = "done"
            elif not done and was_done:
                change = "reopen"
            elif not done and pend and old_pend and pend < old_pend:
                change = "progress"
            self.conn.execute(
                "UPDATE nodes SET course_name=?, url=?, done=?, pend=?, order_no=?, updated=?, missing=0,"
                " done_at=CASE WHEN ? THEN (CASE WHEN done_at<>'' THEN done_at ELSE ? END) ELSE '' END"
                " WHERE id=?",
                (course_name, url, 1 if done else 0, int(pend or 0), int(order_no), now,
                 1 if (done and not was_done) else 0, now, row["id"]),
            )
            self.conn.commit()
            return change

    def mark_missing(self, course_id: str, present_titles: List[str]) -> int:
        """章节页刷新成功后对账：本次没再出现的任务点标成已失效，重新出现的恢复。

        只有整页解析成功（fetch ok）才会调用这里，登录失败/抓取失败不会误标。
        返回本轮新标成失效的数量。
        """
        present = {t for t in present_titles if t}
        now = _now()
        newly = 0
        with self.lock:
            rows = self.conn.execute(
                "SELECT id, title, missing FROM nodes WHERE course_id=?", (course_id,)
            ).fetchall()
            for r in rows:
                if r["title"] in present:
                    if int(r["missing"] or 0):
                        self.conn.execute(
                            "UPDATE nodes SET missing=0, updated=? WHERE id=?", (now, r["id"])
                        )
                elif not int(r["missing"] or 0):
                    self.conn.execute(
                        "UPDATE nodes SET missing=1, updated=? WHERE id=?", (now, r["id"])
                    )
                    newly += 1
            self.conn.commit()
        return newly

    def _node_dict(self, row: sqlite3.Row) -> Dict[str, Any]:
        d = dict(row)
        d["done"] = bool(d["done"])
        d["missing"] = bool(d.get("missing"))
        return d

    def get_node(self, node_id: int) -> Optional[Dict[str, Any]]:
        with self.lock:
            row = self.conn.execute("SELECT * FROM nodes WHERE id=?", (node_id,)).fetchone()
        return self._node_dict(row) if row else None

    def nodes(self, course_id: Optional[str] = None, status: str = "all") -> List[Dict[str, Any]]:
        sql = "SELECT * FROM nodes"
        where: List[str] = []
        args: List[Any] = []
        if course_id:
            where.append("course_id=?")
            args.append(course_id)
        if status == "missing":
            where.append("missing=1")
        else:
            where.append("missing=0")
            if status == "pending":
                where.append("done=0")
            elif status == "done":
                where.append("done=1")
        sql += " WHERE " + " AND ".join(where)
        sql += " ORDER BY course_id, order_no, id"
        with self.lock:
            rows = self.conn.execute(sql, args).fetchall()
        return [self._node_dict(r) for r in rows]

    def pending_nodes(self) -> List[Dict[str, Any]]:
        return self.nodes(status="pending")

    def counts(self) -> Dict[str, int]:
        with self.lock:
            row = self.conn.execute(
                "SELECT COUNT(*) AS total,"
                " SUM(CASE WHEN done=1 THEN 1 ELSE 0 END) AS done,"
                " SUM(CASE WHEN done=0 THEN 1 ELSE 0 END) AS pending,"
                " COUNT(DISTINCT course_id) AS courses,"
                " SUM(CASE WHEN done=1 AND substr(done_at,1,10)=? THEN 1 ELSE 0 END) AS today_done"
                " FROM nodes WHERE missing=0",
                (_today(),),
            ).fetchone()
            miss = self.conn.execute("SELECT COUNT(*) AS n FROM nodes WHERE missing=1").fetchone()
        return {
            "total": int(row["total"] or 0),
            "done": int(row["done"] or 0),
            "pending": int(row["pending"] or 0),
            "courses": int(row["courses"] or 0),
            "todayDone": int(row["today_done"] or 0),
            "missing": int(miss["n"] or 0),
        }

    def course_counts(self) -> Dict[str, Dict[str, int]]:
        """按课程聚合任务点数（一条 SQL，供课程列表用，不含已失效节点）。"""
        with self.lock:
            rows = self.conn.execute(
                "SELECT course_id, COUNT(*) AS total,"
                " SUM(CASE WHEN done=1 THEN 1 ELSE 0 END) AS done"
                " FROM nodes WHERE missing=0 GROUP BY course_id"
            ).fetchall()
        return {
            r["course_id"]: {"total": int(r["total"] or 0), "done": int(r["done"] or 0)}
            for r in rows
        }

    def prune_course(self, course_id: str) -> None:
        with self.lock:
            self.conn.execute("DELETE FROM nodes WHERE course_id=?", (course_id,))
            self.conn.commit()

    # ---------- 连播会话（重启后恢复） ----------

    def save_session(self, data: Dict[str, Any]) -> None:
        with self.lock:
            self.conn.execute(
                "INSERT OR REPLACE INTO kv (key, value) VALUES ('session', ?)",
                (json.dumps(data, ensure_ascii=False),),
            )
            self.conn.commit()

    def load_session(self) -> Optional[Dict[str, Any]]:
        with self.lock:
            row = self.conn.execute("SELECT value FROM kv WHERE key='session'").fetchone()
        if not row:
            return None
        try:
            data = json.loads(row["value"])
        except (TypeError, ValueError):
            return None
        return data if isinstance(data, dict) else None

    # ---------- 事件 ----------

    def add_event(self, action: str, name: str = "", note: str = "") -> None:
        with self.lock:
            self.conn.execute(
                "INSERT INTO events (time, action, name, note) VALUES (?,?,?,?)",
                (_now(), action, name, note),
            )
            self.conn.commit()

    def events(self, limit: int = 200) -> List[Dict[str, Any]]:
        with self.lock:
            rows = self.conn.execute(
                "SELECT * FROM events ORDER BY id DESC LIMIT ?", (limit,)
            ).fetchall()
        return [dict(r) for r in rows]
