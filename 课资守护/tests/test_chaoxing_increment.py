"""学习通任务点「增量提醒」测试：首次静默、新增、完成、重开、部分完成、无变化。"""

import os
import shutil
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app import fetcher as F  # noqa: E402
from app.config import Config, Course, Source  # noqa: E402
from app.logger import LogBus  # noqa: E402
from app.state import StateStore  # noqa: E402


def page(rows):
    """按 [[标题, 是否完成], ...] 拼一个超星风格的目录页。"""
    lis = []
    for title, done in rows:
        badge = '<span class="icon">已完成</span>' if done else '<span class="icon">未完成</span>'
        lis.append(
            '<li class="clearfix"><a class="posCatalog_select">'
            '<span class="catalog_name">%s</span>%s</a></li>' % (title, badge)
        )
    return "<ul>%s</ul>" % "".join(lis)


def mooc2_page(rows):
    """按 [(标题, 剩几个待完成, 是否完成), ...] 拼新版章节页（带待完成计数）。"""
    lis = []
    for i, (title, pend, done) in enumerate(rows):
        if done:
            task = ('<div class="catalog_state icon_yiwanc catalog_tishi56">'
                    '<span class="bntHoverTips">已完成<i></i></span></div>')
        else:
            task = ('<div class="catalog_jindu catalog_tishi120"><span class="catalog_points_yi">0</span>'
                    '<span class="bntHoverTips">%d个待完成任务点<i></i></span></div>' % pend)
        lis.append(
            '<li><div class="chapter_item" id="cur100%d" title="%s">'
            '<div class="catalog_title"><div class="catalog_name newCatalog_name">'
            '<a class="clicktitle"><span class="catalog_sbar">%d.1</span> %s</a></div>'
            '<div class="catalog_task">%s</div></div></div></li>'
            % (i, title, i + 1, title, task)
        )
    return '<div class="chapter_unit"><div class="catalog_level"><ul>%s</ul></div></div>' % "".join(lis)


