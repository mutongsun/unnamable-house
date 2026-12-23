"""连播可靠性回归测试：失效节点、会话持久化、幂等开始、失败退避、调度锁与计划。"""

import os
import shutil
import sys
import tempfile
import threading
import time
import unittest
from unittest.mock import patch

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app import engine as E  # noqa: E402
from app import scheduler as scheduler_mod  # noqa: E402
from app.config import BehaviorCfg, Config, Course, ScheduleCfg  # noqa: E402
from app.logger import LogBus  # noqa: E402
from app.scheduler import Scheduler  # noqa: E402
from app.state import StateStore  # noqa: E402


def _course() -> Course:
    return Course(id="c1", name="高等数学", url="https://mooc2-ans.chaoxing.com/x?courseid=1&clazzid=2")


def _items(spec):
    return [{"title": t, "done": d, "pend": p, "url": "https://mooc1.chaoxing.com/study?chapterId=%d" % i,
             "chapterId": str(i)} for i, (t, d, p) in enumerate(spec)]


class ReliabilityCase(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.mkdtemp(prefix="vg_rel_")
        self.store = StateStore(os.path.join(self.tmp, "state.db"))
        self.log = LogBus(os.path.join(self.tmp, "logs"))
        self.opened = []
        self.engine = E.WatchEngine(self.store, self.log, open_url=lambda u: self.opened.append(u))
        self.cfg = Config(cookie="c=1", courses=[_course()],
                          behavior=BehaviorCfg(auto_next=True, poll_sec=30))

    def tearDown(self) -> None:
        self.store.close()
        shutil.rmtree(self.tmp, ignore_errors=True)

    def _refresh(self, spec):
        with patch.object(E, "fetch_chapters", return_value={"ok": True, "items": _items(spec), "error": ""}):
            return self.engine.refresh(self.cfg)

    # ---------- 失效节点 ----------

    def test_disappeared_nodes_are_marked_missing_and_skipped(self) -> None:
        self._refresh([("1.1 视频一", False, 1), ("1.2 视频二", False, 1), ("1.3 视频三", False, 1)])
        self.engine.start(self.cfg)
        stats = self._refresh([("1.1 视频一", False, 1), ("1.3 视频三", False, 1)])
        self.assertEqual(stats["missing"], 1)

        pending_titles = [n["title"] for n in self.store.pending_nodes()]
        self.assertEqual(pending_titles, ["1.1 视频一", "1.3 视频三"])
        missing = self.store.nodes(status="missing")
        self.assertEqual([n["title"] for n in missing], ["1.2 视频二"])
        self.assertTrue(missing[0]["missing"])

        counts = self.store.counts()
        self.assertEqual((counts["total"], counts["missing"], counts["pending"]), (2, 1, 2))
        self.assertEqual(self.store.course_counts()["c1"], {"total": 2, "done": 0})

        # 连播跳到下一节时会跳过失效节点，直接打开 1.3
        res = self.engine.next(self.cfg)
        self.assertTrue(res["ok"])
        self.assertEqual(self.engine.snapshot()["current"]["title"], "1.3 视频三")
        # 手动打开失效节点会被拒绝
        bad = self.engine.open_node(int(missing[0]["id"]))
        self.assertFalse(bad["ok"])

    def test_node_reappearing_restores(self) -> None:
        self._refresh([("1.1 视频一", False, 1), ("1.2 视频二", False, 1)])
        self._refresh([("1.1 视频一", False, 1)])
        self.assertEqual(self.store.counts()["missing"], 1)
        stats = self._refresh([("1.1 视频一", False, 1), ("1.2 视频二", False, 1)])
        self.assertEqual(stats["missing"], 0)
        self.assertEqual(self.store.counts()["missing"], 0)
        self.assertEqual(self.store.counts()["total"], 2)

    def test_failed_refresh_does_not_mark_missing(self) -> None:
        self._refresh([("1.1 视频一", False, 1), ("1.2 视频二", False, 1)])
        with patch.object(E, "fetch_chapters", return_value={"ok": False, "items": [], "error": "登录过期"}):
            stats = self.engine.refresh(self.cfg)
        self.assertEqual(stats["failed"], 1)
        self.assertEqual(stats["missing"], 0)
        self.assertEqual(len(self.store.pending_nodes()), 2)

    def test_removed_current_chapter_auto_advances(self) -> None:
        self._refresh([("1.1 视频一", False, 1), ("1.2 视频二", False, 1)])
        self.engine.start(self.cfg)
        self._refresh([("1.2 视频二", False, 1)])  # 当前这一节从页面上消失了
        res = self.engine.after_refresh(self.cfg)
        self.assertTrue(res["advanced"])
        self.assertEqual(self.engine.snapshot()["current"]["title"], "1.2 视频二")
        actions = [e["action"] for e in self.store.events(20)]
        self.assertIn("当前章节已失效", actions)

    # ---------- 会话持久化 ----------

    def test_session_persists_across_restart(self) -> None:
        self._refresh([("1.1 视频一", False, 1), ("1.2 视频二", False, 1)])
        self.engine.start(self.cfg)

        reopened = E.WatchEngine(self.store, self.log, open_url=lambda u: self.opened.append(u))
        snap = reopened.snapshot()
        self.assertTrue(snap["active"])
        self.assertEqual(snap["status"], "playing")
        self.assertEqual(snap["current"]["title"], "1.1 视频一")

        reopened.stop()
        reopened2 = E.WatchEngine(self.store, self.log, open_url=lambda u: self.opened.append(u))
        self.assertFalse(reopened2.snapshot()["active"])
        self.assertEqual(reopened2.snapshot()["status"], "idle")

    def test_start_is_idempotent(self) -> None:
        self._refresh([("1.1 视频一", False, 1), ("1.2 视频二", False, 1)])
        first = self.engine.start(self.cfg)
        second = self.engine.start(self.cfg)
        self.assertTrue(first["ok"])
        self.assertTrue(second["ok"])
        self.assertTrue(second.get("already"))
        self.assertEqual(len(self.opened), 1)
        self.assertEqual(self.engine.snapshot()["current"]["title"], "1.1 视频一")

    def test_concurrent_next_is_serialized(self) -> None:
        self._refresh([("1.1 视频一", False, 1), ("1.2 视频二", False, 1)])
        self.engine.start(self.cfg)
        threads = [threading.Thread(target=self.engine.next, kwargs={"cfg": self.cfg}) for _ in range(2)]
        for t in threads:
            t.start()
        for t in threads:
            t.join(3)
            self.assertFalse(t.is_alive())
        self.assertEqual(len(self.opened), 3)
        self.assertNotEqual(self.opened[1], self.opened[2])
        self.assertEqual(self.engine.snapshot()["current"]["url"], self.opened[-1])

    # ---------- 失败退避 ----------

    def test_repeated_failures_backoff(self) -> None:
        fail = {"ok": False, "items": [], "error": "超时"}
        with patch.object(E, "fetch_chapters", return_value=fail) as fetch:
            for _ in range(3):
                stats = self.engine.refresh(self.cfg)
                self.assertEqual(stats["failed"], 1)
            self.assertEqual(fetch.call_count, 3)
            skipped = self.engine.refresh(self.cfg)
        self.assertEqual(skipped["skipped"], 1)
        self.assertEqual(fetch.call_count, 3, "退避期间不再请求这门课")

        # 冷却结束后成功一次，失败计数清零
        self.engine._skip_until.clear()
        with patch.object(E, "fetch_chapters", return_value={"ok": True, "items": _items([("1.1 视频一", False, 1)]), "error": ""}):
            self.engine.refresh(self.cfg)
        self.assertEqual(self.engine._fail_counts.get("c1"), 0)


class _StubEngine:
    def __init__(self) -> None:
        self.active = False
        self.refresh_calls = 0
        self.after_calls = 0

    def snapshot(self):
        return {"active": self.active}

    def refresh(self, cfg):
        self.refresh_calls += 1
        return {"courses": 0}

    def after_refresh(self, cfg):
        self.after_calls += 1
        return {"advanced": False}


class _BlockingEngine(_StubEngine):
    def __init__(self) -> None:
        super().__init__()
        self.running = 0
        self.max_running = 0
        self.started = threading.Event()
        self.release = threading.Event()

    def refresh(self, cfg):
        self.running += 1
        self.max_running = max(self.max_running, self.running)
        self.started.set()
        self.release.wait(3)
        self.running -= 1
        self.refresh_calls += 1
        return {"courses": 0}


class SchedulerCase(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.mkdtemp(prefix="vg_sched_")
        self.log = LogBus(os.path.join(self.tmp, "logs"))
        scheduler_mod.JOB.update(running=False, stats=None, started="", error="")
        self.cfg = Config(courses=[_course()], schedule=ScheduleCfg(enabled=True, interval_min=10),
                          behavior=BehaviorCfg(poll_sec=30))

    def tearDown(self) -> None:
        scheduler_mod.JOB.update(running=False, stats=None, started="", error="")
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_plan_uses_poll_sec_when_playing_and_interval_when_idle(self) -> None:
        engine = _StubEngine()
        sched = Scheduler(engine, self.log)
        sched._last_auto = 100.0

        target, idle = sched._plan(self.cfg, 1000.0)
        self.assertEqual(target, 100.0 + 600)
        self.assertLessEqual(idle, 30)

        engine.active = True
        target, _ = sched._plan(self.cfg, 1000.0)
        self.assertEqual(target, 130.0)

        engine.active = False
        self.cfg.schedule.enabled = False
        target, idle = sched._plan(self.cfg, 1000.0)
        self.assertIsNone(target)
        self.assertGreaterEqual(idle, 10, "无事可做时低频醒来读配置，不再固定 5 秒忙等")

    def test_auto_and_manual_refresh_do_not_overlap(self) -> None:
        engine = _BlockingEngine()
        sched = Scheduler(engine, self.log)
        t1 = threading.Thread(target=sched.refresh_once, kwargs={"cfg": self.cfg})
        t1.start()
        self.assertTrue(engine.started.wait(2))
        self.assertFalse(sched.scan_async(self.cfg))
        t2 = threading.Thread(target=sched.refresh_once, kwargs={"cfg": self.cfg})
        t2.start()
        time.sleep(0.15)
        engine.release.set()
        t1.join(3)
        t2.join(3)
        self.assertFalse(t1.is_alive())
        self.assertFalse(t2.is_alive())
        self.assertEqual(engine.max_running, 1)
        self.assertEqual(engine.refresh_calls, 2)


if __name__ == "__main__":
    unittest.main()
