"""配置模型：锚点、名单、调度、安全策略。

所有坐标都存成「相对窗口右边缘 / 上或下边缘的偏移」，这样窗口宽度变化时
（抖音左侧内容区会随宽度伸缩，但右侧私信抽屉是固定宽度）坐标依然有效。
"""

from __future__ import annotations

import json
import os
import shutil
import sys
from dataclasses import asdict, dataclass, field, fields
from typing import Any, Dict, List, Optional

# 打包成 exe 后：资源在临时解包目录，数据要写在 exe 同级的 data/
FROZEN = bool(getattr(sys, "frozen", False))
if FROZEN:
    APP_DIR = os.path.dirname(os.path.abspath(sys.executable))
    ASSETS_DIR = os.path.join(getattr(sys, "_MEIPASS", APP_DIR), "assets")
else:
    APP_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    ASSETS_DIR = os.path.join(APP_DIR, "assets")

DATA_DIR = os.path.join(APP_DIR, "data")
TEMPLATE_DIR = os.path.join(ASSETS_DIR, "templates")
LOG_DIR = os.path.join(DATA_DIR, "logs")
CONFIG_PATH = os.path.join(DATA_DIR, "config.json")
DB_PATH = os.path.join(DATA_DIR, "state.db")

ANCHOR_LABELS = {
    "msg_nav": "顶部「消息」入口（打开私信抽屉）",
    "chat_back": "聊天视图左上角「‹」返回箭头（回到会话列表）",
    "list_search": "会话列表顶部的「搜索」框",
    "first_result": "搜索结果的第一行会话",
    "search_send_btn": "搜索结果里的「发消息」按钮（真正进入聊天）",
    "panel_close": "私信抽屉右上角「✕」关闭",
    "input_box": "聊天输入框（发送消息处）",
    "emoji_btn": "输入栏右侧「表情」按钮（笑脸）",
    "send_btn": "输入栏右侧「发送」按钮",
    "flame_emoji": "表情面板里的「续火花」火焰表情（兜底坐标）",
    "emoji_tab": "表情面板底部「表情」标签页（可选）",
}


@dataclass
class Anchor:
    x: Optional[int] = None
    y: Optional[int] = None
    origin: str = "right-bottom"  # right-bottom | right-top

    def is_set(self) -> bool:
        return self.x is not None and self.y is not None


@dataclass
class Target:
    name: str
    kind: str = "friend"  # friend | group
    method: str = "emoji"  # emoji | text
    text: str = "续火花～"
    enabled: bool = True
    sparks: int = 0  # 火花天数，仅展示用；扫描到可选填


@dataclass
class WindowCfg:
    class_name: str = "Chrome_WidgetWin_1"
    title: str = "抖音"


@dataclass
class ScheduleCfg:
    enabled: bool = True
    times: List[str] = field(default_factory=lambda: ["09:30"])
    random_delay: List[float] = field(default_factory=lambda: [2.5, 7.0])
    max_per_round: int = 30
    catch_up: bool = True  # 错过当天后是否补发
    idle_wait: int = 15  # 到点后在用的电脑等多久空闲


@dataclass
class SafetyCfg:
    consecutive_fail_stop: int = 3
    stop_on_window_lost: bool = True


@dataclass
class BehaviorCfg:
    only_current_chat: bool = True
    verify_timeout: float = 8.0
    diff_threshold: float = 0.012
    dry_run: bool = False
    default_method: str = "emoji"  # emoji | text
    default_text: str = "续火花"
    autostart: bool = False


def _dataclass_from(cls, raw: Dict[str, Any]):
    """只取 dataclass 认识的字段：手改/老版本多出的未知字段不会让加载崩溃。"""
    names = {f.name for f in fields(cls)}
    return cls(**{k: v for k, v in raw.items() if k in names})


