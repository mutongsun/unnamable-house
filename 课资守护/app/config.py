"""配置模型：课资库位置、课程名单、监控源、调度与行为。

所有配置都在本地 data/config.json，不上传任何内容。
"""

from __future__ import annotations

import json
import os
import sys
import time
from dataclasses import asdict, dataclass, field
from typing import Any, Dict, List

FROZEN = bool(getattr(sys, "frozen", False))
if FROZEN:
    APP_DIR = os.path.dirname(os.path.abspath(sys.executable))
    ASSETS_DIR = os.path.join(getattr(sys, "_MEIPASS", APP_DIR), "assets")
else:
    APP_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    ASSETS_DIR = os.path.join(APP_DIR, "assets")

# 数据目录：打包版若经英文目录联接启动，用环境变量指回真实安装目录
HOME_DIR = os.environ.get("COURSEGUARD_HOME") or APP_DIR
DATA_DIR = os.path.join(HOME_DIR, "data")
LOG_DIR = os.path.join(DATA_DIR, "logs")
CONFIG_PATH = os.path.join(DATA_DIR, "config.json")
DB_PATH = os.path.join(DATA_DIR, "state.db")
DEFAULT_LIBRARY = os.path.join(HOME_DIR, "课资库")

SOURCE_LABELS = {
    "folder": "本地文件夹",
    "web": "教务 / 公告页",
    "chaoxing": "学习通任务点",
}

KIND_ORDER = ["课件", "作业", "实验", "考试通知", "参考资料", "其他"]


@dataclass
class Course:
    name: str
    enabled: bool = True
    keywords: List[str] = field(default_factory=list)
    teacher: str = ""


@dataclass
class Source:
    id: str
    kind: str = "folder"  # folder | web | chaoxing
    course: str = ""
    label: str = ""
    path: str = ""
    url: str = ""
    enabled: bool = True
    keywords: List[str] = field(default_factory=list)
    cookie: str = ""  # 学习通任务点页需要登录态时由用户自己粘贴，只存本机
    watch_courses: List[str] = field(default_factory=list)  # 学习通白名单，空=全部课程
    created: str = ""


@dataclass
class ScheduleCfg:
    enabled: bool = True
    interval_min: int = 10  # 每多少分钟扫一次
    max_depth: int = 3  # 本地目录递归深度
    check_web: bool = True  # 是否顺带检查公告页
    skip_temp: bool = True  # 跳过下载中的临时文件


@dataclass
class BehaviorCfg:
    copy_mode: str = "copy"  # copy | move
    rename_with_date: bool = False  # 归档时是否加日期前缀
    notify_tray: bool = True
    quiet_hours: List[int] = field(default_factory=lambda: [23, 8])


def _now() -> str:
    return time.strftime("%Y-%m-%d %H:%M:%S")


@dataclass
class Config:
    library: str = DEFAULT_LIBRARY
    semester: str = "2026春"
    courses: List[Course] = field(default_factory=list)
    sources: List[Source] = field(default_factory=list)
    schedule: ScheduleCfg = field(default_factory=ScheduleCfg)
    behavior: BehaviorCfg = field(default_factory=BehaviorCfg)
    debug_save_html: bool = False  # 调试：把抓到的网页存到 data/debug/

    # ---------- 读写 ----------

    @staticmethod
    def demo() -> "Config":
        """首次启动的示例配置：一门课 + 一个本地目录源，路径指向系统下载目录。"""
        downloads = os.path.join(os.path.expanduser("~"), "Downloads")
        return Config(
            courses=[
                Course(name="高等数学", keywords=["高数", "数学"]),
                Course(name="数据结构", keywords=["数据结构", "ds"]),
            ],
            sources=[
                Source(
                    id="s1",
                    kind="folder",
                    course="高等数学",
                    label="下载目录（示例）",
                    path=downloads,
                    enabled=False,
                    created=_now(),
                )
            ],
        )

    @classmethod
    def load(cls, path: str = CONFIG_PATH) -> "Config":
        if not os.path.exists(path):
            cfg = cls.demo()
            cfg.save(path)
            return cfg
        with open(path, "r", encoding="utf-8") as f:
            raw: Dict[str, Any] = json.load(f)

        cfg = cls()
        cfg.library = raw.get("library") or DEFAULT_LIBRARY
        cfg.semester = raw.get("semester") or cfg.semester
        cfg.courses = [Course(**c) for c in raw.get("courses", [])]
        cfg.sources = [Source(**s) for s in raw.get("sources", [])]
        if raw.get("schedule"):
            cfg.schedule = ScheduleCfg(**raw["schedule"])
        if raw.get("behavior"):
            cfg.behavior = BehaviorCfg(**raw["behavior"])
        cfg.debug_save_html = bool(raw.get("debug_save_html", False))
        return cfg

    def save(self, path: str = CONFIG_PATH) -> None:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        data = {
            "library": self.library,
            "semester": self.semester,
            "courses": [asdict(c) for c in self.courses],
            "sources": [asdict(s) for s in self.sources],
            "schedule": asdict(self.schedule),
            "behavior": asdict(self.behavior),
            "debug_save_html": self.debug_save_html,
        }
        with open(path, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)

    # ---------- 查询 ----------

    def course(self, name: str) -> Course:
        for c in self.courses:
            if c.name == name:
                return c
        return None  # type: ignore[return-value]

    def course_names(self) -> List[str]:
        return [c.name for c in self.courses]

    def enabled_sources(self) -> List[Source]:
        return [s for s in self.sources if s.enabled and s.kind in SOURCE_LABELS]

    def guess_course(self, text: str) -> str:
        """按课程关键词从文件名/标题里猜课程，猜不到返回空串。"""
        low = text.lower()
        for c in self.courses:
            if c.name and c.name.lower() in low:
                return c.name
            for kw in c.keywords:
                if kw and kw.lower() in low:
                    return c.name
        return ""

    def next_source_id(self) -> str:
        used = {s.id for s in self.sources}
        idx = 1
        while "s%d" % idx in used:
            idx += 1
        return "s%d" % idx

    def library_sub(self, *parts: str) -> str:
        """课资库下的子目录：课资库/学期/课程/类型。"""
        return os.path.join(self.library, self.semester, *[p for p in parts if p])
