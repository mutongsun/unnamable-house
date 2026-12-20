"""抖音电脑版驱动：图像识别 + 相对坐标，模拟人工点击。

为什么不用 UIA：抖音电脑版是 Chromium 内核，UIA 树里网页内容只有一个空的
Chrome_RenderWidgetHostHWND，拿不到任何按钮；所以这里以模板匹配为主，
UIA 只用来定位窗口句柄。窗口必须以管理员权限操作。

私信抽屉有两种视图：
- 列表视图：顶部有「搜索」框（模板 list_search）
- 聊天视图：底部有输入栏与「表情」按钮（模板 smiley）
两者靠模板判定，靠「返回箭头 / 消息图标」在视图之间切换。
"""

from __future__ import annotations

import time
from typing import Dict, List, Optional, Tuple

import numpy as np

from . import winapi
from .config import TEMPLATE_DIR, Config
from .vision import (
    Match,
    chat_verify_region,
    diff_ratio,
    emoji_panel_region,
    load_templates,
    match,
    match_in_region,
    resolve_point,
)

TEMPLATE_NAMES = ["smiley", "flame", "placeholder", "send", "msg_nav", "list_search"]


class DriverError(RuntimeError):
    pass


class DouyinDriver:
    def __init__(self, cfg: Config, log) -> None:
        self.cfg = cfg
        self.log = log
        self.hwnd = None
        self.rect: Optional[winapi.Rect] = None
        self.tpl = load_templates(TEMPLATE_DIR, TEMPLATE_NAMES)

    # ---------------- 基础 ----------------

    def _reg(self, screen_region: Tuple[int, int, int, int]):
        assert self.rect is not None
        x1, y1, x2, y2 = screen_region
        return (x1 - self.rect.left, y1 - self.rect.top, x2 - self.rect.left, y2 - self.rect.top)

    def ensure_ready(self) -> winapi.Rect:
        hwnd = winapi.find_window(self.cfg.window.class_name, self.cfg.window.title)
        if not hwnd:
            raise DriverError("未找到抖音窗口，请先打开抖音电脑版并登录")
        self.hwnd = hwnd
        self.rect = winapi.activate(hwnd, maximize=True)
        # 刚恢复/最大化的那一帧可能还没画完，等界面稳定再判定
        img = None
        for _ in range(6):
            time.sleep(0.45)
            img = winapi.grab(hwnd)
            if img.std() >= 6 and (self.chat_mode(img) or self.list_mode(img)):
                return self.rect
        if img is None or img.std() < 6:
            raise DriverError("抖音界面还没渲染出来（画面几乎全黑），稍等几秒再试")
        return self.rect

    def capture(self) -> np.ndarray:
        if not self.hwnd:
            raise DriverError("窗口未就绪")
        return winapi.grab(self.hwnd)

    def _click(self, anchor_name: str) -> Tuple[int, int]:
        pt = resolve_point(self.rect, self.cfg.anchor(anchor_name))
        if not pt:
            raise DriverError("锚点「%s」尚未校准" % anchor_name)
        self._require_front()
        winapi.click(*pt)
        return pt

    def _click_image_point(self, m: Match) -> Tuple[int, int]:
        assert self.rect is not None
        self._require_front()
        pt = (self.rect.left + m.x, self.rect.top + m.y)
        winapi.click(*pt)
        return pt

    def _require_front(self) -> None:
        if not self.hwnd:
            raise DriverError("窗口未就绪")
        if not winapi.ensure_foreground(self.hwnd):
            raise DriverError("抖音窗口抢不到前台（可能被别的窗口挡住），已中止操作")

    # ---------------- 视图判定 ----------------

    def chat_mode(self, img: Optional[np.ndarray] = None) -> bool:
        """聊天视图：输入栏旁边的表情按钮可见。"""
        img = img if img is not None else self.capture()
        return match(img, self.tpl.get("smiley"), threshold=0.85) is not None

    def list_mode(self, img: Optional[np.ndarray] = None) -> bool:
        """列表视图：抽屉顶部搜索框可见。"""
        img = img if img is not None else self.capture()
        return match(img, self.tpl.get("list_search"), threshold=0.80) is not None

    def drawer_visible(self, img: Optional[np.ndarray] = None) -> bool:
        img = img if img is not None else self.capture()
        return self.chat_mode(img) or self.list_mode(img)

    # ---------------- 视图切换 ----------------

    def ensure_drawer_list(self) -> None:
        """保证私信抽屉停在「会话列表」。"""
        img = self.capture()
        if self.list_mode(img):
            return
        if self.chat_mode(img):
            self._click("chat_back")
            time.sleep(1.1)
            if self.list_mode():
                return
        self._click("msg_nav")
        time.sleep(1.7)
        img = self.capture()
        if self.list_mode(img):
            return
        if self.chat_mode(img):
            self._click("chat_back")
            time.sleep(1.1)
            if self.list_mode():
                return
        raise DriverError("打不开私信会话列表（可能未登录，或界面已改版）")

    def ensure_chat(self) -> None:
        """保证当前处于某个聊天会话里（只发当前会话模式用）。"""
        for _ in range(3):
            img = self.capture()
            if self.chat_mode(img):
                return
            time.sleep(0.5)

        self._click("msg_nav")
        time.sleep(1.7)
        if self.chat_mode():
            return
        if self.list_mode():
            # 抽屉弹到了列表页：点第一行进聊天
            self._click("first_result")
            time.sleep(1.8)
            if self.chat_mode():
                return
        raise DriverError(
            "当前不是聊天界面。请手动点开任意一个会话，或关闭「只发当前会话」并校准会话列表。"
        )

    def input_empty(self, img: Optional[np.ndarray] = None) -> bool:
        img = img if img is not None else self.capture()
        tpl = self.tpl.get("placeholder")
        if tpl is None or self.rect is None:
            return False
        region = self._reg((self.rect.right - 505, self.rect.bottom - 130,
                            self.rect.right - 370, self.rect.bottom - 62))
        return match_in_region(img, tpl, region, threshold=0.75) is not None

    # ---------------- 会话切换 ----------------

    def _ocr(self):
        """懒加载 OCR 引擎；没装就返回 None。"""
        if getattr(self, "_ocr_engine", "unset") == "unset":
            try:
                from rapidocr_onnxruntime import RapidOCR  # type: ignore

                self._ocr_engine = RapidOCR()
            except Exception:  # noqa: BLE001
                self._ocr_engine = None
        return self._ocr_engine

    def header_name(self) -> str:
        """OCR 出聊天头部显示的会话名（用于防止发错人）。"""
        engine = self._ocr()
        if engine is None or self.rect is None:
            return ""
        img = self.capture()
        region = self._reg((self.rect.right - 400, self.rect.top + 105,
                            self.rect.right - 190, self.rect.top + 172))
        x1, y1, x2, y2 = region
        crop = img[max(0, y1):max(0, y2), max(0, x1):max(0, x2)]
        if crop.size == 0:
            return ""
        result, _ = engine(crop)
        if not result:
            return ""
        return "".join((item[1] or "") for item in result).strip()

    @staticmethod
    def _name_like(a: str, b: str) -> bool:
        """宽松比对：任一方向包含，或去掉符号后有两字以上连续相同。"""
        import re

        def norm(s: str) -> str:
            # OCR 常把字母 O 认成数字 0，这里统一成 0 再比
            s = re.sub(r"[^\w\u4e00-\u9fff]", "", s or "").lower()
            return s.replace("o", "0")

        na, nb = norm(a), norm(b)
        if not na or not nb:
            return False
        if na in nb or nb in na:
            return True
        for i in range(len(na) - 1):
            if na[i:i + 2] in nb:
                return True
        return False

    def verify_conversation(self, name: str) -> Tuple[bool, str]:
        engine = self._ocr()
        if engine is None:
            return True, "未安装 OCR，跳过会话名校验"
        shown = ""
        for _ in range(2):
            shown = self.header_name()
            if self._name_like(name, shown):
                return True, shown
            time.sleep(0.5)
        return False, shown

    def open_conversation(self, name: str) -> None:
        """按名字切到指定会话：列表 → 搜索 → 第一行结果 → 聊天。"""
        if not name:
            return
        if not self.cfg.anchor("list_search").is_set():
            raise DriverError("未校准「会话搜索框」，无法按名字切换会话")
        if not (self.cfg.anchor("search_send_btn").is_set()
                or self.cfg.anchor("first_result").is_set()):
            raise DriverError("未校准「搜索结果里的发消息按钮」，无法按名字切换会话")

        self.ensure_drawer_list()
        self._click("list_search")
        time.sleep(0.35)
        winapi.type_text(name)
        time.sleep(1.6)
        # 搜索结果是「联系人 + 发消息按钮」的布局，点行本身不会进聊天，要点「发消息」
        if self.cfg.anchor("search_send_btn").is_set():
            self._click("search_send_btn")
        else:
            self._click("first_result")
        time.sleep(1.9)

        img = self.capture()
        if not self.chat_mode(img):
            raise DriverError("点了搜索结果但没进入聊天界面（可能搜不到「%s」）" % name)

        ok, shown = self.verify_conversation(name)
        if not ok:
            raise DriverError(
                "进入的会话头部显示「%s」，与目标「%s」不一致，已中止发送（防止发错人）"
                % (shown or "识别不到", name)
            )

    # ---------------- 表情面板 ----------------

    def _find_flame(self, img: np.ndarray) -> Optional[Match]:
        tpl = self.tpl.get("flame")
        if tpl is None or self.rect is None:
            return None
        return match_in_region(img, tpl, self._reg(emoji_panel_region(self.rect)), 0.88)

    def ensure_emoji_panel(self) -> Match:
        img = self.capture()
        # 面板如果已经开着，先按 ESC 收掉，保证状态干净
        if self._find_flame(img):
            winapi.press_esc()
            time.sleep(0.4)

        for attempt in range(2):
            if not self.chat_mode():
                self.ensure_chat()
            self._click("emoji_btn")
            # 面板有展开动画，轮询等它出现
            deadline = time.time() + 3.0
            while time.time() < deadline:
                time.sleep(0.4)
                img = self.capture()
                hit = self._find_flame(img)
                if hit:
                    return hit
            if attempt == 0:
                time.sleep(0.5)

        if self.cfg.anchor("emoji_tab").is_set():
            self._click("emoji_tab")
            time.sleep(0.8)
            img = self.capture()
            hit = self._find_flame(img)
            if hit:
                return hit

        assert self.rect is not None
        cx = self.rect.right - 260
        cy = self.rect.bottom - 320
        for _ in range(4):
            winapi.wheel(cx, cy, -3)
            time.sleep(0.6)
            img = self.capture()
            hit = self._find_flame(img)
            if hit:
                return hit
        for _ in range(8):
            winapi.wheel(cx, cy, 3)
            time.sleep(0.5)
            img = self.capture()
            hit = self._find_flame(img)
            if hit:
                return hit
        raise DriverError("表情面板里没有找到「续火花」火焰表情")

    # ---------------- 发送 ----------------

    def _baseline_noise(self, before: np.ndarray) -> float:
        assert self.rect is not None
        time.sleep(0.45)
        again = self.capture()
        return diff_ratio(before, again, self._reg(chat_verify_region(self.rect)))

    def verify_new_bubble(self, before: np.ndarray, noise: float) -> Tuple[bool, float]:
        assert self.rect is not None
        region = self._reg(chat_verify_region(self.rect))
        threshold = max(self.cfg.behavior.diff_threshold, noise * 2.0)
        deadline = time.time() + self.cfg.behavior.verify_timeout
        best = 0.0
        while time.time() < deadline:
            time.sleep(0.55)
            img = self.capture()
            d = diff_ratio(before, img, region)
            best = max(best, d)
            if d >= threshold:
                return True, d
        return False, best

    def send(self, method: str = "emoji", text: str = "", target: str = "") -> Dict:
        assert self.rect is not None
        if target:
            self.open_conversation(target)
        else:
            self.ensure_chat()

        before = self.capture()
        noise = self._baseline_noise(before)

        if method == "emoji":
            hit = self.ensure_emoji_panel()
            self._click_image_point(hit)  # 点表情即发送
            time.sleep(1.0)
            img = self.capture()
            if not self.input_empty(img):
                # 这一版只是把表情插进了输入框（占位文字消失），补一次发送
                try:
                    self._click("send_btn")
                except DriverError:
                    winapi.press_enter()
                time.sleep(0.6)
            else:
                # 已经直接发出去了；收起仍然开着的表情面板，避免影响下一步判定
                winapi.press_esc()
                time.sleep(0.3)
        else:
            self._click("input_box")
            time.sleep(0.4)
            winapi.type_text(text or "续火花～")
            time.sleep(0.35)
            try:
                self._click("send_btn")
            except DriverError:
                winapi.press_enter()
            time.sleep(0.7)

        ok, ratio = self.verify_new_bubble(before, noise)
        note = "已确认出现新气泡" if ok else "未确认到新气泡"
        return {"ok": ok, "ratio": round(ratio, 4), "note": note, "method": method}

    # ---------------- 扫描 ----------------

    def scan_candidates(self) -> List[str]:
        """扫描私信会话列表里的名字（需要 OCR 依赖）。"""
        self.ensure_drawer_list()
        img = self.capture()

        try:
            from rapidocr_onnxruntime import RapidOCR  # type: ignore
        except Exception as exc:  # noqa: BLE001
            raise DriverError(
                "扫描需要 OCR 依赖，请先执行：pip install rapidocr-onnxruntime\n(%s)" % exc
            ) from exc

        assert self.rect is not None
        x1 = self.rect.right - 560
        y1 = self.rect.top + 250
        y2 = self.rect.bottom - 30
        crop = img[max(0, y1 - self.rect.top): max(0, y2 - self.rect.top),
                   max(0, x1 - self.rect.left): img.shape[1]]

        engine = RapidOCR()
        result, _elapse = engine(crop)
        names: List[str] = []
        if result:
            for item in result:
                text = (item[1] or "").strip()
                if not text or len(text) < 2:
                    continue
                if text.isdigit() or text in ("刚刚", "昨天", "今天"):
                    continue
                names.append(text)
        return names
