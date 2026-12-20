"""调度：后台定时刷新 + 连播时加快复查 + 手动「立即刷新」的异步任务状态。"""

from __future__ import annotations

import threading
import time
from typing import Any, Dict, Optional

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
        self._last_auto = 0.0
        self.last_stats: Optional[Dict[str, int]] = None
        self.last_at = ""
        self.on_result = None

    def run(self) -> None:
        self.log.info("后台监听已启动")
        while not self._stop.is_set():
            try:
                cfg = Config.load()
                now = time.time()
                if self.engine.snapshot().get("active"):
                    due = now - self._last_auto >= max(10, int(cfg.behavior.poll_sec))
                else:
                    interval = max(60, int(cfg.schedule.interval_min) * 60)
                    due = bool(cfg.schedule.enabled and cfg.enabled_courses()) and (
                        now - self._last_auto >= interval
                    )
                if due:
                    self._last_auto = now
                    self.refresh_once(cfg)
            except Exception as exc:  # noqa: BLE001
                self.log.error("自动刷新出错：%s" % exc)
            self._stop.wait(5)

    def stop(self) -> None:
        self._stop.set()

    def refresh_once(self, cfg: Optional[Config] = None) -> Dict[str, int]:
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
            if JOB["running"]:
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
