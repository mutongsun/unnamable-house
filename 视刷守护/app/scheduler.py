"""调度：后台定时刷新 + 连播时加快复查 + 手动「立即刷新」的异步任务状态。"""

from __future__ import annotations

import threading
import time
from typing import Any, Dict, Optional, Tuple

from .config import Config

JOB: Dict[str, Any] = {"running": False, "stats": None, "started": "", "error": ""}
JOB_LOCK = threading.Lock()


def _now_hms() -> str:
    return time.strftime("%H:%M:%S")


class Scheduler(threading.Thread):
    """后台线程：空闲时按设置的间隔刷新；连播中按 poll_sec 复查当前这节看完没有。"""

    def __init__(self, engine, log) -> None:
        super().__init__(daemon=True, name="videoguard-scheduler")
        self.engine = engine
        self.log = log
        self._stop = threading.Event()
        self._refresh_lock = threading.Lock()  # 自动刷新与手动刷新共用，同一时间只跑一轮
        self._last_auto = 0.0
        self.last_stats: Optional[Dict[str, int]] = None
        self.last_at = ""
        self.on_result = None

    def _plan(self, cfg: Config, now: float) -> Tuple[Optional[float], float]:
        """返回 (下次该刷新的时间戳，没有定时任务时每次醒来的间隔秒数)。

        连播中按 poll_sec 复查；空闲时按 interval_min；都没开启就低频醒来读配置。
        """
        if self.engine.snapshot().get("active"):
            return self._last_auto + max(10, int(cfg.behavior.poll_sec)), 10.0
        if cfg.schedule.enabled and cfg.enabled_courses():
            return self._last_auto + max(60, int(cfg.schedule.interval_min) * 60), 15.0
        return None, 15.0

    def run(self) -> None:
        self.log.info("后台监听已启动")
        while not self._stop.is_set():
            wait_sec = 5.0
            try:
                cfg = Config.load()
                now = time.time()
                target, idle = self._plan(cfg, now)
                if target is None:
                    wait_sec = idle
                elif now >= target:
                    self._last_auto = now
                    self.refresh_once(cfg)
                    wait_sec = 0.05  # 刷完立刻重算：连播状态可能刚发生变化
                else:
                    wait_sec = min(max(0.5, target - now), 30.0)
            except Exception as exc:  # noqa: BLE001
                self.log.error("自动刷新出错：%s" % exc)
                wait_sec = 5.0
            self._stop.wait(wait_sec)

    def stop(self) -> None:
        self._stop.set()

    def refresh_once(self, cfg: Optional[Config] = None) -> Dict[str, int]:
        with self._refresh_lock:
            cfg = cfg or Config.load()
            stats = self.engine.refresh(cfg)
            self.engine.after_refresh(cfg)
            self.last_stats = stats
            self.last_at = time.strftime("%Y-%m-%d %H:%M:%S")
            if self.on_result:
                try:
                    self.on_result(stats)
                except Exception as exc:  # noqa: BLE001
                    self.log.warn("刷新结果回调失败：%s" % exc)
            return stats

    def scan_async(self, cfg: Optional[Config] = None) -> bool:
        with JOB_LOCK:
            if JOB["running"] or self._refresh_lock.locked():
                return False
            JOB.update(running=True, stats=None, error="", started=_now_hms())

        def worker() -> None:
            try:
                stats = self.refresh_once(cfg)
                with JOB_LOCK:
                    JOB["stats"] = stats
            except Exception as exc:  # noqa: BLE001
                self.log.error("手动刷新失败：%s" % exc)
                with JOB_LOCK:
                    JOB["error"] = str(exc)
            finally:
                with JOB_LOCK:
                    JOB["running"] = False

        threading.Thread(target=worker, daemon=True, name="videoguard-scan").start()
        return True

    def status(self) -> Dict[str, Any]:
        with JOB_LOCK:
            return dict(JOB)
