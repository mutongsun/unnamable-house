"""本地状态库：已归档文件（哈希去重）、通知、运行事件。

只存在本机 data/state.db，不上报任何内容。
"""

from __future__ import annotations

import os
import sqlite3
import threading
import time
from typing import Any, Dict, List, Optional

SCHEMA = """
CREATE TABLE IF NOT EXISTS files (
    id        INTEGER PRIMARY KEY AUTOINCREMENT,
    sha       TEXT UNIQUE,
    path      TEXT,
    name      TEXT,
    size      INTEGER,
    mtime     REAL,
    course    TEXT,
    kind      TEXT,
    source_id TEXT,
    archived  TEXT,
    created   TEXT
);
CREATE INDEX IF NOT EXISTS idx_files_path ON files(path);

CREATE TABLE IF NOT EXISTS seen_paths (
    path       TEXT PRIMARY KEY,
    size       INTEGER,
    mtime      REAL,
    sha        TEXT,
    updated    TEXT
);

CREATE TABLE IF NOT EXISTS notices (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    url        TEXT UNIQUE,
    title      TEXT,
    course     TEXT,
    source_id  TEXT,
    published  TEXT,
    first_seen TEXT,
    acked      INTEGER DEFAULT 0
);

CREATE TABLE IF NOT EXISTS events (
    id        INTEGER PRIMARY KEY AUTOINCREMENT,
    time      TEXT,
    course    TEXT,
    name      TEXT,
    kind      TEXT,
    action    TEXT,
    note      TEXT,
    source_id TEXT
);
CREATE INDEX IF NOT EXISTS idx_events_time ON events(time);

CREATE TABLE IF NOT EXISTS tasks (
    id        INTEGER PRIMARY KEY AUTOINCREMENT,
    source_id TEXT,
    course    TEXT,
    title     TEXT,
    url       TEXT,
    done      INTEGER DEFAULT 0,
    pend      INTEGER DEFAULT 0,
    first_seen TEXT,
    updated   TEXT,
    UNIQUE(source_id, title)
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
        """老库补列/补表：pend 记录还剩几个待完成任务点；seen_paths 记录处理过的源文件路径。"""
        cols = {row["name"] for row in self.conn.execute("PRAGMA table_info(tasks)")}
        if "pend" not in cols:
            self.conn.execute("ALTER TABLE tasks ADD COLUMN pend INTEGER DEFAULT 0")
        # 老库把已归档文件的源路径回填进 seen_paths；重复文件路径当年没存下，下一轮会补上
        self.conn.execute(
            "INSERT OR IGNORE INTO seen_paths (path, size, mtime, sha, updated)"
            " SELECT path, size, mtime, sha, created FROM files"
            " WHERE path IS NOT NULL AND path <> ''"
        )

    # ---------- 文件 ----------

    def seen(self, path: str, size: int, mtime: float) -> bool:
        """同一路径、大小、修改时间都相同就当作处理过，避免反复算哈希。"""
        with self.lock:
            row = self.conn.execute(
                "SELECT 1 FROM seen_paths WHERE path=? AND size=? AND mtime=?", (path, size, mtime)
            ).fetchone()
        return row is not None

    def mark_seen(self, path: str, size: int, mtime: float, sha: str = "") -> None:
        """记下这个源文件已经处理过（归档、重复跳过都算），下一轮直接跳过不再算哈希。"""
        with self.lock:
            self.conn.execute(
                "INSERT OR REPLACE INTO seen_paths (path, size, mtime, sha, updated) VALUES (?,?,?,?,?)",
                (path, size, mtime, sha, _now()),
            )
            self.conn.commit()

    def has_sha(self, sha: str) -> bool:
        with self.lock:
            row = self.conn.execute("SELECT id FROM files WHERE sha=?", (sha,)).fetchone()
        return row is not None

    def add_file(
        self, sha: str, path: str, name: str, size: int, mtime: float,
        course: str, kind: str, source_id: str, archived: str,
    ) -> None:
        with self.lock:
            self.conn.execute(
                "INSERT OR IGNORE INTO files (sha,path,name,size,mtime,course,kind,source_id,archived,created)"
                " VALUES (?,?,?,?,?,?,?,?,?,?)",
                (sha, path, name, size, mtime, course, kind, source_id, archived, _now()),
            )
            self.conn.commit()

    def files_today(self) -> List[Dict[str, Any]]:
        with self.lock:
            rows = self.conn.execute(
                "SELECT * FROM files WHERE created LIKE ? ORDER BY id DESC", (_today() + "%",)
            ).fetchall()
        return [dict(r) for r in rows]

    def files_today_by_course(self) -> Dict[str, int]:
        out: Dict[str, int] = {}
        for row in self.files_today():
            out[row["course"] or "未分类"] = out.get(row["course"] or "未分类", 0) + 1
        return out

    def file_count(self) -> int:
        with self.lock:
            row = self.conn.execute("SELECT COUNT(*) AS n FROM files").fetchone()
        return int(row["n"])

    def recent_files(self, limit: int = 20) -> List[Dict[str, Any]]:
        with self.lock:
            rows = self.conn.execute(
                "SELECT * FROM files ORDER BY id DESC LIMIT ?", (limit,)
            ).fetchall()
        return [dict(r) for r in rows]

    # ---------- 通知 ----------

    def add_notice(self, url: str, title: str, course: str, source_id: str, published: str = "") -> bool:
        """返回 True 表示这是一条新通知。"""
        with self.lock:
            cur = self.conn.execute(
                "INSERT OR IGNORE INTO notices (url,title,course,source_id,published,first_seen,acked)"
                " VALUES (?,?,?,?,?,?,0)",
                (url, title, course, source_id, published, _now()),
            )
            self.conn.commit()
            return cur.rowcount > 0

    def notices(self, limit: int = 50) -> List[Dict[str, Any]]:
        with self.lock:
            rows = self.conn.execute(
                "SELECT * FROM notices ORDER BY id DESC LIMIT ?", (limit,)
            ).fetchall()
        return [dict(r) for r in rows]

    def unacked_notices(self) -> List[Dict[str, Any]]:
        with self.lock:
            rows = self.conn.execute(
                "SELECT * FROM notices WHERE acked=0 ORDER BY id DESC LIMIT 20"
            ).fetchall()
        return [dict(r) for r in rows]

    def ack_notice(self, notice_id: int) -> None:
        with self.lock:
            self.conn.execute("UPDATE notices SET acked=1 WHERE id=?", (notice_id,))
            self.conn.commit()

    # ---------- 学习通任务点 ----------

    def has_tasks(self, source_id: str) -> bool:
        """这个源是不是第一次接入（用来决定要不要静默记录一遍）。"""
        with self.lock:
            row = self.conn.execute(
                "SELECT id FROM tasks WHERE source_id=? LIMIT 1", (source_id,)
            ).fetchone()
        return row is not None

    def upsert_task(
        self, source_id: str, course: str, title: str, url: str, done: bool, pend: int = 0,
    ) -> str:
        """记录/更新一个任务点，返回变化：new / done / reopen / progress / same。

        progress 指「还没做完，但剩下的任务点变少了」——部分完成。
        """
        now = _now()
        pend = max(0, int(pend or 0))
        with self.lock:
            row = self.conn.execute(
                "SELECT id, done, pend FROM tasks WHERE source_id=? AND title=?", (source_id, title)
            ).fetchone()
            if row is None:
                self.conn.execute(
                    "INSERT INTO tasks (source_id,course,title,url,done,pend,first_seen,updated)"
                    " VALUES (?,?,?,?,?,?,?,?)",
                    (source_id, course, title, url, 1 if done else 0, pend, now, now),
                )
                self.conn.commit()
                return "new"

            was_done = bool(row["done"])
            was_pend = int(row["pend"] or 0)
            self.conn.execute(
                "UPDATE tasks SET course=?, url=?, done=?, pend=?, updated=? WHERE id=?",
                (course, url, 1 if done else 0, 0 if done else pend, now, row["id"]),
            )
            self.conn.commit()
        if was_done != done:
            return "done" if done else "reopen"
        if not done and was_pend and pend < was_pend:
            return "progress"
        return "same"

    def pending_task_count(self, source_id: Optional[str] = None) -> int:
        with self.lock:
            if source_id:
                row = self.conn.execute(
                    "SELECT COUNT(*) AS n FROM tasks WHERE done=0 AND source_id=?", (source_id,)
                ).fetchone()
            else:
                row = self.conn.execute("SELECT COUNT(*) AS n FROM tasks WHERE done=0").fetchone()
        return int(row["n"])

    def tasks(self, source_id: Optional[str] = None, limit: int = 200) -> List[Dict[str, Any]]:
        with self.lock:
            if source_id:
                rows = self.conn.execute(
                    "SELECT * FROM tasks WHERE source_id=? ORDER BY done, id DESC LIMIT ?",
                    (source_id, limit),
                ).fetchall()
            else:
                rows = self.conn.execute(
                    "SELECT * FROM tasks ORDER BY done, id DESC LIMIT ?", (limit,)
                ).fetchall()
        return [dict(r) for r in rows]

    # ---------- 事件 ----------

    def add_event(self, action: str, name: str = "", course: str = "", kind: str = "",
                  note: str = "", source_id: str = "") -> None:
        with self.lock:
            self.conn.execute(
                "INSERT INTO events (time,course,name,kind,action,note,source_id) VALUES (?,?,?,?,?,?,?)",
                (_now(), course, name, kind, action, note, source_id),
            )
            self.conn.commit()

    def events(self, limit: int = 200) -> List[Dict[str, Any]]:
        with self.lock:
            rows = self.conn.execute(
                "SELECT * FROM events ORDER BY id DESC LIMIT ?", (limit,)
            ).fetchall()
        return [dict(r) for r in rows]

    def last_event(self) -> Optional[Dict[str, Any]]:
        rows = self.events(1)
        return rows[0] if rows else None

    def close(self) -> None:
        with self.lock:
            try:
                self.conn.close()
            except Exception:  # noqa: BLE001
                pass
