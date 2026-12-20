"""Windows 层封装：窗口查找 / 激活 / 截图 / 鼠标键盘。

抖音电脑版以较高权限运行，本工具必须以管理员身份启动，否则
SetWindowPos / PrintWindow / UIA 全部会被 UIPI 拒绝。
"""

from __future__ import annotations

import ctypes
import os
import sys
import time
from dataclasses import dataclass

import numpy as np
import win32api
import win32clipboard
import win32con
import win32gui
import win32ui

# 与抖音窗口同分辨率取图，避免 DPI 缩放导致的坐标错位
try:
    ctypes.windll.shcore.SetProcessDpiAwareness(2)
except Exception:  # noqa: BLE001
    try:
        ctypes.windll.user32.SetProcessDPIAware()
    except Exception:  # noqa: BLE001
        pass

PW_RENDERFULLCONTENT = 0x00000002


class WindowError(RuntimeError):
    pass


@dataclass
class Rect:
    left: int
    top: int
    right: int
    bottom: int

    @property
    def width(self) -> int:
        return self.right - self.left

    @property
    def height(self) -> int:
        return self.bottom - self.top


def is_admin() -> bool:
    try:
        return bool(ctypes.windll.shell32.IsUserAnAdmin())
    except Exception:  # noqa: BLE001
        return False


def relaunch_as_admin() -> bool:
    """以管理员身份重启自己。成功后当前进程应立即退出。"""
    try:
        params = " ".join('"%s"' % a if " " in a else a for a in sys.argv)
        rc = ctypes.windll.shell32.ShellExecuteW(
            None, "runas", sys.executable, params, os.getcwd(), 1
        )
        return int(rc) > 32
    except Exception:  # noqa: BLE001
        return False


def find_window(class_name: str = "Chrome_WidgetWin_1", title: str = "抖音"):
    found = []

    def _cb(hwnd, _):
        try:
            if win32gui.GetClassName(hwnd) != class_name:
                return
            if win32gui.GetWindowText(hwnd) != title:
                return
            if not win32gui.IsWindowVisible(hwnd):
                return
            found.append(hwnd)
        except Exception:  # noqa: BLE001
            pass

    win32gui.EnumWindows(_cb, None)
    return found[0] if found else None


def window_rect(hwnd) -> Rect:
    l, t, r, b = win32gui.GetWindowRect(hwnd)
    return Rect(l, t, r, b)


def ensure_foreground(hwnd, tries: int = 5) -> bool:
    """把窗口真正抢到前台。抢不到就不要点，否则点击会落到别的窗口上。"""
    if win32gui.GetForegroundWindow() == hwnd:
        return True
    current = ctypes.windll.kernel32.GetCurrentThreadId()
    target = ctypes.windll.user32.GetWindowThreadProcessId(hwnd, None)
    for _ in range(tries):
        try:
            ctypes.windll.user32.AttachThreadInput(current, target, True)
            win32gui.BringWindowToTop(hwnd)
            win32gui.SetForegroundWindow(hwnd)
            ctypes.windll.user32.AttachThreadInput(current, target, False)
        except Exception:  # noqa: BLE001
            pass
        time.sleep(0.25)
        if win32gui.GetForegroundWindow() == hwnd:
            return True
        # 再试一次 Alt 解锁前台
        win32api.keybd_event(win32con.VK_MENU, 0, 0, 0)
        win32api.keybd_event(win32con.VK_MENU, 0, win32con.KEYEVENTF_KEYUP, 0)
        try:
            win32gui.SetForegroundWindow(hwnd)
        except Exception:  # noqa: BLE001
            pass
        time.sleep(0.2)
    return win32gui.GetForegroundWindow() == hwnd


