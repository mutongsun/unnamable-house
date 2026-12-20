"""执行引擎：一轮发送、随机延迟、风控熔断、定时判断。"""

from __future__ import annotations

import datetime as _dt
import random
import time
from typing import Callable, Dict, List, Optional

from . import state as st
from .config import Config
from .douyin import DouyinDriver, DriverError

Event = Callable[[str, Dict], None]


class Runner:
    def __init__(self, cfg: Config, store: st.StateStore, log) -> None:
        self.cfg = cfg
        self.store = store
        self.log = log
        self._abort = False

    def abort(self) -> None:
        self._abort = True

    # ---------------- 调度 ----------------

    @staticmethod
    def parse_times(times: List[str]) -> List[_dt.time]:
        out = []
        for t in times:
            try:
                hh, mm = t.strip().split(":")
                out.append(_dt.time(int(hh), int(mm)))
            except Exception:  # noqa: BLE001
                continue
        return sorted(out)

    def has_run_today(self) -> bool:
        counts = self.store.counts()
        return (counts.get(st.SENT, 0) + counts.get(st.UNVERIFIED, 0) + counts.get(st.FAILED, 0)) > 0

    def due_now(self, now: Optional[_dt.datetime] = None) -> bool:
        """到达定时点且今天还没跑过。"""
        if not self.cfg.schedule.enabled:
            return False
        now = now or _dt.datetime.now()
        slots = self.parse_times(self.cfg.schedule.times)
        if not slots:
            return False
        if self.has_run_today():
            return False
        now_t = now.time()
        for slot in slots:
            delta = (now_t.hour * 60 + now_t.minute) - (slot.hour * 60 + slot.minute)
            if 0 <= delta <= 30:  # 到点后 30 分钟内才触发，避免错过整天都补跑
                return True
        return False

    # ---------------- 一轮 ----------------

    def pending_targets(self) -> List:
        out = []
        for t in self.cfg.targets:
            if not t.enabled:
                continue
            if self.store.can_auto_send(t.name):
                out.append(t)
        return out

    def run_round(
        self,
        dry_run: bool = False,
        on_event: Optional[Event] = None,
        limit: Optional[int] = None,
        method_label: str = "手动执行",
    ) -> Dict:
        def emit(kind: str, payload: Dict) -> None:
            if on_event:
                try:
                    on_event(kind, payload)
                except Exception:  # noqa: BLE001
                    pass

        self._abort = False
        result = {"ok": False, "sent": 0, "unverified": 0, "failed": 0, "skipped": 0,
                  "stopped": "", "dry_run": dry_run}

        targets = self.pending_targets()
        if not targets:
            msg = "今天没有待发目标（都已处理或名单为空）"
            self.log.info(msg)
            emit("info", {"message": msg})
            result["ok"] = True
            return result

        if self.cfg.behavior.only_current_chat and len(targets) > 1:
            self.log.warn(
                "「只发当前会话」模式下名单有 %d 个目标，本轮只处理第一个：%s"
                % (len(targets), targets[0].name)
            )
            targets = targets[:1]

        cap = limit or self.cfg.schedule.max_per_round
        targets = targets[:cap]

        emit("start", {"count": len(targets), "dry_run": dry_run})

        try:
            driver = DouyinDriver(self.cfg, self.log)
            driver.ensure_ready()
        except DriverError as exc:
            self.log.error(str(exc))
            emit("error", {"message": str(exc)})
            result["stopped"] = str(exc)
            return result

        consecutive_fail = 0

        for idx, t in enumerate(targets):
            if self._abort:
                result["stopped"] = "用户手动停止"
                emit("stop", {"reason": result["stopped"]})
                break
            if consecutive_fail >= self.cfg.safety.consecutive_fail_stop:
                result["stopped"] = "连续失败 %d 次，已熔断" % consecutive_fail
                self.log.warn(result["stopped"])
                emit("stop", {"reason": result["stopped"]})
                break
            if self.cfg.safety.stop_on_window_lost and not driver.hwnd:
                result["stopped"] = "窗口丢失"
                break

            emit("target_start", {"name": t.name, "index": idx + 1, "total": len(targets)})

            if dry_run:
                try:
                    driver.ensure_ready()
                    if not self.cfg.behavior.only_current_chat:
                        driver.open_conversation(t.name)
                    note = "演练：链路可用，未发送"
                    emit("target_done", {"name": t.name, "status": "DRY", "note": note})
                    result["skipped"] += 1
                except DriverError as exc:
                    emit("target_done", {"name": t.name, "status": "FAIL", "note": str(exc)})
                    result["failed"] += 1
                    consecutive_fail += 1
            else:
                try:
                    driver.ensure_ready()
                    res = driver.send(
                        method=t.method,
                        text=t.text,
                        target="" if self.cfg.behavior.only_current_chat else t.name,
                    )
                    if res["ok"]:
                        self.store.set_status(t.name, st.SENT, method=t.method, note=res["note"])
                        self.store.add_run(method_label, t.name, "已续", res["note"])
                        result["sent"] += 1
                        consecutive_fail = 0
                        emit("target_done", {"name": t.name, "status": "SENT",
                                             "note": res["note"], "ratio": res["ratio"]})
                    else:
                        self.store.set_status(t.name, st.UNVERIFIED, method=t.method,
                                              note=res["note"])
                        self.store.add_run(method_label, t.name, "待核对", res["note"])
                        result["unverified"] += 1
                        emit("target_done", {"name": t.name, "status": "UNVERIFIED",
                                             "note": res["note"], "ratio": res["ratio"]})
                except DriverError as exc:
                    self.log.error("%s 发送失败：%s" % (t.name, exc))
                    self.store.set_status(t.name, st.FAILED, method=t.method, note=str(exc))
                    self.store.add_run(method_label, t.name, "中止", str(exc))
                    result["failed"] += 1
                    consecutive_fail += 1
                    emit("target_done", {"name": t.name, "status": "FAIL", "note": str(exc)})
                    # 窗口级异常直接熔断
                    if "未找到抖音窗口" in str(exc) or "最小化" in str(exc):
                        result["stopped"] = "窗口不可用：%s" % exc
                        break

            if idx < len(targets) - 1:
                lo, hi = self.cfg.schedule.random_delay
                time.sleep(random.uniform(float(lo), float(hi)))

        result["ok"] = result["stopped"] == "" or result["sent"] > 0
        if not dry_run:
            self.store.add_run(
                method_label,
                "—",
                "中止" if result["stopped"] else "完成",
                "成功 %d 位；待核对 %d 位；失败 %d 位%s"
                % (result["sent"], result["unverified"], result["failed"],
                   ("；" + result["stopped"]) if result["stopped"] else ""),
            )
        emit("finish", result)
        return result
