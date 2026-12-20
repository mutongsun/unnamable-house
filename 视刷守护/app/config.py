"""配置模型：学习通登录态、监控课程、检查节奏与连播行为。

所有配置都在本地 data/config.json，不上传任何内容。
"""

from __future__ import annotations

import json
import os
import sys
import time
from dataclasses import asdict, dataclass, field
from typing import Any, Dict, List, Optional

FROZEN = bool(getattr(sys, "frozen", False))
if FROZEN:
    APP_DIR = os.path.dirname(os.path.abspath(sys.executable))
    ASSETS_DIR = os.path.join(getattr(sys, "_MEIPASS", APP_DIR), "assets")
else:
    APP_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    ASSETS_DIR = os.path.join(APP_DIR, "assets")

HOME_DIR = os.environ.get("VIDEOGUARD_HOME") or APP_DIR
DATA_DIR = os.path.join(HOME_DIR, "data")
LOG_DIR = os.path.join(DATA_DIR, "logs")
CONFIG_PATH = os.path.join(DATA_DIR, "config.json")
DB_PATH = os.path.join(DATA_DIR, "state.db")


def _now() -> str:
    return time.strftime("%Y-%m-%d %H:%M:%S")


@dataclass
class Course:
    id: str
    name: str
    url: str
    enabled: bool = True
    created: str = ""


@dataclass
class ScheduleCfg:
    enabled: bool = True
    interval_min: int = 10  # 不开连播时，多久自动刷新一次任务点状态


@dataclass
class BehaviorCfg:
    auto_next: bool = True  # 看完当前一节后自动打开下一个未完成章节
    poll_sec: int = 30  # 连播时多久查一次「这节看完没有」
    notify_tray: bool = True


@dataclass
class Config:
    cookie: str = ""  # 学习通登录态，只存本机
    courses: List[Course] = field(default_factory=list)
    schedule: ScheduleCfg = field(default_factory=ScheduleCfg)
    behavior: BehaviorCfg = field(default_factory=BehaviorCfg)

    # ---------- 读写 ----------

    @staticmethod
    def demo() -> "Config":
        """首次启动：空课程列表，等用户自己粘章节页地址，不预置任何假数据。"""
        return Config()

    @classmethod
    def load(cls, path: str = CONFIG_PATH) -> "Config":
        if not os.path.exists(path):
            cfg = cls.demo()
            cfg.save(path)
            return cfg
        with open(path, "r", encoding="utf-8") as f:
            raw: Dict[str, Any] = json.load(f)
        cfg = cls()
        cfg.cookie = str(raw.get("cookie") or "")
        cfg.courses = [Course(**c) for c in raw.get("courses", [])]
        if raw.get("schedule"):
            cfg.schedule = ScheduleCfg(**raw["schedule"])
        if raw.get("behavior"):
            cfg.behavior = BehaviorCfg(**raw["behavior"])
        return cfg

    def save(self, path: str = CONFIG_PATH) -> None:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        data = {
            "cookie": self.cookie,
            "courses": [asdict(c) for c in self.courses],
            "schedule": asdict(self.schedule),
            "behavior": asdict(self.behavior),
        }
        with open(path, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)

    # ---------- 查询 ----------

    def enabled_courses(self) -> List[Course]:
        return [c for c in self.courses if c.enabled and c.url]

    def course(self, course_id: str) -> Optional[Course]:
        for c in self.courses:
            if c.id == course_id:
                return c
        return None

    def next_course_id(self) -> str:
        used = {c.id for c in self.courses}
        idx = 1
        while "c%d" % idx in used:
            idx += 1
        return "c%d" % idx
