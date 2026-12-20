"""文档正文抽取：.docx / .pptx 直接读压缩包里的 XML，纯文本按编码读。

不依赖第三方库，也不修改原文件；PDF、老版 .doc/.ppt 暂时抽不出正文，
只参与「按文件名 + 时间」归组，对比时会明确提示。
"""

from __future__ import annotations

import os
import re
import zipfile
from typing import Tuple
from xml.etree import ElementTree as ET

DOC_EXTS = {".docx", ".pptx"}
TEXT_EXTS = {
    ".txt", ".md", ".markdown", ".py", ".java", ".c", ".cpp", ".h", ".hpp", ".cs",
    ".js", ".ts", ".html", ".css", ".json", ".csv", ".sql", ".r", ".m", ".tex",
    ".ipynb", ".yml", ".yaml", ".ini", ".bat", ".sh",
}
WATCH_EXTS = DOC_EXTS | TEXT_EXTS | {".doc", ".ppt", ".pdf", ".wps", ".key"}

_W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
_A = "{http://schemas.openxmlformats.org/drawingml/2006/main}"
_SLIDE_RE = re.compile(r"ppt/slides/slide(\d+)\.xml$")

TEMP_PREFIXES = ("~$", ".~", "~")


def _slide_no(name: str) -> int:
    m = _SLIDE_RE.search(name)
    return int(m.group(1)) if m else 0


def _docx_text(path: str) -> str:
    with zipfile.ZipFile(path) as z:
        xml = z.read("word/document.xml")
    root = ET.fromstring(xml)
    paras = []
    for p in root.iter(_W + "p"):
        line = "".join(t.text or "" for t in p.iter(_W + "t")).strip()
        if line:
            paras.append(line)
    return "\n".join(paras)


def _pptx_text(path: str) -> str:
    parts = []
    with zipfile.ZipFile(path) as z:
        slides = sorted((n for n in z.namelist() if _SLIDE_RE.search(n)), key=_slide_no)
        for name in slides:
            root = ET.fromstring(z.read(name))
            for p in root.iter(_A + "p"):
                line = "".join(t.text or "" for t in p.iter(_A + "t")).strip()
                if line:
                    parts.append(line)
    return "\n".join(parts)


def _plain_text(path: str) -> str:
    with open(path, "rb") as f:
        raw = f.read()
    for encoding in ("utf-8-sig", "utf-8", "gbk", "utf-16"):
        try:
            return raw.decode(encoding)
        except UnicodeDecodeError:
            continue
    return raw.decode("utf-8", "replace")


def extract_text(path: str, max_bytes: int = 8 * 1024 * 1024) -> Tuple[str, str]:
    """返回 (正文, 类型)。类型：docx / pptx / code / 空串（抽不出来）。"""
    try:
        size = os.path.getsize(path)
    except OSError:
        return "", ""
    ext = os.path.splitext(path)[1].lower()
    if size <= 0 or size > max_bytes:
        return "", ""
    try:
        if ext == ".docx":
            return _docx_text(path), "docx"
        if ext == ".pptx":
            return _pptx_text(path), "pptx"
        if ext in TEXT_EXTS:
            text = _plain_text(path)
            return text[:400000], "code"
    except (zipfile.BadZipFile, KeyError, ET.ParseError, OSError):
        return "", ""
    return "", ""


def is_temp_name(name: str) -> bool:
    low = name.lower()
    return low.startswith(TEMP_PREFIXES) or low.endswith((".tmp", ".crdownload", ".part"))
