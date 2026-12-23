"""提交包预检：命名规范、必含文件、大小、页数、缓存目录检查，生成报告并打规范 ZIP。"""

from __future__ import annotations

import fnmatch
import os
import re
import zipfile
import zlib
from typing import Any, Dict, List, Optional, Tuple

from . import utils

NAME_RE = re.compile(r"^(?P<sid>\d{6,14})_(?P<name>[\u4e00-\u9fffA-Za-z·]{2,20})_(?P<exp>(?:实验|作业|课设|大作业|项目)[0-9一二三四五六七八九十]+)$")
DEFAULT_REQUIRE = (
    "实验报告=*报告*.docx|*报告*.doc|*报告*.pdf|*报告*.md|*实验*.docx|*实验*.pdf|*实验*.md;"
    "源码=*.py|*.java|*.c|*.cpp|*.h|*.js|*.ts|*.html|*.css|*.ipynb"
)
CACHE_HINT = utils.CACHE_DIRS


def parse_require(spec: str) -> List[Tuple[str, List[str]]]:
    """把 '报告=*.docx,*.pdf;源码=*.py,*.c' 解析成 [(label, [glob,...])]；空串表示不检查。"""
    groups: List[Tuple[str, List[str]]] = []
    for raw in (spec or "").split(";"):
        raw = raw.strip()
        if not raw:
            continue
        if "=" in raw:
            label, pattern_text = raw.split("=", 1)
            label = label.strip() or "必含项"
        else:
            label, pattern_text = raw, raw
        patterns = [p.strip() for p in re.split(r"[|,]", pattern_text) if p.strip()]
        if patterns:
            groups.append((label, patterns))
    return groups


_PDF_PAGE_RE = re.compile(rb"/Type\s*/Page(?!s)\b")
_PDF_COUNT_RE = re.compile(rb"/Count\s+(\d+)")


def _count_pdf_pages(path: str) -> Optional[int]:
    """PDF 页数：首选 pypdf（可选依赖）；没装或解析失败时退回内置扫描。

    内置扫描会直接数 /Type /Page，并把 FlateDecode 压缩的对象流解压后再数一遍，
    因此常见「压缩对象流 PDF 数出 0 页」的情况也能正确处理；实在解析不出返回 None。
    """
    try:
        from pypdf import PdfReader
    except Exception:  # noqa: BLE001 没装 pypdf 就走内置扫描
        PdfReader = None
    if PdfReader is not None:
        try:
            n = len(PdfReader(path).pages)
            if n:
                return n
        except Exception:  # noqa: BLE001 解析失败再走兜底
            pass
    try:
        with open(path, "rb") as f:
            data = f.read()
    except OSError:
        return None
    pages = len(_PDF_PAGE_RE.findall(data))
    if pages:
        return pages
    counts = [int(x) for x in _PDF_COUNT_RE.findall(data)]
    for m in re.finditer(rb"stream\r?\n", data):
        start = m.end()
        end = data.find(b"endstream", start)
        if end < 0:
            break
        try:
            buf = zlib.decompress(data[start:end].strip(b"\r\n"))
        except zlib.error:
            continue
        pages += len(_PDF_PAGE_RE.findall(buf))
        counts += [int(x) for x in _PDF_COUNT_RE.findall(buf)]
    if pages:
        return pages
    return max(counts) if counts else None


def count_pages(path: str) -> Optional[int]:
    """尽量算出页数：PDF 用 pypdf/内置扫描，DOCX 读 app.xml 的 Pages，PPTX 数幻灯片；未知返回 None。"""
    ext = os.path.splitext(path)[1].lower()
    try:
        if ext == ".pdf":
            return _count_pdf_pages(path)
        if ext == ".docx":
            with zipfile.ZipFile(path) as z:
                if "docProps/app.xml" in z.namelist():
                    xml = z.read("docProps/app.xml").decode("utf-8", "replace")
                    m = re.search(r"<Pages>(\d+)</Pages>", xml)
                    if m:
                        return int(m.group(1))
            return None
        if ext == ".pptx":
            with zipfile.ZipFile(path) as z:
                slides = [n for n in z.namelist() if re.match(r"ppt/slides/slide\d+\.xml$", n)]
            return len(slides) or None
    except Exception:  # noqa: BLE001 坏文件等一律当未知处理
        return None
    return None


