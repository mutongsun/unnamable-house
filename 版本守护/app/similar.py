"""文件名归一化、SimHash 与相似度：判断「这是同一份作业的哪一版」。"""

from __future__ import annotations

import hashlib
import re
from collections import Counter
from difflib import SequenceMatcher

# 常见的「版本后缀」，长词在前，避免「最终版」只削掉「版」
_SUFFIX_TOKENS = [
    "最终版本", "最终版", "最终", "最后版本", "最后版", "最后", "定稿版", "定稿", "终稿",
    "修订版", "修订", "修改版", "修改", "改版", "备份版", "备份", "副本", "拷贝", "复制",
    "最新版", "最新", "新版", "完成版", "完成", "打印版", "打印", "提交版", "提交",
    "恢复版", "恢复", "回滚", "还原", "改后", "修改后", "改",
    "真的", "真", "绝对", "这次", "版",
    "final", "last", "backup", "copy", "newest", "new", "ok", "done",
]
_PAREN_RE = re.compile(r"[（(\[【][^）)\]】]{0,14}[）)\]】]")
_VERSION_RE = re.compile(r"(?:^|[\s_])(?:v|ver|版本?|第)\s*\.?\s*(\d{1,3})(?:\.\d+)?\s*版?(?=$|[\s_])", re.I)
_SPLIT_RE = re.compile(r"[\s_\-·.,，、]+")


def normalize_name(stem: str) -> str:
    """把「实验一最终2(1)」这类名字归成「实验一」，用于判断同一份作业。

    只削掉版本词（最终/备份/final…）以及紧跟在版本词后面的编号；
    「实验1」「实验2」这种本身带编号的不同作业要保留编号，避免被并成同一组。
    """
    s = (stem or "").lower()
    s = s.replace("（", "(").replace("）", ")")
    s = _PAREN_RE.sub(" ", s)
    s = _VERSION_RE.sub(" ", s)
    s = _SPLIT_RE.sub(" ", s).strip()
    for _ in range(3):
        changed = False
        for token in _SUFFIX_TOKENS:
            # 版本词 + 可选的尾随编号（如「最终2」「最终版3」）一起削掉
            m = re.search(re.escape(token) + r"\s*\d*$", s)
            if m and m.start() > 0:
                s = s[:m.start()].rstrip(" -_")
                changed = True
        s = re.sub(r"\s+", " ", s).strip()
        if not changed:
            break
    return re.sub(r"\s+", " ", s).strip()


def name_similarity(a: str, b: str) -> float:
    if not a or not b:
        return 0.0
    if a == b:
        return 1.0
    return SequenceMatcher(None, a, b).ratio()


def _tokens(text: str) -> Counter:
    low = text.lower()
    words = re.findall(r"[a-z0-9_]{2,}", low)
    cjk_runs = re.findall(r"[\u4e00-\u9fff]+", low)
    grams = []
    for run in cjk_runs:
        grams.extend(run[i:i + 2] for i in range(max(0, len(run) - 1)))
    return Counter(words + grams)


SIMHASH_BITS = 63  # 用 63 位，保证能存进 SQLite 的正整数范围


def simhash(text: str) -> int:
    """63 位 SimHash；文本为空返回 0（表示「没正文可比」）。"""
    tokens = _tokens(text or "")
    if not tokens:
        return 0
    bits = [0] * SIMHASH_BITS
    for token, weight in tokens.items():
        digest = hashlib.blake2b(token.encode("utf-8"), digest_size=8).digest()
        value = int.from_bytes(digest, "big")
        for i in range(SIMHASH_BITS):
            bits[i] += weight if (value >> i) & 1 else -weight
    out = 0
    for i, weight in enumerate(bits):
        if weight > 0:
            out |= 1 << i
    return out


def text_similarity(h1: int, h2: int) -> float:
    if not h1 or not h2:
        return 0.0
    distance = bin(h1 ^ h2).count("1")
    return 1.0 - distance / float(SIMHASH_BITS)


def sha256_of(path: str) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()
