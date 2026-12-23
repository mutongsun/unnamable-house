"""归档：算哈希、定路径、复制进课资库。

默认只复制，不移动也不删除原始文件。
"""

from __future__ import annotations

import hashlib
import os
import re
import shutil
import time
from typing import Tuple

from .config import Config

_ILLEGAL = re.compile(r'[<>:"/\\|?*\x00-\x1f]')
_TEMP_SUFFIX = (".tmp", ".part", ".crdownload", ".download", ".!ut")


def sha256_of(path: str, chunk: int = 1024 * 1024) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as f:
        while True:
            block = f.read(chunk)
            if not block:
                break
            digest.update(block)
    return digest.hexdigest()


def safe_filename(name: str) -> str:
    name = _ILLEGAL.sub("_", name or "").strip().strip(".")
    return name or "未命名"


def is_temp_file(name: str) -> bool:
    low = (name or "").lower()
    if low.startswith("~$") or low.startswith("."):
        return True
    return low.endswith(_TEMP_SUFFIX)


def unique_path(folder: str, filename: str) -> str:
    """同目录同名时加 (2)(3)，避免覆盖已有资料。"""
    candidate = os.path.join(folder, filename)
    if not os.path.exists(candidate):
        return candidate
    stem, ext = os.path.splitext(filename)
    idx = 2
    while True:
        candidate = os.path.join(folder, "%s (%d)%s" % (stem, idx, ext))
        if not os.path.exists(candidate):
            return candidate
        idx += 1


def archive_file(cfg: Config, course: str, kind: str, src: str, sha: str = "") -> Tuple[str, str]:
    """把 src 归档到 课资库/学期/课程/类型/文件名，返回 (目标路径, sha256)。

    sha 已由调用方算过时传进来，避免同一文件算两遍哈希。
    """
    digest = sha or sha256_of(src)
    name = os.path.basename(src)
    if cfg.behavior.rename_with_date:
        name = time.strftime("%Y%m%d_") + name
    name = safe_filename(name)

    course_dir = course or "未分类"
    target_dir = cfg.library_sub(course_dir, kind)
    os.makedirs(target_dir, exist_ok=True)
    target = unique_path(target_dir, name)

    if cfg.behavior.copy_mode == "move":
        shutil.move(src, target)
    else:
        shutil.copy2(src, target)
    return target, digest