def _check(name: str, ok: bool, detail: str, level: str = "pass") -> Dict[str, Any]:
    # 不通过时默认 fail；显式传 warn 的（如页数无法校验）保留 warn 标记，但仍算未通过
    if not ok and level not in ("warn", "fail"):
        level = "fail"
    return {"name": name, "ok": bool(ok), "detail": detail, "level": level}


def precheck(directory: str, as_name: str = "", require: str = DEFAULT_REQUIRE,
             max_mb: float = 50.0, max_pages: int = 0, out_dir: str = "",
             make_zip: bool = True) -> Dict[str, Any]:
    root = os.path.abspath(directory)
    checks: List[Dict[str, Any]] = []
    if not os.path.isdir(root):
        return {"ok": False, "checks": [_check("目录", False, "找不到目录：%s" % root)], "target_name": "",
                "zip_path": "", "report_path": "", "stats": {}}

    # 1) 命名规范：优先 --as，否则看目录名
    folder_name = os.path.basename(root.rstrip("\\/"))
    target = (as_name or folder_name).strip()
    name_ok = bool(NAME_RE.match(target))
    if name_ok:
        checks.append(_check("命名规范（学号_姓名_实验X）", True, target))
    else:
        hint = ""
        m = re.search(r"(\d{6,14}).*?([\u4e00-\u9fff]{2,4}).*?((?:实验|作业|课设|大作业)[0-9一二三四五六七八九十]+)", folder_name)
        if m:
            hint = "；可以试 --as %s_%s_%s" % (m.group(1), m.group(2), m.group(3))
        checks.append(_check("命名规范（学号_姓名_实验X）", False,
                             "「%s」不符合 学号_姓名_实验X 规范%s；可在命令里用 --as 指定规范名" % (target, hint)))

    # 2) 收集文件 & 缓存目录
    entries = [(full, utils.rel_posix(full, root), size) for full, size in utils.iter_files(root)]
    total_size = sum(size for _, _, size in entries)
    cache_hits: List[str] = []
    for dirpath, dirnames, filenames in os.walk(root):
        for d in list(dirnames):
            if d in CACHE_HINT:
                rel = utils.rel_posix(os.path.join(dirpath, d), root)
                cache_hits.append(rel)
                dirnames.remove(d)
        for fname in filenames:
            if fname in utils.CACHE_FILES or os.path.splitext(fname)[1].lower() in utils.CACHE_EXTS:
                cache_hits.append(utils.rel_posix(os.path.join(dirpath, fname), root))
    if cache_hits:
        checks.append(_check("缓存目录/临时文件", True,
                             "发现 %d 项（已自动排除，不会进 ZIP）：%s" % (len(cache_hits), "、".join(cache_hits[:8])), level="warn"))
    else:
        checks.append(_check("缓存目录/临时文件", True, "没有发现 node_modules / .venv / __pycache__ / build 等"))

    # 3) 必含文件
    groups = parse_require(require)
    rels = [rel for _, rel, _ in entries]
    if not groups:
        checks.append(_check("必含文件", True, "未指定必含文件规则，跳过"))
    for label, patterns in groups:
        hits = [rel for rel in rels if any(fnmatch.fnmatch(rel.lower(), p.lower()) or fnmatch.fnmatch(os.path.basename(rel).lower(), p.lower()) for p in patterns)]
        if hits:
            checks.append(_check("必含：%s" % label, True, "找到 %d 个：%s" % (len(hits), "、".join(hits[:4]))))
        else:
            checks.append(_check("必含：%s" % label, False, "缺少「%s」（匹配规则：%s）" % (label, " / ".join(patterns))))

    # 4) 大小
    limit = float(max_mb) * 1024 * 1024 if max_mb else 0
    if limit:
        checks.append(_check("体积（≤ %.0f MB）" % max_mb, total_size <= limit,
                             "共 %d 个文件 %s%s" % (len(entries), utils.human_size(total_size),
                                                "" if total_size <= limit else "，超出上限 %s" % utils.human_size(limit))))
    else:
        checks.append(_check("体积", True, "共 %d 个文件 %s（未设上限）" % (len(entries), utils.human_size(total_size))))

    # 5) 页数（看文档类文件；算不出页数的文件显式列出来，不当作 0 页放过）
    doc_exts = {".pdf", ".docx", ".pptx"}
    page_rows: List[Tuple[str, Optional[int]]] = []
    total_pages = 0
    for _, rel, _ in entries:
        if os.path.splitext(rel)[1].lower() in doc_exts:
            n = count_pages(os.path.join(root, rel))
            page_rows.append((rel, n))
            if n:
                total_pages += n
    unknown_pages = [rel for rel, n in page_rows if n is None]
    doc_desc = "、".join(
        "%s=%s" % (rel, ("%d 页" % n) if n is not None else "无法校验页数")
        for rel, n in page_rows[:5]
    ) or "没有文档类文件"
    if max_pages:
        if unknown_pages:
            detail = "可校验部分合计 %d 页（%s）；%d 个文件无法校验页数：%s" % (
                total_pages, doc_desc, len(unknown_pages), "、".join(unknown_pages[:3]))
            checks.append(_check("页数（≤ %d 页）" % max_pages, False, detail, level="warn"))
        else:
            checks.append(_check("页数（≤ %d 页）" % max_pages, total_pages <= max_pages,
                                 "合计 %d 页（%s）" % (total_pages, doc_desc)))
    else:
        extra = "；%d 个文件无法校验页数" % len(unknown_pages) if unknown_pages else ""
        checks.append(_check("页数", True, "合计 %d 页（%s）（未设上限）%s" % (total_pages, doc_desc, extra),
                             level="warn" if unknown_pages else "pass"))

    # 6) 生成报告 + 规范 ZIP
    out = os.path.abspath(out_dir) if out_dir else os.path.join(os.path.dirname(root), "预检输出")
    os.makedirs(out, exist_ok=True)
    ok = all(c["ok"] for c in checks)
    zip_path = ""
    zip_error = ""
    if make_zip:
        if not name_ok:
            zip_error = "命名不规范，未生成 ZIP（用 --as 指定 学号_姓名_实验X 后会自动生成）"
        elif not entries:
            zip_error = "目录是空的，没有可打包的文件"
        else:
            zip_path = os.path.join(out, "%s.zip" % target)
            entries2 = [(full, rel) for full, rel, _ in entries]
            try:
                utils.make_zip(root, zip_path, entries2, arc_prefix=target)
                zsize = os.path.getsize(zip_path)
                checks.append(_check("规范 ZIP", True, "%s · %s" % (os.path.basename(zip_path), utils.human_size(zsize))))
            except OSError as exc:
                zip_error = "写 ZIP 失败：%s" % exc
                checks.append(_check("规范 ZIP", False, zip_error))
                zip_path = ""
    result = {
        "ok": ok and not zip_error,
        "checks": checks,
        "target_name": target,
        "zip_path": zip_path,
        "zip_error": zip_error,
        "report_path": "",
        "stats": {"files": len(entries), "bytes": total_size, "pages": total_pages,
                  "pagesUnknown": len(unknown_pages)},
    }
    report = render_report(result)
    report_path = os.path.join(out, "预检报告_%s.md" % utils.safe_name(target, "提交包"))
    utils.write_text(report_path, report)
    result["report_path"] = report_path
    return result


def render_report(result: Dict[str, Any]) -> str:
    mark = {"pass": "✔", "warn": "!", "fail": "✘"}
    lines = [
        "# 提交包预检报告",
        "",
        "- 目标名称：`%s`" % (result.get("target_name") or "—"),
        "- 结论：**%s**" % ("通过" if result["ok"] else "未通过，请按下面标记为 ✘ / ! 的检查项修改"),
        "- 生成时间：%s" % utils.now(),
        "",
        "| 结果 | 检查项 | 说明 |",
        "|---|---|---|",
    ]
    for c in result.get("checks", []):
        lines.append("| %s | %s | %s |" % (mark.get(c["level"], "-"), c["name"], str(c["detail"]).replace("|", "\\|")))
    if result.get("zip_path"):
        lines += ["", "规范 ZIP：`%s`" % result["zip_path"]]
    elif result.get("zip_error"):
        lines += ["", "未生成 ZIP：%s" % result["zip_error"]]
    lines += ["", "> 由整理守护 · 提交包预检生成；报告与 ZIP 都在输出目录里，不会改动原文件夹。", ""]
    return "\n".join(lines)
