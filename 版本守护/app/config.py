"""配置模型：监控文件夹、归组规则、调度与行为。

所有配置都在本地 data/config.json，不上传任何内容。
"""

from __future__ import annotations

import json
import os
import shutil
import sys
import time
from dataclasses import asdict, dataclass, field, fields
from typing import Any, Dict, List, Optional

FROZEN = bool(getattr(sys, "frozen", False))
if FROZEN:
    APP_DIR = os.path.dirname(os.path.abspath(sys.executable))
    ASSETS_DIR = os.path.join(getattr(sys, "_MEIPASS", APP_DIR), "assets")
else:
    APP_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    ASSETS_DIR = os.path.join(APP_DIR, "assets")

HOME_DIR = os.environ.get("VERSIONGUARD_HOME") or APP_DIR
DATA_DIR = os.path.join(HOME_DIR, "data")
LOG_DIR = os.path.join(DATA_DIR, "logs")
CONFIG_PATH = os.path.join(DATA_DIR, "config.json")
DB_PATH = os.path.join(DATA_DIR, "state.db")


def _now() -> str:
    return time.strftime("%Y-%m-%d %H:%M:%S")


def _dataclass_from(cls, raw: Dict[str, Any]):
    """只取 dataclass 认识的字段：老配置或手改多出的未知字段不会让加载崩溃。"""
    names = {f.name for f in fields(cls)}
    return cls(**{k: v for k, v in raw.items() if k in names})


@dataclass
class Folder:
    id: str
    path: str
    label: str = ""
    enabled: bool = True
    created: str = ""


@dataclass
class GroupCfg:
    """归组规则：名字像、内容像、时间挨着，三者组合判断。"""

    name_sim: float = 0.82  # 文件名归一化后的相似度门槛
    text_sim: float = 0.55  # 正文相似度（SimHash）
    time_window_h: int = 72  # 修改时间窗口（小时）
    max_depth: int = 3  # 文件夹递归深度
    max_text_mb: int = 8  # 超过这个大小的文件不抽正文


@dataclass
class ScheduleCfg:
    enabled: bool = True
    interval_min: int = 5


@dataclass
class BehaviorCfg:
    notify_tray: bool = True
    restore_tag: str = "_恢复"  # 恢复副本的文件名后缀


@dataclass
class Config:
    folders: List[Folder] = field(default_factory=list)
    group: GroupCfg = field(default_factory=GroupCfg)
    schedule: ScheduleCfg = field(default_factory=ScheduleCfg)
    behavior: BehaviorCfg = field(default_factory=BehaviorCfg)

    # ---------- 读写 ----------

    @staticmethod
    def demo() -> "Config":
        """首次启动：给一个停用的示例目录，避免一上来就扫全盘。"""
        downloads = os.path.join(os.path.expanduser("~"), "Downloads")
        return Config(
            folders=[
                Folder(id="f1", path=downloads, label="下载目录（示例）", enabled=False, created=_now())
            ]
        )

    @classmethod
    def load(cls, path: str = CONFIG_PATH) -> "Config":
        if not os.path.exists(path):
            cfg = cls.demo()
            cfg.save(path)
            return cfg
        try:
            with open(path, "r", encoding="utf-8") as f:
                raw: Dict[str, Any] = json.load(f)
            if not isinstance(raw, dict):
                raise ValueError("配置不是 JSON 对象")
        except (OSError, ValueError):
            # 配置损坏：原文件另存 .bad 备份，回退示例配置，保证程序能启动
            try:
                shutil.copyfile(path, path + ".bad")
            except OSError:
                pass
            cfg = cls.demo()
            cfg.save(path)
            return cfg
        cfg = cls()
        folders = []
        for item in raw.get("folders", []):
            if isinstance(item, dict) and item.get("id") and item.get("path"):
                folders.append(_dataclass_from(Folder, item))
        cfg.folders = folders
        if isinstance(raw.get("group"), dict):
            cfg.group = _dataclass_from(GroupCfg, raw["group"])
        if isinstance(raw.get("schedule"), dict):
            cfg.schedule = _dataclass_from(ScheduleCfg, raw["schedule"])
        if isinstance(raw.get("behavior"), dict):
            cfg.behavior = _dataclass_from(BehaviorCfg, raw["behavior"])
        return cfg

    def save(self, path: str = CONFIG_PATH) -> None:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        data = {
            "folders": [asdict(f) for f in self.folders],
            "group": asdict(self.group),
            "schedule": asdict(self.schedule),
            "behavior": asdict(self.behavior),
        }
        # 先写临时文件再替换，程序中途退出也不会把原配置截断成半个 JSON
        tmp = path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
        os.replace(tmp, path)

    # ---------- 查询 ----------

    def enabled_folders(self) -> List[Folder]:
        return [f for f in self.folders if f.enabled and f.path]

    def folder(self, folder_id: str) -> Optional[Folder]:
        for f in self.folders:
            if f.id == folder_id:
                return f
        return None

    def next_folder_id(self) -> str:
        used = {f.id for f in self.folders}
        idx = 1
        while "f%d" % idx in used:
            idx += 1
        return "f%d" % idx
