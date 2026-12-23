"""实验素材归档：把实验输出目录里的图/CSV/日志/截图按「实验名/日期」收进报告素材库，并生成素材清单。"""

from __future__ import annotations

import json
import os
import re
import shutil
import time
from typing import Any, Dict, List, Optional

from . import utils

EXP_RE = re.compile(r"(实验\s*[0-9一二三四五六七八九十]+|lab\s*[_-]?\s*[0-9A-Za-z]+|第\s*[0-9一二三四五六七八九十]+\s*次)", re.I)
STATE_SCHEMA = 1
MAX_SEEN = 20000  # 状态文件最多记录这么多条已归档素材


def guess_experiment(filename: str, fallback: str = "未分类") -> str:
    m = EXP_RE.search(os.path.splitext(filename)[0])
    if not m:
        return fallback
    name = re.sub(r"\s+", "", m.group(1))
    if name.lower().startswith("lab"):
        return "Lab" + name[3:].lstrip("_- ") if len(name) > 3 else name
    return name


def _mtime_date(path: str) -> str:
    return time.strftime("%Y-%m-%d", time.localtime(os.path.getmtime(path)))


def archive_materials(src_dir: str, dest_dir: str, experiment: str = "", move: bool = False,
                      date_override: str = "") -> Dict[str, Any]:
    src = os.path.abspath(src_dir)
    dest = os.path.abspath(dest_dir)
    if not os.path.isdir(src):
        return {"ok": False, "message": "找不到目录：%s" % src, "error": "找不到目录"}
    os.makedirs(dest, exist_ok=True)
    archived: List[Dict[str, Any]] = []
    skipped = 0
    skip_reasons: Dict[str, int] = {"already_seen": 0, "same_name_same_size": 0,
                                    "same_size_moved_as_new": 0, "copy_failed": 0}
    by_exp: Dict[str, int] = {}

    state_path = os.path.join(dest, ".materials_state.json")
    state: Dict[str, Any] = {"schema": STATE_SCHEMA, "seen": []}
    if os.path.exists(state_path):
        try:
            with open(state_path, "r", encoding="utf-8") as f:
                raw = json.load(f)
            if isinstance(raw, dict):
                state["seen"] = list(raw.get("seen") or [])
        except (OSError, ValueError):
            pass
    seen = set(state["seen"])

    for full, size in utils.iter_files(src, skip_noise=True):
        name = os.path.basename(full)
        exp = (experiment or "").strip() or guess_experiment(name)
        exp = utils.safe_name(exp, "未分类")
        date = date_override or _mtime_date(full)
        try:
            mtime_ns = os.stat(full).st_mtime_ns
        except OSError:
            skipped += 1
            skip_reasons["copy_failed"] += 1
            continue
        key = "%s|%d|%d|%s|%s" % (name, size, mtime_ns, exp, date)
        if key in seen:
            skipped += 1  # 状态里记过：之前已经收过同一份素材
            skip_reasons["already_seen"] += 1
            continue
        folder = os.path.join(dest, exp)
        os.makedirs(folder, exist_ok=True)
        target = os.path.join(folder, "%s_%s" % (date, utils.safe_name(name, "素材")))
        if os.path.exists(target):
            same_size = os.path.getsize(target) == size
            if same_size and not move:
                # 目标已有同名同大小文件、但状态里没记录（老数据/状态丢失）：按已归档跳过
                skipped += 1
                skip_reasons["same_name_same_size"] += 1
                continue
            if move and same_size:
                # move 模式下不能因为目标同名就跳过，否则源文件会一直留在原地
                skip_reasons["same_size_moved_as_new"] += 1
            target = utils.unique_path(target)
        try:
            if move:
                shutil.move(full, target)
            else:
                shutil.copy2(full, target)
        except OSError:
            skipped += 1
            skip_reasons["copy_failed"] += 1
            continue
        archived.append({"experiment": exp, "date": date, "name": name, "dest": target, "size": size})
        by_exp[exp] = by_exp.get(exp, 0) + 1
        seen.add(key)

    state["schema"] = STATE_SCHEMA
    state["seen"] = sorted(seen)[-MAX_SEEN:]
    try:
        utils.atomic_write_json(state_path, state)
    except OSError:
        pass

    manifest_path = os.path.join(dest, "素材清单.md")
    utils.write_text(manifest_path, render_manifest(dest))
    return {"ok": True, "archived": len(archived), "skipped": skipped, "by_exp": by_exp,
            "skip_reasons": skip_reasons, "items": archived, "manifest": manifest_path, "dest": dest}


def render_manifest(dest: str) -> str:
    rows: Dict[str, List[str]] = {}
    for dirpath, dirnames, filenames in os.walk(dest):
        rel_dir = utils.rel_posix(dirpath, dest)
        if rel_dir == ".":
            continue
        exp = rel_dir.split("/")[0]
        for name in sorted(filenames):
            full = os.path.join(dirpath, name)
            if name == "素材清单.md":
                continue
            rel = utils.rel_posix(full, dest)
            rows.setdefault(exp, []).append("| %s | %s | %s |" % (rel, utils.human_size(os.path.getsize(full)),
                                                                  time.strftime("%Y-%m-%d %H:%M", time.localtime(os.path.getmtime(full)))))
    lines = ["# 报告素材清单", "", "- 素材库：`%s`" % dest, "- 更新时间：%s" % utils.now(), ""]
    if not rows:
        lines += ["还没有归档任何素材。", ""]
        return "\n".join(lines)
    for exp in sorted(rows.keys()):
        lines += ["## %s（%d 个文件）" % (exp, len(rows[exp])), "", "| 文件 | 大小 | 归档时间 |", "|---|---|---|", *rows[exp], ""]
    lines += ["> 由整理守护 · 实验素材归档生成。", ""]
    return "\n".join(lines)
