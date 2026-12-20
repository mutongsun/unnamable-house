"""整理守护的公共小工具：体积、哈希、遍历、ZIP、命名与文本输出。"""

from __future__ import annotations

import hashlib
import os
import re
import time
import zipfile
from typing import Dict, Iterable, Iterator, List, Optional, Sequence, Tuple

# 不管哪个子命令，这些目录/文件都默认不进包
CACHE_DIRS = {
    "node_modules", ".venv", "venv", "env", "__pycache__", ".pytest_cache", ".mypy_cache",
    ".ruff_cache", "build", "dist", "target", "coverage", "htmlcov", ".next", ".nuxt",
    ".idea", ".vs", ".gradle", "bin", "obj", ".cache", ".parcel-cache",
}
CACHE_FILES = {".DS_Store", "Thumbs.db", "desktop.ini"}
CACHE_EXTS = {".pyc", ".pyo", ".class", ".o", ".obj", ".tmp", ".part", ".crdownload"}
TEMP_PREFIXES = ("~$", ".~", "~")


def now() -> str:
    return time.strftime("%Y-%m-%d %H:%M:%S")


def today() -> str:
    return time.strftime("%Y-%m-%d")


def human_size(n: float) -> str:
    n = float(n or 0)
    for unit in ("B", "KB", "MB", "GB"):
        if abs(n) < 1024 or unit == "GB":
            return ("%d %s" % (n, unit)) if unit == "B" else ("%.1f %s" % (n, unit))
        n /= 1024.0
    return "%.1f GB" % n


def sha256_file(path: str) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def is_cache_name(name: str) -> bool:
    return name in CACHE_FILES or any(name.startswith(p) for p in TEMP_PREFIXES) or os.path.splitext(name)[1].lower() in CACHE_EXTS


def is_temp_file(name: str) -> bool:
    return name.startswith(TEMP_PREFIXES) or name.lower().endswith((".tmp", ".part", ".crdownload"))


def safe_name(text: str, fallback: str = "未命名") -> str:
    text = re.sub(r'[\\/:*?"<>|\r\n\t]+', "_", str(text or "")).strip(" ._")
    return text or fallback


def iter_files(root: str, exclude_dirs: Optional[Iterable[str]] = None,
               skip_noise: bool = True) -> Iterator[Tuple[str, int]]:
    """遍历目录，返回 (绝对路径, 字节大小)；默认跳过缓存目录与噪声文件。"""
    ex = set(CACHE_DIRS if exclude_dirs is None else exclude_dirs)
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = sorted(d for d in dirnames if d not in ex and not d.startswith(".git"))
        for name in sorted(filenames):
            if name in ex:
                continue
            if skip_noise and is_cache_name(name):
                continue
            full = os.path.join(dirpath, name)
            try:
                size = os.path.getsize(full)
            except OSError:
                continue
            yield full, size


def dir_size(path: str) -> int:
    total = 0
    for dirpath, _, filenames in os.walk(path):
        for name in filenames:
            try:
                total += os.path.getsize(os.path.join(dirpath, name))
            except OSError:
                pass
    return total


def rel_posix(path: str, root: str) -> str:
    return os.path.relpath(path, root).replace(os.sep, "/")


def unique_path(path: str) -> str:
    if not os.path.exists(path):
        return path
    stem, ext = os.path.splitext(path)
    idx = 2
    while os.path.exists("%s(%d)%s" % (stem, idx, ext)):
        idx += 1
    return "%s(%d)%s" % (stem, idx, ext)


def write_text(path: str, content: str) -> None:
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        f.write(content)


def tree_lines(root: str, entries: Sequence[Tuple[str, int]], max_lines: int = 200) -> List[str]:
    """把 (相对路径, 大小) 画成目录树文本。"""
    tree: Dict[str, dict] = {}
    for rel, size in entries:
        parts = rel.split("/")
        node = tree
        for p in parts[:-1]:
            node = node.setdefault(p + "/", {})
        node[parts[-1]] = size
    lines: List[str] = []

    def walk(node: Dict[str, object], prefix: str) -> None:
        keys = sorted(node.keys(), key=lambda k: (not str(k).endswith("/"), str(k).lower()))
        for i, k in enumerate(keys):
            if len(lines) >= max_lines:
                return
            last = i == len(keys) - 1
            v = node[k]
            branch = "└─ " if last else "├─ "
            if isinstance(v, dict):
                lines.append(prefix + branch + str(k))
                walk(v, prefix + ("   " if last else "│  "))
            else:
                lines.append(prefix + branch + "%s  (%s)" % (k, human_size(int(v))))

    walk(tree, "")
    if len(entries) > 0 and len(lines) >= max_lines:
        lines.append("…（还有更多文件未列出）")
    return lines


def make_zip(root: str, out_zip: str, entries: Sequence[Tuple[str, str]],
             compress: int = zipfile.ZIP_DEFLATED, arc_prefix: str = "") -> int:
    """按 (绝对路径, 归档内路径) 列表写 ZIP，返回写入文件数。"""
    os.makedirs(os.path.dirname(os.path.abspath(out_zip)), exist_ok=True)
    with zipfile.ZipFile(out_zip, "w", compress) as zf:
        for full, arc in entries:
            name = (arc_prefix.rstrip("/") + "/" + arc.lstrip("/")) if arc_prefix else arc.lstrip("/")
            zf.write(full, name)
    return len(entries)


def list_dir_sizes(root: str, rel_dirs: Sequence[str]) -> List[Tuple[str, int]]:
    out = []
    for rel in rel_dirs:
        full = os.path.join(root, rel)
        if os.path.isdir(full):
            out.append((rel + "/", dir_size(full)))
    return out
