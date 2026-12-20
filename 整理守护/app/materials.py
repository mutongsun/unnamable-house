"""实验素材归档：把实验输出目录里的图/CSV/日志/截图按「实验名/日期」收进报告素材库，并生成素材清单。"""

from __future__ import annotations

import os
import re
import shutil
import time
from typing import Any, Dict, List, Optional

from . import utils

EXP_RE = re.compile(r"(实验\s*[0-9一二三四五六七八九十]+|lab\s*[_-]?\s*[0-9A-Za-z]+|第\s*[0-9一二三四五六七八九十]+\s*次)", re.I)
SKIP_EXTS = {".tmp", ".part", ".crdownload", ".pyc"}


def guess_experiment(filename: str, fallback: str = "未分类") -> str:
    m = EXP_RE.search(os.path.splitext(filename)[0])
    if not m:
        return fallback
    name = re.sub(r"\s+", "", m.group(1))
    if name.lower().startswith("lab"):
        return "Lab" + name[3:].lstrip("_- ") if len(name) > 3 else name
    name = name.replace("第", "第").replace("次", "次")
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
    by_exp: Dict[str, int] = {}

    for full, size in utils.iter_files(src, skip_noise=True):
        name = os.path.basename(full)
        if os.path.splitext(name)[1].lower() in SKIP_EXTS:
            continue
        exp = (experiment or "").strip() or guess_experiment(name)
        exp = utils.safe_name(exp, "未分类")
        date = date_override or _mtime_date(full)
        folder = os.path.join(dest, exp)
        os.makedirs(folder, exist_ok=True)
        target = os.path.join(folder, "%s_%s" % (date, utils.safe_name(name, "素材")))
        if os.path.exists(target) and os.path.getsize(target) == size:
            skipped += 1  # 已经收过同一份素材
            continue
        if os.path.exists(target):
            target = utils.unique_path(target)
        try:
            if move:
                shutil.move(full, target)
            else:
                shutil.copy2(full, target)
        except OSError:
            skipped += 1
            continue
        archived.append({"experiment": exp, "date": date, "name": name, "dest": target, "size": size})
        by_exp[exp] = by_exp.get(exp, 0) + 1

    manifest_path = os.path.join(dest, "素材清单.md")
    utils.write_text(manifest_path, render_manifest(dest))
    return {"ok": True, "archived": len(archived), "skipped": skipped, "by_exp": by_exp,
            "items": archived, "manifest": manifest_path, "dest": dest}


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
