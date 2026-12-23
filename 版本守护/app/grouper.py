"""扫描与归组：只读索引监控文件夹，把同一份作业的各版本串成一组。"""

from __future__ import annotations

import os
import threading
from typing import Dict, Iterator, List, Optional, Set, Tuple

from .docio import WATCH_EXTS, extract_text, is_temp_name
from .similar import name_similarity, normalize_name, sha256_of, simhash, text_similarity

SKIP_DIRS = {
    ".git", "$recycle.bin", "system volume information", "node_modules",
    "__pycache__", ".idea", ".vscode", "appdata", "windows",
}
MAX_FILES = 5000  # 单个文件夹一次最多看这么多，防止误选大目录卡住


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


class Grouper:
    def __init__(self, store, log) -> None:
        self.store = store
        self.log = log
        self._match_lock = threading.Lock()  # 查组→建组串行化，避免并发扫描建出重复分组

    # ---------- 对外 ----------

    def scan(self, cfg, only_folder_id: Optional[str] = None) -> Dict[str, int]:
        stats = {
            "scanned": 0, "added": 0, "new_groups": 0, "new_versions": 0,
            "duplicates": 0, "skipped": 0, "failed": 0, "missing": 0, "removed": 0,
        }
        for folder in list(cfg.folders):
            if not folder.enabled:
                continue
            if only_folder_id and folder.id != only_folder_id:
                continue
            if not folder.path or not os.path.isdir(folder.path):
                stats["missing"] += 1
                self.log.warn("监控文件夹不存在：%s" % (folder.path or folder.label or folder.id))
                continue
            self._scan_folder(cfg, folder, stats)

        parts = []
        if stats["added"]:
            parts.append("新索引 %d 个文件" % stats["added"])
        if stats["removed"]:
            parts.append("清理失效记录 %d 个" % stats["removed"])
        if stats["new_groups"]:
            parts.append("新分组 %d 组" % stats["new_groups"])
        if stats["new_versions"]:
            parts.append("新版本 %d 个" % stats["new_versions"])
        if stats["duplicates"]:
            parts.append("重复文件 %d 个" % stats["duplicates"])
        note = "，".join(parts) if parts else "没有变化"
        if stats["missing"]:
            note += "；%d 个文件夹暂时不可用" % stats["missing"]
        self.store.add_event("扫描完成", note=note)
        if parts:
            self.log.info("扫描完成：" + note)
        elif stats["missing"]:
            self.log.warn("扫描完成：" + note)
        return stats

    # ---------- 内部 ----------

    def _scan_folder(self, cfg, folder, stats: Dict[str, int]) -> None:
        limit = 0
        truncated = False
        present: Set[str] = set()
        touched: Set[int] = set()
        created_groups: Set[int] = set()
        fresh: List[Tuple[int, int, str]] = []
        changed: List[Tuple[int, int, str]] = []
        for path in iter_files(folder.path, cfg.group.max_depth):
            present.add(path)
            limit += 1
            if limit > MAX_FILES:
                truncated = True
                self.log.warn("文件夹 %s 文件太多，本轮只看前 %d 个" % (folder.label or folder.path, MAX_FILES))
                break
            stats["scanned"] += 1
            name = os.path.basename(path)
            if is_temp_name(name):
                stats["skipped"] += 1
                continue
            ext = os.path.splitext(name)[1].lower()
            if ext not in WATCH_EXTS:
                stats["skipped"] += 1
                continue
            try:
                st = os.stat(path)
                if st.st_size <= 0:
                    stats["skipped"] += 1
                    continue
                if self.store.seen(path, st.st_size, st.st_mtime):
                    stats["skipped"] += 1
                    continue
                prev = self.store.get_file_by_path(path)
                sha = sha256_of(path)
                text, kind = extract_text(path, max_bytes=int(cfg.group.max_text_mb) * 1024 * 1024)
                h = simhash(text)
                key = normalize_name(os.path.splitext(name)[0])
                gid, created = self._match_group(cfg, key, st.st_mtime, h)
                fid = self.store.upsert_file(
                    folder.id, name, ext, path, st.st_size, st.st_mtime,
                    sha, h, len(text), kind,
                )
                self.store.assign_group(fid, gid, st.st_mtime, h)
                touched.add(gid)
                if prev and prev.get("sha") and prev["sha"] != sha:
                    changed.append((fid, gid, name))
                else:
                    fresh.append((fid, gid, name))
                stats["added"] += 1
                if created:
                    created_groups.add(gid)
            except Exception as exc:  # noqa: BLE001
                stats["failed"] += 1
                self.log.error("索引失败（%s）：%s" % (name, exc))

        # 文件从文件夹里被删除/改名后，索引里的旧记录要一并清掉；
        # 本轮遍历被 MAX_FILES 截断时不做，避免把还没看到的好文件误删
        if not truncated:
            stale = [f for f in self.store.files_of_folder(folder.id) if f["path"] not in present]
            if stale:
                pruned = self.store.prune_files([int(f["id"]) for f in stale])
                stats["removed"] += len(stale)
                names = [f["name"] for f in stale]
                self.store.add_event(
                    "清理索引",
                    name="、".join(names[:3]) + ("…" if len(names) > 3 else ""),
                    note="%d 个文件已不在文件夹里，索引已移除" % len(stale),
                )
                self.log.info("清理失效索引：%d 个文件" % len(stale))
                for gid in pruned["groups"]:
                    if gid not in pruned["empty_groups"] and gid not in touched:
                        self.store.rebuild_versions(gid, cfg.behavior.restore_tag)

        for gid in touched:
            result = self.store.rebuild_versions(gid, cfg.behavior.restore_tag)
            stats["duplicates"] += result["duplicates"]

        # 新分组每组只记一条，避免首次接入时把历史版本全算成「今日新版本」
        for gid in created_groups:
            view = self.store.group_view(gid)
            if not view:
                continue
            stats["new_groups"] += 1
            self.store.add_event(
                "新分组", name=view["title"],
                note="首次登记 %d 个版本" % len(view["versions"]), group_id=gid,
            )
            self.log.info("新分组：%s（%d 个版本）" % (view["title"], len(view["versions"])))

        # 已存在的组里出现新文件，才算「新版本」；重复文件不管新老组都提示
        for fid, gid, name in fresh:
            rec = self.store.get_file(fid)
            if not rec:
                continue
            group = self.store.group(gid) or {}
            title = group.get("title") or "未命名"
            if int(rec["dup_of"] or 0):
                self.store.add_event(
                    "重复文件", name=name,
                    note="与「%s」v%d 内容完全相同，只提示不删除" % (title, int(rec["version_no"] or 0)),
                    group_id=gid,
                )
                continue
            if gid in created_groups:
                continue
            stats["new_versions"] += 1
            self.store.add_event(
                "新版本", name=name,
                note="归到「%s」· v%d" % (title, int(rec["version_no"] or 0)),
                group_id=gid,
            )
            self.log.info("新版本：%s → %s v%d" % (name, title, int(rec["version_no"] or 0)))

        for fid, gid, name in changed:
            rec = self.store.get_file(fid) or {}
            group = self.store.group(gid) or {}
            if int(rec.get("dup_of") or 0):
                continue
            self.store.add_event(
                "内容更新", name=name,
                note="「%s」v%d 的正文在这次扫描里变了" % (group.get("title") or "未命名",
                                                       int(rec.get("version_no") or 0)),
                group_id=gid,
            )
            self.log.info("内容更新：%s" % name)

    def _match_group(self, cfg, key: str, mtime: float, simhash_value: int) -> Tuple[int, bool]:
        """找最像的已有分组；找不到就新建。返回 (组 id, 是否新建)。"""
        with self._match_lock:
            return self._match_group_locked(cfg, key, mtime, simhash_value)

    def _match_group_locked(self, cfg, key: str, mtime: float, simhash_value: int) -> Tuple[int, bool]:
        """判断分三层：
          1. 归一化名字几乎一样 → 同一份（再看时间或正文佐证）；
          2. 一个名字是另一个的子串（「小组汇报」/「小组汇报_张三改」）→ 要正文很像；
          3. 都不满足 → 新建分组，避免把「实验一」「实验二」这种同模板作业混到一起。
        """
        window = float(cfg.group.time_window_h) * 3600.0
        best = None
        best_score = -1.0
        for g in self.store.groups():
            gkey = g.get("key") or ""
            nsim = 1.0 if (gkey and gkey == key) else name_similarity(key, gkey)
            ts = text_similarity(simhash_value, int(g.get("simhash") or 0))
            lo = float(g.get("min_mtime") or 0)
            hi = float(g.get("max_mtime") or 0)
            time_ok = min(abs(mtime - lo), abs(mtime - hi)) <= window

            if nsim >= 0.999:
                matched = True
            elif nsim >= cfg.group.name_sim:
                matched = time_ok or ts >= cfg.group.text_sim
            else:
                short, long_ = (key, gkey) if len(key) <= len(gkey) else (gkey, key)
                loose = bool(short) and len(short) >= 2 and short in long_
                matched = loose and time_ok and ts >= max(0.75, cfg.group.text_sim)

            if matched:
                score = nsim * 0.6 + ts * 0.4
                if score > best_score:
                    best_score = score
                    best = g
        if best:
            gkey = best.get("key") or ""
            # 分组名跟扫描顺序无关：后来遇到更短的基础名（如「小组汇报」）就换掉长名（「小组汇报 张三」）
            if key and gkey and key != gkey and len(key) < len(gkey) and key in gkey:
                self.store.retitle_group(int(best["id"]), gkey, key)
            return int(best["id"]), False
        title = key or "未命名"
        return self.store.create_group(key, title, mtime, simhash_value), True
