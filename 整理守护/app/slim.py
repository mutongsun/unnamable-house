"""打包减重：打 ZIP 时排除依赖缓存/构建产物，输出目录树、体积清单和 ZIP。"""

from __future__ import annotations

import os
import zipfile
from typing import Any, Dict, List, Optional, Tuple

from . import utils

EXTRA_EXCLUDE_DIRS = {".svn", ".hg", "logs", "log", ".vscode"}
EXCLUDE_FILE_EXTS = utils.CACHE_EXTS | {".log"}


def _excluded_reason(name: str, keep_git: bool) -> str:
    if name == ".git":
        return "" if keep_git else "版本库（默认不带，--keep-git 可保留）"
    if name in utils.CACHE_DIRS or name in EXTRA_EXCLUDE_DIRS:
        return "缓存/构建依赖目录"
    if name in utils.CACHE_FILES or name.startswith(utils.TEMP_PREFIXES):
        return "临时/系统文件"
    if os.path.splitext(name)[1].lower() in EXCLUDE_FILE_EXTS:
        return "缓存/日志文件"
    return ""


def build_slim(src: str, out_zip: str, keep_git: bool = False, max_mb: float = 0,
               manifest_path: str = "") -> Dict[str, Any]:
    root = os.path.abspath(src)
    if not os.path.isdir(root):
        return {"ok": False, "message": "找不到目录：%s" % root, "error": "找不到目录"}
    original_size = utils.dir_size(root)
    kept: List[Tuple[str, str, int]] = []      # full, rel, size
    excluded: List[Dict[str, Any]] = []         # path, size, reason

    for dirpath, dirnames, filenames in os.walk(root):
        keep_dirs = []
        for d in sorted(dirnames):
            reason = _excluded_reason(d, keep_git)
            if reason:
                full = os.path.join(dirpath, d)
                excluded.append({"path": utils.rel_posix(full, root) + "/", "size": utils.dir_size(full), "reason": reason})
            else:
                keep_dirs.append(d)
        dirnames[:] = keep_dirs
        for fname in sorted(filenames):
            reason = _excluded_reason(fname, keep_git)
            full = os.path.join(dirpath, fname)
            try:
                size = os.path.getsize(full)
            except OSError:
                continue
            if reason:
                excluded.append({"path": utils.rel_posix(full, root), "size": size, "reason": reason})
            else:
                kept.append((full, utils.rel_posix(full, root), size))

    kept_size = sum(s for _, _, s in kept)
    excluded_size = sum(e["size"] for e in excluded)
    if max_mb and kept_size > max_mb * 1024 * 1024:
        return {"ok": False, "message": "减重后仍有 %s，超过上限 %.1f MB" % (utils.human_size(kept_size), max_mb),
                "error": "超过上限", "kept_size": kept_size, "excluded": excluded}

    out_abs = os.path.abspath(out_zip)
    os.makedirs(os.path.dirname(out_abs), exist_ok=True)
    with zipfile.ZipFile(out_abs, "w", zipfile.ZIP_DEFLATED) as zf:
        for full, rel, _ in kept:
            zf.write(full, rel)
    zip_size = os.path.getsize(out_abs)

    # 体积清单：按一级目录汇总
    buckets: Dict[str, int] = {}
    for _, rel, size in kept:
        top = rel.split("/")[0] + "/" if "/" in rel else "(根目录文件)"
        buckets[top] = buckets.get(top, 0) + size
    bucket_lines = ["| %s | %s |" % (k, utils.human_size(v)) for k, v in sorted(buckets.items(), key=lambda kv: -kv[1])]
    excl_sorted = sorted(excluded, key=lambda e: -e["size"])
    excl_lines = ["- %s · %s · %s" % (e["path"], utils.human_size(e["size"]), e["reason"]) for e in excl_sorted[:20]]
    top_files = sorted(kept, key=lambda x: -x[2])[:10]
    saved = original_size - kept_size
    pct = (saved * 100.0 / original_size) if original_size else 0.0

    lines = [
        "# 打包减重清单",
        "",
        "- 源目录：`%s`" % root,
        "- 生成时间：%s" % utils.now(),
        "- 原始体积：%s（%d 个文件）" % (utils.human_size(original_size), sum(1 for _ in utils.iter_files(root, skip_noise=False))),
        "- 保留体积：%s（%d 个文件）" % (utils.human_size(kept_size), len(kept)),
        "- 排除体积：%s（%d 项），省下 %.1f%%" % (utils.human_size(excluded_size), len(excluded), pct),
        "- 输出 ZIP：`%s`（%s）" % (out_abs, utils.human_size(zip_size)),
        "- .git：%s" % ("保留" if keep_git else "已排除"),
        "",
        "## 保留体积（按一级目录）",
        "",
        "| 位置 | 体积 |",
        "|---|---|",
        *bucket_lines,
        "",
        "## 最大的 10 个文件（已保留）",
        "",
        "| 文件 | 体积 |",
        "|---|---|",
        *["| %s | %s |" % (rel, utils.human_size(size)) for _, rel, size in top_files],
        "",
        "## 排除了什么（前 20 项，按体积）",
        "",
        *(excl_lines or ["- 没有排除任何文件"]),
        "",
        "## 目录树（保留的文件）",
        "",
        "```text",
        *utils.tree_lines(root, [(rel, size) for _, rel, size in kept], max_lines=150),
        "```",
        "",
    ]
    manifest = "\n".join(lines)
    if manifest_path:
        utils.write_text(manifest_path, manifest)
    return {
        "ok": True,
        "zip_path": out_abs,
        "zip_size": zip_size,
        "kept_files": len(kept),
        "kept_size": kept_size,
        "original_size": original_size,
        "saved_size": saved,
        "saved_pct": round(pct, 1),
        "excluded": excluded,
        "excluded_size": excluded_size,
        "manifest": manifest,
        "manifest_path": os.path.abspath(manifest_path) if manifest_path else "",
    }
