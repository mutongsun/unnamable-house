"""本地状态库：文件索引、作业分组、版本号和事件。

只存在本机 data/state.db，不上报任何内容；只读索引，不碰原文件。
"""

from __future__ import annotations

import os
import sqlite3
import threading
import time
from typing import Any, Dict, List, Optional

SCHEMA = """
CREATE TABLE IF NOT EXISTS groups (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    key        TEXT,
    title      TEXT,
    simhash    INTEGER DEFAULT 0,
    min_mtime  REAL DEFAULT 0,
    max_mtime  REAL DEFAULT 0,
    created    TEXT,
    updated    TEXT
);

CREATE TABLE IF NOT EXISTS files (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    path       TEXT UNIQUE,
    folder_id  TEXT,
    name       TEXT,
    ext        TEXT,
    size       INTEGER,
    mtime      REAL,
    sha        TEXT,
    simhash    INTEGER DEFAULT 0,
    chars      INTEGER DEFAULT 0,
    text_kind  TEXT,
    group_id   INTEGER,
    version_no INTEGER DEFAULT 0,
    dup_of     INTEGER DEFAULT 0,
    first_seen TEXT,
    updated    TEXT
);
CREATE INDEX IF NOT EXISTS idx_files_group ON files(group_id);
CREATE INDEX IF NOT EXISTS idx_files_folder ON files(folder_id);

CREATE TABLE IF NOT EXISTS events (
    id        INTEGER PRIMARY KEY AUTOINCREMENT,
    time      TEXT,
    action    TEXT,
    group_id  INTEGER DEFAULT 0,
    name      TEXT,
    note      TEXT
);
CREATE INDEX IF NOT EXISTS idx_events_time ON events(time);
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
            self.conn.commit()

    # ---------- 文件 ----------

    def seen(self, path: str, size: int, mtime: float) -> bool:
        with self.lock:
            row = self.conn.execute(
                "SELECT id FROM files WHERE path=? AND size=? AND mtime=?", (path, size, mtime)
            ).fetchone()
        return row is not None

    def get_file(self, file_id: int) -> Optional[Dict[str, Any]]:
        with self.lock:
            row = self.conn.execute("SELECT * FROM files WHERE id=?", (file_id,)).fetchone()
        return dict(row) if row else None

    def get_file_by_path(self, path: str) -> Optional[Dict[str, Any]]:
        with self.lock:
            row = self.conn.execute("SELECT * FROM files WHERE path=?", (path,)).fetchone()
        return dict(row) if row else None

    def upsert_file(self, folder_id: str, name: str, ext: str, path: str, size: int,
                    mtime: float, sha: str, simhash: int, chars: int, text_kind: str) -> int:
        """按路径写入/更新索引，返回文件记录 id。版本号随后由 rebuild_versions 统一排。"""
        now = _now()
        with self.lock:
            row = self.conn.execute("SELECT id FROM files WHERE path=?", (path,)).fetchone()
            if row:
                self.conn.execute(
                    "UPDATE files SET folder_id=?, name=?, ext=?, size=?, mtime=?, sha=?, simhash=?,"
                    " chars=?, text_kind=?, updated=? WHERE id=?",
                    (folder_id, name, ext, size, mtime, sha, simhash, chars, text_kind, now, row["id"]),
                )
                self.conn.commit()
                return int(row["id"])
            cur = self.conn.execute(
                "INSERT INTO files (path,folder_id,name,ext,size,mtime,sha,simhash,chars,text_kind,"
                "group_id,version_no,dup_of,first_seen,updated) VALUES (?,?,?,?,?,?,?,?,?,?,0,0,0,?,?)",
                (path, folder_id, name, ext, size, mtime, sha, simhash, chars, text_kind, now, now),
            )
            self.conn.commit()
            return int(cur.lastrowid)

    def files_of_folder(self, folder_id: str) -> List[Dict[str, Any]]:
        with self.lock:
            rows = self.conn.execute("SELECT * FROM files WHERE folder_id=?", (folder_id,)).fetchall()
        return [dict(r) for r in rows]

    def prune_files(self, file_ids: List[int]) -> Dict[str, Any]:
        """删除索引里已经不存在的文件；空分组一起解散。返回受影响的组 id。"""
        if not file_ids:
            return {"removed": 0, "groups": [], "empty_groups": []}
        with self.lock:
            marks = ",".join("?" for _ in file_ids)
            rows = self.conn.execute(
                "SELECT DISTINCT group_id FROM files WHERE id IN (%s)" % marks, file_ids
            ).fetchall()
            gids = [int(r["group_id"]) for r in rows if r["group_id"]]
            self.conn.execute("DELETE FROM files WHERE id IN (%s)" % marks, file_ids)
            removed_groups: List[int] = []
            for gid in gids:
                left = self.conn.execute(
                    "SELECT COUNT(*) AS n FROM files WHERE group_id=?", (gid,)
                ).fetchone()
                if int(left["n"]) == 0:
                    self.conn.execute("DELETE FROM groups WHERE id=?", (gid,))
                    removed_groups.append(gid)
            self.conn.commit()
        return {"removed": len(file_ids), "groups": gids, "empty_groups": removed_groups}

    def delete_files_of_folder(self, folder_id: str) -> List[int]:
        """移除监控文件夹时，连带清掉它的索引，返回受影响的组 id。"""
        with self.lock:
            rows = self.conn.execute(
                "SELECT DISTINCT group_id FROM files WHERE folder_id=?", (folder_id,)
            ).fetchall()
            gids = [int(r["group_id"]) for r in rows if r["group_id"]]
            self.conn.execute("DELETE FROM files WHERE folder_id=?", (folder_id,))
            self.conn.commit()
            for gid in gids:
                left = self.conn.execute(
                    "SELECT COUNT(*) AS n FROM files WHERE group_id=?", (gid,)
                ).fetchone()
                if int(left["n"]) == 0:
                    self.conn.execute("DELETE FROM groups WHERE id=?", (gid,))
            self.conn.commit()
        return gids

    # ---------- 分组 ----------

    def groups(self) -> List[Dict[str, Any]]:
        with self.lock:
            rows = self.conn.execute("SELECT * FROM groups ORDER BY max_mtime DESC").fetchall()
        return [dict(r) for r in rows]

    def group(self, group_id: int) -> Optional[Dict[str, Any]]:
        with self.lock:
            row = self.conn.execute("SELECT * FROM groups WHERE id=?", (group_id,)).fetchone()
        return dict(row) if row else None

    def files_of_group(self, group_id: int) -> List[Dict[str, Any]]:
        with self.lock:
            rows = self.conn.execute(
                "SELECT * FROM files WHERE group_id=? ORDER BY mtime ASC, id ASC", (group_id,)
            ).fetchall()
        return [dict(r) for r in rows]

    def all_files(self) -> List[Dict[str, Any]]:
        with self.lock:
            rows = self.conn.execute("SELECT * FROM files").fetchall()
        return [dict(r) for r in rows]

    def create_group(self, key: str, title: str, mtime: float, simhash: int) -> int:
        now = _now()
        with self.lock:
            cur = self.conn.execute(
                "INSERT INTO groups (key,title,simhash,min_mtime,max_mtime,created,updated)"
                " VALUES (?,?,?,?,?,?,?)",
                (key, title, simhash, mtime, mtime, now, now),
            )
            self.conn.commit()
            return int(cur.lastrowid)

    def retitle_group(self, group_id: int, old_key: str, new_key: str) -> None:
        """把分组的主名换成更短更基础的名字（比如「小组汇报」优于「小组汇报 张三」）。

        只在标题还是自动生成（等于旧 key）时才改 title，用户手动改过名就只更新 key。
        """
        with self.lock:
            row = self.conn.execute("SELECT title FROM groups WHERE id=?", (group_id,)).fetchone()
            if not row:
                return
            if (row["title"] or "") == (old_key or ""):
                self.conn.execute(
                    "UPDATE groups SET key=?, title=?, updated=? WHERE id=?",
                    (new_key, new_key, _now(), group_id),
                )
            else:
                self.conn.execute(
                    "UPDATE groups SET key=?, updated=? WHERE id=?", (new_key, _now(), group_id)
                )
            self.conn.commit()

    def assign_group(self, file_id: int, group_id: int, mtime: float, simhash: int) -> None:
        with self.lock:
            self.conn.execute("UPDATE files SET group_id=? WHERE id=?", (group_id, file_id))
            row = self.conn.execute(
                "SELECT MIN(mtime) AS lo, MAX(mtime) AS hi FROM files WHERE group_id=?", (group_id,)
            ).fetchone()
            self.conn.execute(
                "UPDATE groups SET min_mtime=?, max_mtime=?, simhash=?, updated=? WHERE id=?",
                (row["lo"] or mtime, row["hi"] or mtime, simhash, _now(), group_id),
            )
            self.conn.commit()

    def rebuild_versions(self, group_id: int, restore_tag: str = "_恢复") -> Dict[str, int]:
        """按修改时间重排版本号；内容完全相同的后出现者标成重复，不占版本号。

        恢复副本（名字里带「_恢复」）例外：它是用户主动拿回来的旧版，
        即使内容和某一版一样，也算一个新版本，方便接着改。
        """
        files = self.files_of_group(group_id)
        first_by_sha: Dict[str, Dict[str, Any]] = {}
        seq = 0
        new_versions = 0
        duplicates = 0
        rows = []
        for f in files:
            sha = f.get("sha") or ""
            name = f.get("name") or ""
            is_restore = bool(restore_tag) and restore_tag in name
            if sha and sha in first_by_sha and not is_restore:
                dup = first_by_sha[sha]
                rows.append((0, dup["version"], int(dup["id"]), int(f["id"])))
                duplicates += 1
                continue
            seq += 1
            if sha and sha not in first_by_sha:
                first_by_sha[sha] = {"version": seq, "id": f["id"]}
            if int(f.get("version_no") or 0) == 0:
                new_versions += 1
            rows.append((seq, 0, 0, int(f["id"])))
        with self.lock:
            for version_no, dup_version, dup_of, fid in rows:
                if dup_of:
                    self.conn.execute(
                        "UPDATE files SET version_no=?, dup_of=?, updated=? WHERE id=?",
                        (dup_version, dup_of, _now(), fid),
                    )
                else:
                    self.conn.execute(
                        "UPDATE files SET version_no=?, dup_of=0, updated=? WHERE id=?",
                        (version_no, _now(), fid),
                    )
            self.conn.commit()
        return {"versions": seq, "duplicates": duplicates, "new_versions": new_versions}

    # ---------- 统计 ----------

    def stats_counts(self) -> Dict[str, int]:
        today = _today() + "%"
        with self.lock:
            groups = self.conn.execute("SELECT COUNT(*) AS n FROM groups").fetchone()["n"]
            files = self.conn.execute("SELECT COUNT(*) AS n FROM files").fetchone()["n"]
            dups = self.conn.execute(
                "SELECT COUNT(*) AS n FROM files WHERE dup_of>0"
            ).fetchone()["n"]
            # 「今日新版本」按事件算：首次接入只记「新分组」，不会把历史版本算进来
            today_new = self.conn.execute(
                "SELECT COUNT(*) AS n FROM events WHERE action='新版本' AND time LIKE ?", (today,)
            ).fetchone()["n"]
        return {"groups": int(groups), "files": int(files), "duplicates": int(dups),
                "todayVersions": int(today_new)}

    @staticmethod
    def _view_from(g: Dict[str, Any], files: List[Dict[str, Any]]) -> Optional[Dict[str, Any]]:
        if not g:
            return None
        versions = []
        for f in files:
            versions.append({
                "id": f["id"],
                "name": f["name"],
                "path": f["path"],
                "version": int(f["version_no"] or 0),
                "dupOf": int(f["dup_of"] or 0),
                "mtime": f["mtime"],
                "size": f["size"],
                "modified": time.strftime("%Y-%m-%d %H:%M", time.localtime(f["mtime"] or 0)),
                "firstSeen": (f["first_seen"] or "")[5:16],
            })
        max_version = max([v["version"] for v in versions], default=0)
        current_id = 0
        for v in versions:
            v["current"] = (v["version"] == max_version and not v["dupOf"])
            if v["current"]:
                current_id = v["id"]
        return {"id": g["id"], "title": g["title"], "versions": versions,
                "created": g["created"], "updated": g["updated"],
                "currentId": current_id}

    def group_view(self, group_id: int) -> Optional[Dict[str, Any]]:
        g = self.group(group_id)
        if not g:
            return None
        return self._view_from(g, self.files_of_group(group_id))

    def group_views(self) -> List[Dict[str, Any]]:
        """一次性取全部分组与文件再拼装视图，避免逐组查询（N+1）。"""
        with self.lock:
            group_rows = self.conn.execute("SELECT * FROM groups ORDER BY max_mtime DESC").fetchall()
            file_rows = self.conn.execute("SELECT * FROM files ORDER BY mtime ASC, id ASC").fetchall()
        by_gid: Dict[int, List[Dict[str, Any]]] = {}
        for row in file_rows:
            f = dict(row)
            by_gid.setdefault(int(f["group_id"] or 0), []).append(f)
        out: List[Dict[str, Any]] = []
        for row in group_rows:
            g = dict(row)
            view = self._view_from(g, by_gid.get(int(g["id"]), []))
            if view:
                out.append(view)
        return out

    # ---------- 事件 ----------

    def add_event(self, action: str, name: str = "", note: str = "", group_id: int = 0) -> None:
        with self.lock:
            self.conn.execute(
                "INSERT INTO events (time,action,group_id,name,note) VALUES (?,?,?,?,?)",
                (_now(), action, group_id, name, note),
            )
            self.conn.commit()

    def events(self, limit: int = 200) -> List[Dict[str, Any]]:
        with self.lock:
            rows = self.conn.execute(
                "SELECT * FROM events ORDER BY id DESC LIMIT ?", (limit,)
            ).fetchall()
        return [dict(r) for r in rows]

    def rename_group(self, group_id: int, title: str) -> None:
        with self.lock:
            self.conn.execute(
                "UPDATE groups SET title=?, updated=? WHERE id=?", (title, _now(), group_id)
            )
            self.conn.commit()

    def close(self) -> None:
        with self.lock:
            try:
                self.conn.close()
            except Exception:  # noqa: BLE001
                pass
