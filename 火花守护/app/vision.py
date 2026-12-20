"""图像识别：模板匹配、区域差分、锚点换算。"""

from __future__ import annotations

import os
from dataclasses import dataclass
from typing import Dict, Optional, Tuple

import cv2
import numpy as np

from . import winapi


@dataclass
class Match:
    x: int  # 匹配中心在「窗口截图」中的横坐标
    y: int
    score: float


def imread(path: str) -> Optional[np.ndarray]:
    if not os.path.exists(path):
        return None
    buf = np.fromfile(path, dtype=np.uint8)
    img = cv2.imdecode(buf, cv2.IMREAD_COLOR)
    return img


def to_gray(img: np.ndarray) -> np.ndarray:
    if img.ndim == 2:
        return img
    return cv2.cvtColor(img, cv2.COLOR_RGB2GRAY)


def load_templates(dir_path: str, names) -> Dict[str, np.ndarray]:
    out: Dict[str, np.ndarray] = {}
    for name in names:
        tpl = imread(os.path.join(dir_path, name + ".png"))
        if tpl is not None:
            out[name] = to_gray(tpl)
    return out


def match(img: np.ndarray, tpl: np.ndarray, threshold: float = 0.85) -> Optional[Match]:
    """在整窗截图里找模板，返回中心坐标（截图坐标系）。"""
    if tpl is None or img is None:
        return None
    gray = to_gray(img)
    if gray.shape[0] < tpl.shape[0] or gray.shape[1] < tpl.shape[1]:
        return None
    res = cv2.matchTemplate(gray, tpl, cv2.TM_CCOEFF_NORMED)
    _mn, mx, _ml, loc = cv2.minMaxLoc(res)
    if mx < threshold:
        return None
    cx = loc[0] + tpl.shape[1] // 2
    cy = loc[1] + tpl.shape[0] // 2
    return Match(int(cx), int(cy), float(mx))


def match_in_region(
    img: np.ndarray, tpl: np.ndarray, region: Tuple[int, int, int, int], threshold: float = 0.85
) -> Optional[Match]:
    """限定区域匹配。region 为 (x1, y1, x2, y2)，返回截图坐标系中心。"""
    x1, y1, x2, y2 = _clamp_region(region, img.shape[1], img.shape[0])
    if x2 - x1 < tpl.shape[1] or y2 - y1 < tpl.shape[0]:
        return None
    sub = to_gray(img)[y1:y2, x1:x2]
    res = cv2.matchTemplate(sub, tpl, cv2.TM_CCOEFF_NORMED)
    _mn, mx, _ml, loc = cv2.minMaxLoc(res)
    if mx < threshold:
        return None
    return Match(int(x1 + loc[0] + tpl.shape[1] // 2), int(y1 + loc[1] + tpl.shape[0] // 2), float(mx))


def diff_ratio(a: np.ndarray, b: np.ndarray, region: Tuple[int, int, int, int]) -> float:
    """两个截图中指定区域的平均差异（0~1）。用来判断是否出现了新气泡。"""
    x1, y1, x2, y2 = _clamp_region(region, a.shape[1], a.shape[0])
    if x2 <= x1 or y2 <= y1:
        return 0.0
    ga = to_gray(a)[y1:y2, x1:x2].astype(np.int16)
    gb = to_gray(b)[y1:y2, x1:x2].astype(np.int16)
    if ga.shape != gb.shape:
        return 1.0
    return float(np.abs(ga - gb).mean() / 255.0)


def _clamp_region(region, width: int, height: int):
    x1, y1, x2, y2 = region
    x1 = max(0, min(int(x1), width))
    y1 = max(0, min(int(y1), height))
    x2 = max(0, min(int(x2), width))
    y2 = max(0, min(int(y2), height))
    return x1, y1, x2, y2


def resolve_point(rect: winapi.Rect, anchor) -> Optional[Tuple[int, int]]:
    """把「相对右边缘/上或下边缘」的锚点换算成屏幕坐标。"""
    if anchor is None or not anchor.is_set():
        return None
    if anchor.origin == "right-top":
        return rect.right - int(anchor.x), rect.top + int(anchor.y)
    return rect.right - int(anchor.x), rect.bottom - int(anchor.y)


def anchor_from_point(rect: winapi.Rect, sx: int, sy: int, origin: str) -> Tuple[int, int]:
    """屏幕坐标反算锚点偏移（校准用）。"""
    if origin == "right-top":
        return rect.right - int(sx), int(sy) - rect.top
    return rect.right - int(sx), rect.bottom - int(sy)


def chat_verify_region(rect: winapi.Rect) -> Tuple[int, int, int, int]:
    """新气泡判定区域：私信抽屉底部一块（最近消息出现的地方）。"""
    return (rect.right - 500, rect.bottom - 620, rect.right - 8, rect.bottom - 150)


def emoji_panel_region(rect: winapi.Rect) -> Tuple[int, int, int, int]:
    return (rect.right - 500, rect.bottom - 520, rect.right - 8, rect.bottom - 110)