def activate(hwnd, maximize: bool = True) -> Rect:
    """从托盘/最小化恢复并把窗口置前、最大化，返回窗口矩形。"""
    try:
        win32gui.PostMessage(hwnd, win32con.WM_SYSCOMMAND, win32con.SC_RESTORE, 0)
    except Exception:  # noqa: BLE001
        pass
    time.sleep(0.5)

    try:
        win32gui.SetWindowPos(
            hwnd,
            win32con.HWND_TOPMOST,
            0, 0, 0, 0,
            win32con.SWP_NOMOVE | win32con.SWP_NOSIZE | win32con.SWP_SHOWWINDOW,
        )
    except Exception:  # noqa: BLE001
        pass

    if maximize:
        try:
            win32gui.ShowWindow(hwnd, win32con.SW_MAXIMIZE)
        except Exception:  # noqa: BLE001
            pass

    for _ in range(4):
        try:
            win32gui.SetForegroundWindow(hwnd)
        except Exception:  # noqa: BLE001
            # 前台锁：先模拟一次 Alt 键再抢前台
            win32api.keybd_event(win32con.VK_MENU, 0, 0, 0)
            win32api.keybd_event(win32con.VK_MENU, 0, win32con.KEYEVENTF_KEYUP, 0)
            try:
                win32gui.SetForegroundWindow(hwnd)
            except Exception:  # noqa: BLE001
                pass
        time.sleep(0.35)
        if win32gui.GetForegroundWindow() == hwnd:
            break
    if win32gui.GetForegroundWindow() != hwnd:
        ensure_foreground(hwnd)

    time.sleep(0.8)
    try:
        win32gui.SetWindowPos(
            hwnd, win32con.HWND_NOTOPMOST, 0, 0, 0, 0,
            win32con.SWP_NOMOVE | win32con.SWP_NOSIZE,
        )
    except Exception:  # noqa: BLE001
        pass

    rect = window_rect(hwnd)
    if rect.width < 400 or rect.height < 300:
        raise WindowError("抖音窗口仍处于最小化状态，无法识别界面")
    return rect


def grab(hwnd) -> np.ndarray:
    """PrintWindow 抓窗口像素（不受遮挡影响），返回 RGB ndarray。"""
    rect = window_rect(hwnd)
    w, h = max(rect.width, 1), max(rect.height, 1)
    hwnd_dc = win32gui.GetWindowDC(hwnd)
    mfc_dc = win32ui.CreateDCFromHandle(hwnd_dc)
    save_dc = mfc_dc.CreateCompatibleDC()
    bmp = win32ui.CreateBitmap()
    bmp.CreateCompatibleBitmap(mfc_dc, w, h)
    save_dc.SelectObject(bmp)
    try:
        ok = ctypes.windll.user32.PrintWindow(hwnd, save_dc.GetSafeHdc(), PW_RENDERFULLCONTENT)
        info = bmp.GetInfo()
        bits = bmp.GetBitmapBits(True)
        arr = np.frombuffer(bits, dtype=np.uint8).reshape((info["bmHeight"], info["bmWidth"], 4))
        img = arr[:, :, [2, 1, 0]].copy()  # BGRA -> RGB
    finally:
        win32gui.DeleteObject(bmp.GetHandle())
        save_dc.DeleteDC()
        mfc_dc.DeleteDC()
        win32gui.ReleaseDC(hwnd, hwnd_dc)
    if not ok:
        raise WindowError("PrintWindow 抓图失败（可能权限不足，请以管理员运行）")
    return img


def click(x: int, y: int, settle: float = 0.12) -> None:
    win32api.SetCursorPos((int(x), int(y)))
    time.sleep(settle)
    win32api.mouse_event(win32con.MOUSEEVENTF_LEFTDOWN, 0, 0, 0, 0)
    time.sleep(0.07)
    win32api.mouse_event(win32con.MOUSEEVENTF_LEFTUP, 0, 0, 0, 0)


def wheel(x: int, y: int, clicks: int) -> None:
    win32api.SetCursorPos((int(x), int(y)))
    time.sleep(0.1)
    win32api.mouse_event(win32con.MOUSEEVENTF_WHEEL, 0, 0, int(clicks * 120), 0)


def press_esc() -> None:
    win32api.keybd_event(win32con.VK_ESCAPE, 0, 0, 0)
    win32api.keybd_event(win32con.VK_ESCAPE, 0, win32con.KEYEVENTF_KEYUP, 0)


def _set_clipboard(text: str) -> None:
    win32clipboard.OpenClipboard()
    try:
        win32clipboard.EmptyClipboard()
        win32clipboard.SetClipboardData(win32con.CF_UNICODETEXT, text)
    finally:
        win32clipboard.CloseClipboard()


def type_text(text: str) -> None:
    """中文/特殊字符用剪贴板粘贴，比逐键输入可靠。"""
    if not text:
        return
    _set_clipboard(text)
    time.sleep(0.15)
    win32api.keybd_event(win32con.VK_CONTROL, 0, 0, 0)
    win32api.keybd_event(ord("V"), 0, 0, 0)
    time.sleep(0.05)
    win32api.keybd_event(ord("V"), 0, win32con.KEYEVENTF_KEYUP, 0)
    win32api.keybd_event(win32con.VK_CONTROL, 0, win32con.KEYEVENTF_KEYUP, 0)
    time.sleep(0.25)


def press_enter() -> None:
    win32api.keybd_event(win32con.VK_RETURN, 0, 0, 0)
    win32api.keybd_event(win32con.VK_RETURN, 0, win32con.KEYEVENTF_KEYUP, 0)