@dataclass
class Config:
    window: WindowCfg = field(default_factory=WindowCfg)
    reference: Dict[str, int] = field(default_factory=lambda: {"width": 2582, "height": 1550})
    anchors: Dict[str, Anchor] = field(default_factory=dict)
    targets: List[Target] = field(default_factory=list)
    schedule: ScheduleCfg = field(default_factory=ScheduleCfg)
    safety: SafetyCfg = field(default_factory=SafetyCfg)
    behavior: BehaviorCfg = field(default_factory=BehaviorCfg)

    # ---------- 读写 ----------

    @staticmethod
    def default_anchors() -> Dict[str, Anchor]:
        return {
            "msg_nav": Anchor(438, 38, "right-top"),
            "chat_back": Anchor(513, 134, "right-top"),
            "list_search": Anchor(315, 221, "right-top"),
            "first_result": Anchor(322, 297, "right-top"),
            "search_send_btn": Anchor(106, 363, "right-top"),
            "panel_close": Anchor(61, 135, "right-top"),
            "input_box": Anchor(432, 82, "right-bottom"),
            "emoji_btn": Anchor(156, 82, "right-bottom"),
            "send_btn": Anchor(96, 82, "right-bottom"),
            "flame_emoji": Anchor(453, 442, "right-bottom"),
            "emoji_tab": Anchor(None, None, "right-bottom"),
        }

    @classmethod
    def load(cls, path: str = CONFIG_PATH) -> "Config":
        if not os.path.exists(path):
            cfg = cls()
            cfg.anchors = cls.default_anchors()
            cfg.save(path)
            return cfg
        try:
            with open(path, "r", encoding="utf-8") as f:
                raw: Dict[str, Any] = json.load(f)
            if not isinstance(raw, dict):
                raise ValueError("配置不是 JSON 对象")
        except (OSError, ValueError):
            # 配置损坏：原文件另存 .bad 备份，回退默认配置，避免程序起不来
            try:
                shutil.copyfile(path, path + ".bad")
            except OSError:
                pass
            cfg = cls()
            cfg.anchors = cls.default_anchors()
            cfg.save(path)
            return cfg

        cfg = cls()
        if isinstance(raw.get("window"), dict):
            cfg.window = _dataclass_from(WindowCfg, raw["window"])
        if isinstance(raw.get("reference"), dict):
            cfg.reference = raw["reference"]
        anchors = cls.default_anchors()
        if isinstance(raw.get("anchors"), dict):
            for name, val in raw["anchors"].items():
                if not isinstance(val, dict):
                    continue
                anchors[name] = Anchor(
                    x=val.get("x"), y=val.get("y"), origin=val.get("origin", "right-bottom")
                )
        cfg.anchors = anchors
        targets = []
        for t in raw.get("targets", []) if isinstance(raw.get("targets"), list) else []:
            if isinstance(t, dict) and t.get("name"):
                targets.append(_dataclass_from(Target, t))
        cfg.targets = targets
        if isinstance(raw.get("schedule"), dict):
            cfg.schedule = _dataclass_from(ScheduleCfg, raw["schedule"])
        if isinstance(raw.get("safety"), dict):
            cfg.safety = _dataclass_from(SafetyCfg, raw["safety"])
        if isinstance(raw.get("behavior"), dict):
            cfg.behavior = _dataclass_from(BehaviorCfg, raw["behavior"])
        return cfg

    def save(self, path: str = CONFIG_PATH) -> None:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        data = {
            "window": asdict(self.window),
            "reference": self.reference,
            "anchors": {k: asdict(v) for k, v in self.anchors.items()},
            "targets": [asdict(t) for t in self.targets],
            "schedule": asdict(self.schedule),
            "safety": asdict(self.safety),
            "behavior": asdict(self.behavior),
        }
        # 先写临时文件再替换，中途崩溃不会把原配置截断成半个 JSON
        tmp = path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
        os.replace(tmp, path)

    # ---------- 查询 ----------

    def anchor(self, name: str) -> Anchor:
        return self.anchors.get(name, Anchor())

    def missing_anchors(self, names: List[str]) -> List[str]:
        return [n for n in names if not self.anchor(n).is_set()]


def merge_for_save(
    disk: "Config",
    ui: "Config",
    times_dirty: bool = False,
    loaded_names: Optional[set] = None,
) -> "Config":
    """桌面保存时，以磁盘上的最新配置为底，只覆盖桌面界面真正管理的字段。

    - 网页端独有的字段（catch_up / idle_wait / default_method / default_text /
      autostart）与锚点配置，一律保留磁盘值，不会被桌面内存里的旧副本冲掉。
    - 时间点只有在桌面上真正改过（times_dirty）时才覆盖，否则保留磁盘上网页刚改的值。
    - 名单按「差集」推断意图：`loaded_names` 是桌面表格加载时的名字集合，
      加载后有、现在没有 = 用户删了；加载时没有、现在有 = 用户加了；
      其余同名行只覆盖启用/方式/文字/类型，网页新增的对象和 sparks 都保留。
    """
    merged = disk

    merged.schedule.enabled = ui.schedule.enabled
    merged.schedule.max_per_round = ui.schedule.max_per_round
    merged.schedule.random_delay = list(ui.schedule.random_delay)
    if times_dirty or not disk.schedule.times:
        merged.schedule.times = list(ui.schedule.times)

    merged.behavior.only_current_chat = ui.behavior.only_current_chat
    merged.behavior.verify_timeout = ui.behavior.verify_timeout
    merged.behavior.diff_threshold = ui.behavior.diff_threshold
    merged.safety.consecutive_fail_stop = ui.safety.consecutive_fail_stop

    ui_map = {t.name: t for t in ui.targets}
    disk_map = {t.name: t for t in disk.targets}
    loaded = set(loaded_names) if loaded_names is not None else set(ui_map)
    deleted = loaded - set(ui_map)

    result: List[Target] = []
    for t in disk.targets:
        if t.name in deleted:
            continue
        u = ui_map.get(t.name)
        if u is not None:
            t.enabled = u.enabled
            t.method = u.method
            t.text = u.text
            t.kind = u.kind
        result.append(t)

    for name, u in ui_map.items():
        if name not in disk_map:
            result.append(u)
    merged.targets = result
    return merged
