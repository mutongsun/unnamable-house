"""监控源扫描：本地文件夹监听 + 归归档动作。

默认只复制归档、不删除任何原始文件（只有设置里把 copy_mode 改成 move 才会移动）；
流程是「发现 → 去重 → 复制归档 → 记一条事件」。
"""

from __future__ import annotations

import os
from typing import Dict, Iterator, List, Optional

from . import classify as cls
from .archiver import archive_file, is_temp_file, sha256_of
from .config import Config, Source

SKIP_DIRS = {
    ".git", "$recycle.bin", "system volume information", "node_modules",
    "__pycache__", ".idea", ".vscode", "appdata",
}
MAX_FILES = 3000  # 单个源一次最多看这么多文件，防止目录选太大卡住


def iter_files(root: str, max_depth: int = 3) -> Iterator[str]:
    root = os.path.abspath(root)
    if not os.path.isdir(root):
        return
    base = root.rstrip("\\/").count(os.sep)
    for cur, dirs, files in os.walk(root):
        depth = cur.count(os.sep) - base
        dirs[:] = [d for d in dirs if d.lower() not in SKIP_DIRS and not d.startswith(".")]
        if depth >= max_depth:
            dirs[:] = []
        for name in files:
            yield os.path.join(cur, name)


class Scanner:
    def __init__(self, store, log) -> None:
        self.store = store
        self.log = log

    # ---------- 对外 ----------

    def scan(self, cfg: Config, only_source_id: Optional[str] = None, check_web: bool = True) -> Dict[str, int]:
        stats = {
            "scanned": 0, "archived": 0, "duplicate": 0, "skipped": 0,
            "failed": 0, "missing": 0, "notices": 0,
            "task_new": 0, "task_done": 0, "task_reopen": 0, "task_progress": 0,
        }

        for src in list(cfg.sources):
            if src.kind != "folder" or not src.enabled:
                continue
            if only_source_id and src.id != only_source_id:
                continue
            self._scan_folder(cfg, src, stats)

        if check_web and (cfg.schedule.check_web or only_source_id):
            from .fetcher import fetch_chaoxing, fetch_source  # 延迟导入，避免循环依赖

            for src in list(cfg.sources):
                if not src.enabled or src.kind not in ("web", "chaoxing"):
                    continue
                if only_source_id and src.id != only_source_id:
                    continue
                try:
                    if src.kind == "chaoxing":
                        res = fetch_chaoxing(cfg, self.store, src, self.log)
                        stats["notices"] += res.get("notices", 0)
                        stats["task_new"] += res.get("new", 0)
                        stats["task_done"] += res.get("done", 0)
                        stats["task_reopen"] += res.get("reopen", 0)
                        stats["task_progress"] += res.get("progress", 0)
                    else:
                        stats["notices"] += fetch_source(cfg, self.store, src, self.log)
                except Exception as exc:  # noqa: BLE001
                    self.log.warn("网页检查失败（%s）：%s" % (src.label or src.url, exc))

        parts = []
        if stats["archived"]:
            parts.append("新归档 %d 份" % stats["archived"])
        if stats["duplicate"]:
            parts.append("重复跳过 %d 份" % stats["duplicate"])
        if stats["notices"]:
            parts.append("新提醒 %d 条" % stats["notices"])
        if stats["task_new"]:
            parts.append("新任务点 %d 个" % stats["task_new"])
        if stats["task_done"]:
            parts.append("完成任务点 %d 个" % stats["task_done"])
        if stats["task_progress"]:
            parts.append("任务点有进展 %d 个" % stats["task_progress"])
        if stats["task_reopen"]:
            parts.append("重开 %d 个" % stats["task_reopen"])

        if parts:
            self.store.add_event("扫描完成", note="，".join(parts))
        elif stats["failed"] or stats["missing"]:
            bits = []
            if stats["failed"]:
                bits.append("%d 个源/文件处理失败" % stats["failed"])
            if stats["missing"]:
                bits.append("%d 个源暂时不可用" % stats["missing"])
            self.store.add_event("扫描完成", note="没有变化；" + "，".join(bits))
        return stats

    # ---------- 内部 ----------

    def _scan_folder(self, cfg: Config, src: Source, stats: Dict[str, int]) -> None:
        if not src.path or not os.path.isdir(src.path):
            stats["missing"] += 1
            self.log.warn("监控源目录不存在（%s）：%s" % (src.label or src.id, src.path))
            return

        pending = 0
        for path in iter_files(src.path, cfg.schedule.max_depth):
            name = os.path.basename(path)
            if cfg.schedule.skip_temp and is_temp_file(name):
                stats["skipped"] += 1
                continue
            try:
                st = os.stat(path)
            except OSError as exc:
                stats["failed"] += 1
                self.log.error("读取失败（%s）：%s" % (name, exc))
                continue
            if st.st_size <= 0:
                stats["skipped"] += 1
                continue
            if self.store.seen(path, st.st_size, st.st_mtime):
                stats["skipped"] += 1
                continue
            # 配额只统计「还没处理过的新文件」：已处理的不会永远占住名额，剩下的下一轮继续
            pending += 1
            if pending > MAX_FILES:
                self.log.warn("源 %s 新文件过多，本轮只看前 %d 个，剩下的下一轮继续" % (
                    src.label or src.id, MAX_FILES))
                break
            stats["scanned"] += 1
            try:
                self._handle_file(cfg, src, path, stats, st)
            except Exception as exc:  # noqa: BLE001
                stats["failed"] += 1
                self.log.error("归档失败（%s）：%s" % (name, exc))
                self.store.add_event(
                    "归档失败", name=name, course=src.course, kind=cls.classify(name),
                    note=str(exc)[:200], source_id=src.id,
                )

    def _handle_file(self, cfg: Config, src: Source, path: str, stats: Dict[str, int],
                     st: Optional[os.stat_result] = None) -> None:
        name = os.path.basename(path)
        if cfg.schedule.skip_temp and is_temp_file(name):
            stats["skipped"] += 1
            return
        if st is None:
            st = os.stat(path)
        if st.st_size <= 0:
            stats["skipped"] += 1
            return
        if self.store.seen(path, st.st_size, st.st_mtime):
            stats["skipped"] += 1
            return

        sha = sha256_of(path)
        if self.store.has_sha(sha):
            # 同一个文件换个名字又出现：记下这个路径，下一轮直接跳过，不再重复算哈希、重复写事件
            self.store.mark_seen(path, st.st_size, st.st_mtime, sha)
            stats["duplicate"] += 1
            self.store.add_event(
                "重复跳过", name=name, course=src.course, kind=cls.classify(name),
                note="与已归档资料内容相同，只记录不复制", source_id=src.id,
            )
            return

        course = src.course or cfg.guess_course(name)
        kind = cls.classify(name)
        target, sha = archive_file(cfg, course, kind, path, sha=sha)
        self.store.add_file(sha, path, name, st.st_size, st.st_mtime, course, kind, src.id, target)
        self.store.mark_seen(path, st.st_size, st.st_mtime, sha)
        stats["archived"] += 1
        self.store.add_event(
            "归档", name=name, course=course or "未分类", kind=kind,
            note="来自 %s → %s" % (src.label or "本地目录", os.path.relpath(target, cfg.library)),
            source_id=src.id,
        )
        self.log.info("已归档：%s → %s" % (name, target))

    # ---------- 查询辅助 ----------

    def course_stats(self, cfg: Config) -> List[Dict[str, object]]:
        """每门课今天收了几份、总共收了几份。"""
        today = self.store.files_today_by_course()
        return [
            {"name": c.name, "enabled": c.enabled, "today": today.get(c.name, 0)}
            for c in cfg.courses
        ]
