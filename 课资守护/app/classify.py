"""资料分类：按文件名判断是哪一类课程资料。"""

from __future__ import annotations

from typing import List, Tuple

# 顺序有意义：先命中更具体的类别（考试 / 实验），最后才是泛泛的课件
RULES: List[Tuple[str, Tuple[str, ...]]] = [
    ("考试通知", ("考试", "考场", "监考", "补考", "重修", "调课", "安排表", "日程", "通知")),
    ("实验", ("实验", "上机", "lab", "实训")),
    ("作业", ("作业", "习题", "练习", "任务书", "报告模板", "提交要求", "论文要求")),
    ("参考资料", ("复习", "提纲", "总结", "参考", "真题", "笔记", "资料", "答案")),
    ("课件", ("课件", "讲义", "ppt", "lecture", "slide", "第", "章", "ch")),
]

DEFAULT_KIND = "课件"

# 明显是通知类、但又不属于某门课的资料时，落到这里
NOTICE_KINDS = ("考试通知",)


def classify(name: str) -> str:
    low = (name or "").lower()
    for kind, words in RULES:
        for w in words:
            if w in low:
                return kind
    return DEFAULT_KIND


def is_notice(kind: str) -> bool:
    return kind in NOTICE_KINDS
