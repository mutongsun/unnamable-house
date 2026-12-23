"""下载目录归位：按课程关键词和扩展名把下载文件复制到课资库/项目目录，不动原文件，生成今日归位清单。"""

from __future__ import annotations

import json
import os
import shutil
import time
from typing import Any, Dict, List, Optional, Tuple

from . import utils

STATE_SCHEMA = 1
DOC_EXT = {".pdf", ".ppt", ".pptx", ".doc", ".docx", ".xls", ".xlsx", ".txt", ".md", ".csv"}
ARCHIVE_EXT = {".zip", ".rar", ".7z", ".tar", ".gz", ".tgz", ".bz2"}
INSTALLER_EXT = {".exe", ".msi", ".dmg", ".pkg", ".apk"}
IMAGE_EXT = {".jpg", ".jpeg", ".png", ".webp", ".gif", ".bmp", ".svg"}


def classify(filename: str, courses: List[str]) -> Tuple[Optional[str], str]:
    """返回 (目标子目录, 分类名)；None 表示不处理。"""
    for c in courses:
        c = (c or "").strip()
        if c and c in filename:
            return os.path.join("课资库", utils.safe_name(c)), "课资库 · %s" % c
    ext = os.path.splitext(filename)[1].lower()
    if ext in DOC_EXT:
        return "课程资料", "课程资料"
    if ext in ARCHIVE_EXT:
        return "项目源码", "项目源码"
    if ext in INSTALLER_EXT:
        return "安装包", "安装包"
    if ext in IMAGE_EXT:
        return "图片素材", "图片素材"
    return None, "未处理"


def _load_state(path: str) -> Dict[str, Any]:
    if os.path.exists(path):
        try:
            with open(path, "r", encoding="utf-8") as f:
                data = json.load(f)
            if isinstance(data, dict) and data.get("date") == utils.today():
                data.setdefault("schema", STATE_SCHEMA)
                if not isinstance(data.get("entries"), list):
                    data["entries"] = []
                return data
        except (OSError, ValueError):
            pass
    return {"schema": STATE_SCHEMA, "date": utils.today(), "entries": []}


def tidy_downloads(src_dir: str, dest_root: str, courses: Optional[List[str]] = None,
                   min_age_sec: float = 0.0) -> Dict[str, Any]:
    src = os.path.abspath(src_dir)
    dest = os.path.abspath(dest_root)
    courses = courses or []
    if not os.path.isdir(src):
        return {"ok": False, "message": "找不到目录：%s" % src, "error": "找不到目录"}
    os.makedirs(dest, exist_ok=True)
    state_path = os.path.join(dest, ".tidy_state.json")
    state = _load_state(state_path)
    now_ts = time.time()
    copied: List[Dict[str, Any]] = []
    skipped = 0
    ignored = 0
    by_cat: Dict[str, int] = {}

    for name in sorted(os.listdir(src)):
        full = os.path.join(src, name)
        if not os.path.isfile(full):
            continue
        if utils.is_temp_file(name):
            ignored += 1
            continue
        if min_age_sec and now_ts - os.path.getmtime(full) < min_age_sec:
            ignored += 1
            continue
        sub, label = classify(name, courses)
        if not sub:
            ignored += 1
            continue
        target_dir = os.path.join(dest, sub)
        os.makedirs(target_dir, exist_ok=True)
        target = os.path.join(target_dir, name)
        try:
            size = os.path.getsize(full)
            if os.path.exists(target) and os.path.getsize(target) == size:
                skipped += 1  # 已经归位过同一份
                continue
            if os.path.exists(target):
                target = utils.unique_path(target)
            shutil.copy2(full, target)
        except OSError:
            skipped += 1
            continue
        rel_dest = utils.rel_posix(target, dest)
        entry = {"time": time.strftime("%H:%M:%S"), "category": label, "name": name, "dest": rel_dest, "size": size}
        copied.append(entry)
        by_cat[label] = by_cat.get(label, 0) + 1
        state["entries"].append(entry)

    state["schema"] = STATE_SCHEMA
    state["date"] = utils.today()
    os.makedirs(dest, exist_ok=True)
    utils.atomic_write_json(state_path, state)
    list_path = os.path.join(dest, "今日归位_%s.md" % utils.today())
    lines = ["# 今日归位清单（%s）" % utils.today(), "", "- 下载目录：`%s`" % src, "- 归位根目录：`%s`" % dest,
             "- 原则：只复制，不删除、不移动原文件", "- 更新时间：%s" % utils.now(), ""]
    if state["entries"]:
        lines += ["| 时间 | 分类 | 原文件 | 归位到 |", "|---|---|---|---|"]
        for e in state["entries"]:
            lines.append("| %s | %s | %s | %s |" % (e["time"], e["category"], e["name"], e["dest"]))
    else:
        lines.append("今天还没有归位任何文件。")
    lines += ["", "> 由整理守护 · 下载目录归位生成。", ""]
    utils.write_text(list_path, "\n".join(lines))
    return {"ok": True, "copied": len(copied), "skipped": skipped, "ignored": ignored, "by_cat": by_cat,
            "items": copied, "today_list": list_path, "dest": dest}
