"""连播队列与状态库测试（离线，用假数据替掉真实学习通请求）。"""

import os
import shutil
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app import engine as E  # noqa: E402
from app.config import BehaviorCfg, Config, Course  # noqa: E402
from app.logger import LogBus  # noqa: E402
from app.state import StateStore  # noqa: E402


def _course() -> Course:
    return Course(id="c1", name="高等数学", url="https://mooc2-ans.chaoxing.com/x?courseid=1&clazzid=2")


def _items(spec):
    return [{"title": t, "done": d, "pend": p, "url": "https://mooc1.chaoxing.com/study?chapterId=%d" % i,
             "chapterId": str(i)} for i, (t, d, p) in enumerate(spec)]


class EngineCase(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.mkdtemp(prefix="vg_engine_")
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

    def test_refresh_creates_nodes_and_counts(self) -> None:
        stats = self._refresh([("1.1 视频一", False, 1), ("1.2 视频二", True, 0), ("1.3 视频三", False, 1)])
        self.assertEqual(stats["nodes"], 3)
        self.assertEqual(stats["new"], 3)
        c = self.store.counts()
        self.assertEqual((c["total"], c["pending"], c["done"]), (3, 2, 1))
        self.assertEqual(self.cfg.enabled_courses()[0].id, "c1")

    def test_refresh_detects_done(self) -> None:
        self._refresh([("1.1 视频一", False, 1), ("1.2 视频二", False, 1)])
        stats = self._refresh([("1.1 视频一", True, 0), ("1.2 视频二", False, 1)])
        self.assertEqual(stats["done"], 1)
        actions = [e["action"] for e in self.store.events(10)]
        self.assertIn("完成任务点", actions)

    def test_start_opens_first_pending(self) -> None:
        self._refresh([("1.1 视频一", False, 1), ("1.2 视频二", True, 0), ("1.3 视频三", False, 1)])
        res = self.engine.start(self.cfg)
        self.assertTrue(res["ok"])
        self.assertEqual(len(self.opened), 1)
        self.assertIn("chapterId=0", self.opened[0])
        s = self.engine.snapshot()
        self.assertTrue(s["active"])
        self.assertEqual(s["current"]["title"], "1.1 视频一")

    def test_auto_advance_when_done(self) -> None:
        self._refresh([("1.1 视频一", False, 1), ("1.2 视频二", True, 0), ("1.3 视频三", False, 1)])
        self.engine.start(self.cfg)
        # 当前这节已经变成已完成 → 自动切到下一个未完成（跳过已完成的那条）
        self._refresh([("1.1 视频一", True, 0), ("1.2 视频二", True, 0), ("1.3 视频三", False, 1)])
        res = self.engine.after_refresh(self.cfg)
        self.assertTrue(res["advanced"])
        self.assertEqual(len(self.opened), 2)
        self.assertIn("chapterId=2", self.opened[-1])
        self.assertEqual(self.engine.snapshot()["current"]["title"], "1.3 视频三")

    def test_finish_all_sets_done(self) -> None:
        self._refresh([("1.1 视频一", False, 1)])
        self.engine.start(self.cfg)
        self._refresh([("1.1 视频一", True, 0)])
        res = self.engine.after_refresh(self.cfg)
        self.assertTrue(res["advanced"])
        s = self.engine.snapshot()
        self.assertFalse(s["active"])
        self.assertEqual(s["status"], "done")

    def test_auto_next_off_stops_after_done(self) -> None:
        self.cfg.behavior.auto_next = False
        self._refresh([("1.1 视频一", False, 1), ("1.2 视频二", False, 1)])
        self.engine.start(self.cfg)
        self._refresh([("1.1 视频一", True, 0), ("1.2 视频二", False, 1)])
        self.engine.after_refresh(self.cfg)
        self.assertEqual(len(self.opened), 1)
        self.assertFalse(self.engine.snapshot()["active"])

    def test_next_skips_current_and_stop(self) -> None:
        self._refresh([("1.1 视频一", False, 1), ("1.2 视频二", False, 1)])
        self.engine.start(self.cfg)
        res = self.engine.next(self.cfg)
        self.assertTrue(res["ok"])
        self.assertEqual(self.engine.snapshot()["current"]["title"], "1.2 视频二")
        self.engine.stop()
        self.assertFalse(self.engine.snapshot()["active"])
        self.assertEqual(self.engine.snapshot()["status"], "idle")

    def test_start_without_pending(self) -> None:
        res = self.engine.start(self.cfg)
        self.assertFalse(res["ok"])
        self.assertEqual(self.opened, [])
        self.assertEqual(self.engine.snapshot()["status"], "empty")

    def test_refresh_failure_is_counted(self) -> None:
        with patch.object(E, "fetch_chapters", return_value={"ok": False, "items": [], "error": "登录过期"}):
            stats = self.engine.refresh(self.cfg)
        self.assertEqual(stats["failed"], 1)
        self.assertEqual(stats["nodes"], 0)


if __name__ == "__main__":
    unittest.main()
