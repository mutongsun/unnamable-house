"""学习通任务点解析测试（离线，不联网）。"""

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

SAMPLE = """
<div class="chapter_item">
  <div class="chapter_head"><a class="chapter_title">第一章 绪论</a></div>
  <ul>
    <li class="clearfix"><a class="posCatalog_select"><span class="catalog_name">1.1 函数的概念</span></a></li>
    <li class="clearfix"><a class="posCatalog_select"><span class="catalog_name">1.2 极限的定义</span><span class="icon">已完成</span></a></li>
    <li class="clearfix"><a class="posCatalog_select"><span class="catalog_name">1.3 连续与间断</span><span class="icon">未完成</span></a></li>
  </ul>
</div>
"""

# 取自真实 mooc2-ans 章节页（2026-12 实测）：一级是章节容器，二级才是任务点
REAL_MOOC2 = """
<div class="chapter_unit">
  <div class="chapter_item">
    <div class="catalog_title chapter_Thats_bnt">
      <div class="catalog_num fl"><span><i><em>1</em></i></span></div>
      <div class="catalog_name newCatalog_name"><a class="clicktitle"><span title="课程信息">课程信息</span></a></div>
    </div>
  </div>
  <div class="catalog_level"><ul>
    <li>
      <div class="chapter_item" id="cur1210028874"
           onclick="toOld('265825123', '1210028874', '151266362',0)" title="程序设计语言">
        <div class="catalog_title" tabindex="0">
          <div class="catalog_name newCatalog_name"><a class="clicktitle"><span class="catalog_sbar">2.1</span> 程序设计语言</a></div>
          <div class="catalog_task"><div class="catalog_state icon_yiwanc catalog_tishi56"><span class="bntHoverTips">已完成<i></i></span></div></div>
        </div>
      </div>
    </li>
    <li>
      <div class="chapter_item" id="cur1210028909" title="章节测验">
        <div class="catalog_title" tabindex="0">
          <div class="catalog_name newCatalog_name"><a class="clicktitle"><span class="catalog_sbar">2.4</span> 章节测验</a></div>
          <div class="catalog_task"><div class="catalog_jindu catalog_tishi120"><span class="catalog_points_yi">1</span><span class="bntHoverTips">1个待完成任务点<i></i></span></div></div>
        </div>
      </div>
    </li>
    <li>
      <div class="chapter_item" id="cur1237065525" title="第一课时">
        <div class="catalog_title" tabindex="0">
          <div class="catalog_name newCatalog_name"><a class="clicktitle"><span class="catalog_sbar">1.1</span> 第一课时</a></div>
          <div class="catalog_task"><div class="catalog_jindu catalog_tishi120"><span class="catalog_points_yi">0</span></div></div>
        </div>
      </div>
    </li>
  </ul></div>
</div>
"""


class ParseCase(unittest.TestCase):
    def test_catalog_items_with_status(self) -> None:
        items = F.parse_chaoxing(SAMPLE, "https://mooc1.chaoxing.com/x")
        table = {i["title"]: i["done"] for i in items}
        self.assertIn("1.1 函数的概念", table)
        self.assertFalse(table["1.1 函数的概念"])
        self.assertTrue(table["1.2 极限的定义"])
        self.assertFalse(table["1.3 连续与间断"])

    def test_real_mooc2_catalog(self) -> None:
        items = F.parse_chaoxing(REAL_MOOC2, "https://mooc2-ans.chaoxing.com/mycourse/studentcourse")
        table = {i["title"]: i["done"] for i in items}
        self.assertEqual(table["2.1 程序设计语言"], True)
        self.assertEqual(table["2.4 章节测验"], False)
        self.assertEqual(table["1.1 第一课时"], False, "计数为 0 的也是未完成")
        self.assertNotIn("课程信息", table, "一级章节容器不算任务点")
        pend = {i["title"]: i["pend"] for i in items}
        self.assertEqual(pend["2.4 章节测验"], 1, "待完成任务点数要取出来，供部分完成判断")
        self.assertEqual(pend["2.1 程序设计语言"], 0, "已完成的不再记剩余数")

    def test_normalize_course_home_url(self) -> None:
        url = ("https://mooc2-ans.chaoxing.com/mooc2-ans/mycourse/stu"
               "?courseid=265825123&clazzid=151266362&cpi=559592671&enc=89f0b7&pageHeader=0")
        fixed = F.normalize_chaoxing_url(url)
        self.assertIn("/mooc2-ans/mycourse/studentcourse", fixed)
        self.assertIn("courseid=265825123", fixed)
        self.assertIn("clazzid=151266362", fixed)
        self.assertIn("cpi=559592671", fixed)
        self.assertNotIn("pageHeader", fixed)
        keep = "https://mooc2-ans.chaoxing.com/mooc2-ans/mycourse/studentcourse?courseid=1&clazzid=2"
        self.assertEqual(F.normalize_chaoxing_url(keep), keep)

    def test_links_fallback(self) -> None:
        html = '<a href="/t1">任务点：第一章测验</a><a href="/x">与本页无关的导航</a>'
        titles = [i["title"] for i in F.parse_chaoxing(html, "https://mooc1.chaoxing.com/base/")]
        self.assertIn("任务点：第一章测验", titles)
        self.assertNotIn("与本页无关的导航", titles)

    def test_empty_page(self) -> None:
        self.assertEqual(F.parse_chaoxing("", "https://mooc1.chaoxing.com/"), [])


class FetchCase(unittest.TestCase):
    def setUp(self) -> None:
        self.root = tempfile.mkdtemp(prefix="cg_chx_")
        self.store = StateStore(os.path.join(self.root, "state.db"))
        self.log = LogBus(os.path.join(self.root, "logs"))
        self.cfg = Config(
            library=os.path.join(self.root, "课资库"),
            courses=[Course(name="高等数学", keywords=["高数"])],
        )
        self.src = Source(
            id="s9", kind="chaoxing", course="高等数学", label="高数任务点",
            url="https://mooc1.chaoxing.com/mycourse/studentcourse?courseId=1", cookie="cx=1",
        )

    def tearDown(self) -> None:
        self.store.close()
        shutil.rmtree(self.root, ignore_errors=True)

    def test_fetch_first_time_is_quiet(self) -> None:
        with patch.object(F, "http_get", return_value=SAMPLE):
            first = F.fetch_chaoxing(self.cfg, self.store, self.src, self.log)
            second = F.fetch_chaoxing(self.cfg, self.store, self.src, self.log)

        self.assertEqual(first["total"], 3)
        self.assertEqual(first["notices"], 0, "首次接入静默入库")
        self.assertEqual(second["notices"], 0, "同一批不重复提醒")
        self.assertEqual(self.store.pending_task_count(), 2)  # 1.1 与 1.3 未完成
        self.assertEqual(len(self.store.unacked_notices()), 0)


if __name__ == "__main__":
    unittest.main()
