"""版本对比：Word/PPT 按段落、代码按行，输出可直接渲染的差异行。"""

from __future__ import annotations

import difflib
from typing import Any, Dict, List

from .docio import extract_text

MAX_ROWS = 1600
MAX_LINES = 4000  # 单边最多比对这么多行，避免超大文本让 SequenceMatcher 卡住请求


def diff_files(path_a: str, path_b: str, max_bytes: int = 8 * 1024 * 1024) -> Dict[str, Any]:
    text_a, kind_a = extract_text(path_a, max_bytes=max_bytes)
    text_b, kind_b = extract_text(path_b, max_bytes=max_bytes)
    names = [path_a, path_b]

    if not text_a and not text_b:
        return {
            "kind": "",
            "names": names,
            "rows": [],
            "truncated": False,
            "stats": {"added": 0, "removed": 0, "changed": 0},
            "error": "这两个文件都抽不出正文（PDF、老版 .doc/.ppt 目前不支持对比），只能靠文件名和时间归组",
        }

    all_a = text_a.splitlines()
    all_b = text_b.splitlines()
    lines_a, lines_b = all_a[:MAX_LINES], all_b[:MAX_LINES]
    line_cut = len(all_a) > MAX_LINES or len(all_b) > MAX_LINES
    matcher = difflib.SequenceMatcher(None, lines_a, lines_b, autojunk=False)

    rows: List[Dict[str, str]] = []
    added = removed = changed = 0
    truncated = line_cut

    for tag, i1, i2, j1, j2 in matcher.get_opcodes():
        if tag == "equal":
            for k in range(i1, i2):
                rows.append({"t": "eq", "text": lines_a[k]})
        elif tag == "delete":
            for k in range(i1, i2):
                rows.append({"t": "del", "text": lines_a[k]})
            removed += i2 - i1
        elif tag == "insert":
            for k in range(j1, j2):
                rows.append({"t": "add", "text": lines_b[k]})
            added += j2 - j1
        else:  # replace：一对一算改写，多出来的算新增/删除
            pairs = min(i2 - i1, j2 - j1)
            changed += pairs
            for k in range(pairs):
                rows.append({"t": "del", "text": lines_a[i1 + k]})
                rows.append({"t": "add", "text": lines_b[j1 + k]})
            for k in range(pairs, i2 - i1):
                rows.append({"t": "del", "text": lines_a[i1 + k]})
                removed += 1
            for k in range(pairs, j2 - j1):
                rows.append({"t": "add", "text": lines_b[j1 + k]})
                added += 1
        if len(rows) > MAX_ROWS:
            truncated = True
            rows = rows[:MAX_ROWS]
            break

    return {
        "kind": kind_a or kind_b,
        "names": names,
        "rows": rows,
        "truncated": truncated,
        "stats": {"added": added, "removed": removed, "changed": changed},
        "lines": [len(all_a), len(all_b)],
        "lineLimit": MAX_LINES if line_cut else 0,
    }
