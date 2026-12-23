"""调度：后台定时扫描 + 手动「立即扫描」的异步任务状态。"""

from __future__ import annotations

import threading
import time
from typing import Any, Dict, Optional

from .config import Config
from .grouper import Grouper

JOB: Dict[str, Any] = {"running": False, "stats": None, "started": "", "error": ""}
JOB_LOCK = threading.Lock()


def _now_hms() -> str:
    return time.strftime("%H:%M:%S")


class Scheduler(threading.Thread):
    """后台线程：按配置的间隔自动扫描；手动扫描复用同一套逻辑。"""

    def __init__(self, grouper: Grouper, log) -> None:
        super().__init__(daemon=True, name="versionguard-scheduler")
        self.grouper = grouper
        self.log = log
        self._stop = threading.Event()
        self._scan_lock = threading.Lock()  # 自动扫描与手动扫描共用，同一时间只跑一轮
        self.last_stats: Optional[Dict[str, int]] = None
        self.last_at = ""
        self.on_result = None

    def run(self) -> None:
        self.log.info("后台监听已启动")
        while not self._stop.is_set():
            interval = 300
            try:
                cfg = Config.load()
                interval = max(60, int(cfg.schedule.interval_min) * 60)
                if cfg.schedule.enabled:
                    self.scan_once(cfg)
            except Exception as exc:  # noqa: BLE001
                self.log.error("自动扫描出错：%s" % exc)
            self._stop.wait(interval)

    def stop(self) -> None:
        self._stop.set()

    def scan_once(self, cfg: Optional[Config] = None,
                  only_folder_id: Optional[str] = None) -> Dict[str, int]:
        with self._scan_lock:
            cfg = cfg or Config.load()
            stats = self.grouper.scan(cfg, only_folder_id)
            self.last_stats = stats
            self.last_at = time.strftime("%Y-%m-%d %H:%M:%S")
            if self.on_result:
                try:
                    self.on_result(stats)
                except Exception as exc:  # noqa: BLE001
                    self.log.warn("扫描结果回调失败：%s" % exc)
            return stats

    def scan_async(self, only_folder_id: Optional[str] = None) -> bool:
        with JOB_LOCK:
            if JOB["running"] or self._scan_lock.locked():
                return False
            JOB.update(running=True, stats=None, error="", started=_now_hms())

        def worker() -> None:
            try:
                stats = self.scan_once(only_folder_id=only_folder_id)
                with JOB_LOCK:
                    JOB["stats"] = stats
            except Exception as exc:  # noqa: BLE001
                self.log.error("手动扫描失败：%s" % exc)
                with JOB_LOCK:
                    JOB["error"] = str(exc)
            finally:
                with JOB_LOCK:
                    JOB["running"] = False

        threading.Thread(target=worker, daemon=True, name="versionguard-scan").start()
        return True

    def status(self) -> Dict[str, Any]:
        with JOB_LOCK:
            return dict(JOB)