class IncrementCase(unittest.TestCase):
    def setUp(self) -> None:
        self.root = tempfile.mkdtemp(prefix="cg_inc_")
        self.store = StateStore(os.path.join(self.root, "state.db"))
        self.log = LogBus(os.path.join(self.root, "logs"))
        self.cfg = Config(
            library=os.path.join(self.root, "课资库"),
            courses=[Course(name="高等数学", keywords=["高数"])],
        )
        self.src = Source(
            id="s1", kind="chaoxing", course="高等数学", label="高数任务点",
            url="https://mooc1.chaoxing.com/mycourse/studentcourse?courseId=1", cookie="cx=1",
        )

    def tearDown(self) -> None:
        self.store.close()
        shutil.rmtree(self.root, ignore_errors=True)

    def run_with(self, html):
        with patch.object(F, "http_get", return_value=html):
            return F.fetch_chaoxing(self.cfg, self.store, self.src, self.log)

    # ---------- 场景 ----------

    def test_1_first_time_is_quiet(self) -> None:
        r = self.run_with(page([("1.1 函数", False), ("1.2 极限", True)]))
        self.assertEqual(r["total"], 2)
        self.assertEqual(r["new"], 2)
        self.assertEqual(r["notices"], 0, "首次接入不应该刷提醒")
        self.assertEqual(self.store.pending_task_count(), 1)
        actions = [e["action"] for e in self.store.events(20)]
        self.assertIn("学习通接入", actions)

    def test_2_no_change_no_alert(self) -> None:
        self.run_with(page([("1.1 函数", False), ("1.2 极限", True)]))
        r = self.run_with(page([("1.1 函数", False), ("1.2 极限", True)]))
        self.assertEqual((r["new"], r["done"], r["reopen"], r["notices"]), (0, 0, 0, 0))

    def test_3_new_task_alert(self) -> None:
        self.run_with(page([("1.1 函数", False), ("1.2 极限", True)]))
        r = self.run_with(page([("1.1 函数", False), ("1.2 极限", True), ("1.3 连续", False)]))
        self.assertEqual(r["new"], 1)
        self.assertEqual(r["notices"], 1)
        self.assertEqual(self.store.pending_task_count(), 2)
        titles = [n["title"] for n in self.store.unacked_notices()]
        self.assertIn("1.3 连续", titles)

    def test_4_reopen_alert_and_done_event(self) -> None:
        self.run_with(page([("1.1 函数", False), ("1.2 极限", True)]))
        r = self.run_with(page([("1.1 函数", True), ("1.2 极限", False)]))
        self.assertEqual(r["done"], 1)
        self.assertEqual(r["reopen"], 1)
        self.assertEqual(r["notices"], 1, "重开的任务点要提醒，完成的不提醒")
        actions = [e["action"] for e in self.store.events(30)]
        self.assertIn("任务点已完成", actions)
        self.assertIn("任务点重新打开", actions)
        self.assertEqual(self.store.pending_task_count(), 1)

    def test_5_done_task_disappearing_is_silent(self) -> None:
        self.run_with(page([("1.1 函数", False), ("1.2 极限", True)]))
        r = self.run_with(page([("1.1 函数", False)]))
        self.assertEqual(r["new"], 0)
        self.assertEqual(r["notices"], 0, "任务点被撤下不打扰")

    def test_6_watch_courses_whitelist(self) -> None:
        """白名单外的课程既不进库也不提醒。"""
        self.cfg.courses.append(Course(name="大学英语", keywords=["英语"]))
        self.src.course = ""  # 让课程靠标题里的关键词判断
        self.src.watch_courses = ["高等数学"]
        html = page([("高数 1.1 函数", False), ("英语 单元测验 1", False)])
        r = self.run_with(html)
        self.assertEqual(r["total"], 1, "只处理白名单里的课程")
        self.assertEqual(r["filtered"], 1, "英语任务点被跳过")
        self.assertEqual(self.store.pending_task_count(), 1)
        tasks = self.store.tasks()
        self.assertEqual([t["course"] for t in tasks], ["高等数学"])

    def test_7_partial_progress_notice(self) -> None:
        """还剩的任务点变少（8→7）算部分完成，要记一条进展。"""
        self.run_with(mooc2_page([("章节测验", 8, False)]))
        r = self.run_with(mooc2_page([("章节测验", 7, False)]))
        self.assertEqual(r["progress"], 1)
        self.assertEqual(r["notices"], 0, "部分完成不改通知列表，只记变化")
        self.assertEqual(self.store.pending_task_count(), 1)
        events = [e for e in self.store.events(20) if e["action"] == "任务点有进展"]
        self.assertEqual(len(events), 1)
        self.assertIn("还剩 7 个待完成任务点", events[0]["note"])
        tasks = self.store.tasks()
        self.assertEqual(tasks[0]["pend"], 7)

    def test_8_partial_progress_first_time_is_quiet(self) -> None:
        """首次接入带剩余数字也不提醒；同一批再扫一次也没变化。"""
        r1 = self.run_with(mooc2_page([("章节测验", 8, False)]))
        r2 = self.run_with(mooc2_page([("章节测验", 8, False)]))
        self.assertEqual((r1["progress"], r2["progress"]), (0, 0))
        self.assertEqual((r1["notices"], r2["notices"]), (0, 0))

    def test_9_progress_then_done(self) -> None:
        """先部分完成、再全部完成：两条变化都要有。"""
        self.run_with(mooc2_page([("章节测验", 3, False)]))
        r = self.run_with(mooc2_page([("章节测验", 2, False)]))
        self.assertEqual(r["progress"], 1)
        r = self.run_with(mooc2_page([("章节测验", 0, True)]))
        self.assertEqual(r["done"], 1)
        actions = [e["action"] for e in self.store.events(20)]
        self.assertIn("任务点有进展", actions)
        self.assertIn("任务点已完成", actions)
        self.assertEqual(self.store.pending_task_count(), 0)


if __name__ == "__main__":
    unittest.main()
