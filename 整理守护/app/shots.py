"""截图/板书归档：按日期 + 课程关键词重命名归档截图，并给每门课合成复习 PDF。"""

from __future__ import annotations

import json
import os
import re
import shutil
import time
from typing import Any, Dict, List, Optional, Tuple

from . import utils
from .pdf import make_pdf

IMG_EXTS = {".png", ".jpg", ".jpeg", ".bmp", ".webp", ".gif"}
_FULL_RE = re.compile(r"(20\d{2})[-_.]?(\d{2})[-_.]?(\d{2})[\s_\-T]*(\d{2})[-_.:]?(\d{2})[-_.:]?(\d{2})")
_DATE_RE = re.compile(r"(20\d{2})[-_.]?(\d{2})[-_.]?(\d{2})")


def parse_when(filename: str, mtime: float) -> Tuple[str, str]:
    """从文件名里抠日期时间，抠不到就用文件修改时间，返回 (YYYY-MM-DD, HHMMSS)。"""
    stem = os.path.splitext(os.path.basename(filename))[0]
    m = _FULL_RE.search(stem)
    if m:
        y, mo, d, hh, mi, ss = [int(x) for x in m.groups()]
        if 1 <= mo <= 12 and 1 <= d <= 31 and hh < 24 and mi < 60 and ss < 60:
            try:
                time.strptime("%04d-%02d-%02d" % (y, mo, d), "%Y-%m-%d")
                return "%04d-%02d-%02d" % (y, mo, d), "%02d%02d%02d" % (hh, mi, ss)
            except ValueError:
                pass
    m = _DATE_RE.search(stem)
    lt = time.localtime(mtime)
    hms = time.strftime("%H%M%S", lt)
    if m:
        y, mo, d = [int(x) for x in m.groups()]
        try:
            time.strptime("%04d-%02d-%02d" % (y, mo, d), "%Y-%m-%d")
            return "%04d-%02d-%02d" % (y, mo, d), hms
        except ValueError:
            pass
    return time.strftime("%Y-%m-%d", lt), hms


def detect_course(filename: str, courses: List[str]) -> str:
    for c in courses:
        c = (c or "").strip()
        if c and c in filename:
            return c
    return "未分类"


def archive_shots(src_dir: str, dest_dir: str, courses: Optional[List[str]] = None,
                  move: bool = False, want_pdf: bool = True) -> Dict[str, Any]:
    src = os.path.abspath(src_dir)
    dest = os.path.abspath(dest_dir)
    if not os.path.isdir(src):
        return {"ok": False, "message": "找不到目录：%s" % src, "error": "找不到目录"}
    courses = courses or []
    archived: List[Dict[str, Any]] = []
    skipped = 0
    by_course: Dict[str, int] = {}
    state_path = os.path.join(dest, ".shots_state.json")
    seen = set()
    if os.path.exists(state_path):
        try:
            with open(state_path, "r", encoding="utf-8") as f:
                seen = set(json.load(f).get("seen", []))
        except (OSError, ValueError):
            seen = set()

    for full, size in utils.iter_files(src, skip_noise=True):
        name = os.path.basename(full)
        ext = os.path.splitext(name)[1].lower()
        if ext not in IMG_EXTS:
            continue
        key = "%s|%d|%d" % (name, size, os.stat(full).st_mtime_ns)
        if key in seen:
            skipped += 1  # 之前已经归过这张截图
            continue
        date, hms = parse_when(name, os.path.getmtime(full))
        course = utils.safe_name(detect_course(name, courses), "未分类")
        folder = os.path.join(dest, "images", course)
        os.makedirs(folder, exist_ok=True)
        seq = 1
        while True:
            new_name = "%s_%s_%s_%02d%s" % (date, hms, course, seq, ext)
            target = os.path.join(folder, new_name)
            if not os.path.exists(target):
                break
            seq += 1
        try:
            if move:
                shutil.move(full, target)
            else:
                shutil.copy2(full, target)
        except OSError:
            skipped += 1
            continue
        archived.append({"course": course, "date": date, "time": hms, "name": target, "size": size})
        by_course[course] = by_course.get(course, 0) + 1
        seen.add(key)

    try:
        with open(state_path, "w", encoding="utf-8") as f:
            json.dump({"seen": sorted(seen)}, f, ensure_ascii=False, indent=2)
    except OSError:
        pass

    # 给每门课合成复习 PDF（把归档目录里该课程所有图片按文件名排序）
    pdfs: List[Dict[str, Any]] = []
    pdf_error = ""
    img_root = os.path.join(dest, "images")
    if want_pdf and os.path.isdir(img_root):
        pdf_dir = os.path.join(dest, "复习PDF")
        os.makedirs(pdf_dir, exist_ok=True)
        for course in sorted(os.listdir(img_root)):
            cdir = os.path.join(img_root, course)
            if not os.path.isdir(cdir):
                continue
            imgs = [os.path.join(cdir, n) for n in sorted(os.listdir(cdir)) if os.path.splitext(n)[1].lower() in IMG_EXTS]
            if not imgs:
                continue
            out_pdf = os.path.join(pdf_dir, "%s_复习资料.pdf" % course)
            try:
                pages = make_pdf(imgs, out_pdf, title="%s 复习资料" % course)
                pdfs.append({"course": course, "path": out_pdf, "pages": pages, "bytes": os.path.getsize(out_pdf)})
            except Exception as exc:  # noqa: BLE001 Pillow 缺失或坏图
                pdf_error = "生成 PDF 失败（需要 Pillow 解码图片）：%s" % exc

    manifest_path = os.path.join(dest, "截图归档清单.md")
    utils.write_text(manifest_path, render_manifest(dest, pdfs, pdf_error))
    return {"ok": True, "archived": len(archived), "skipped": skipped, "by_course": by_course,
            "items": archived, "pdfs": pdfs, "pdf_error": pdf_error,
            "manifest": manifest_path, "dest": dest}


def render_manifest(dest: str, pdfs: List[Dict[str, Any]], pdf_error: str) -> str:
    img_root = os.path.join(dest, "images")
    rows: Dict[str, List[str]] = {}
    if os.path.isdir(img_root):
        for course in sorted(os.listdir(img_root)):
            cdir = os.path.join(img_root, course)
            if not os.path.isdir(cdir):
                continue
            for name in sorted(os.listdir(cdir)):
                full = os.path.join(cdir, name)
                if os.path.isfile(full):
                    rows.setdefault(course, []).append("| %s | %s |" % (name, utils.human_size(os.path.getsize(full))))
    lines = ["# 截图/板书归档清单", "", "- 归档目录：`%s`" % dest, "- 更新时间：%s" % utils.now(), ""]
    if pdfs:
        lines += ["## 复习 PDF", "", "| 课程 | 页数 | 体积 | 文件 |", "|---|---|---|---|"]
        for p in pdfs:
            lines.append("| %s | %d | %s | %s |" % (p["course"], p["pages"], utils.human_size(p["bytes"]), p["path"]))
        lines.append("")
    elif pdf_error:
        lines += ["生成 PDF 失败：%s" % pdf_error, ""]
    if not rows:
        lines += ["还没有归档任何截图。", ""]
    for course in sorted(rows.keys()):
        lines += ["## %s（%d 张）" % (course, len(rows[course])), "", "| 文件名 | 大小 |", "|---|---|", *rows[course], ""]
    lines += ["> 由整理守护 · 截图/板书归档生成。", ""]
    return "\n".join(lines)
