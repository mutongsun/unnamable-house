"""学习通章节页解析测试（离线，不联网）。

REAL_MOOC2 取自真实 mooc2-ans 章节页结构（与课资守护实测样本一致）。
"""

import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app import fetcher as F  # noqa: E402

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

PAGE_URL = "https://mooc2-ans.chaoxing.com/mooc2-ans/mycourse/studentcourse?courseid=265825123&clazzid=151266362"


class ParseCase(unittest.TestCase):
    def test_real_mooc2_items(self) -> None:
        items = F.parse_chapters(REAL_MOOC2, PAGE_URL)
        table = {i["title"]: i for i in items}
        self.assertIn("2.1 程序设计语言", table)
        self.assertTrue(table["2.1 程序设计语言"]["done"])
        self.assertIn("2.4 章节测验", table)
        self.assertFalse(table["2.4 章节测验"]["done"])
        self.assertEqual(table["2.4 章节测验"]["pend"], 1)
        self.assertIn("1.1 第一课时", table)
        self.assertFalse(table["1.1 第一课时"]["done"])
        # 「课程信息」没有状态标记，不算任务点
        self.assertNotIn("课程信息", table)

    def test_chapter_url_built_from_ids(self) -> None:
        items = {i["title"]: i for i in F.parse_chapters(REAL_MOOC2, PAGE_URL)}
        url = items["2.4 章节测验"]["url"]
        self.assertIn("studentstudy", url)
        self.assertIn("chapterId=1210028909", url)
        self.assertIn("courseId=265825123", url)
        self.assertIn("clazzid=151266362", url)

    def test_href_preferred(self) -> None:
        html = (
            '<div class="chapter_item" id="cur111" title="视频一">'
            '<a class="clicktitle" href="/mycourse/studentstudy?chapterId=111&courseId=22&clazzid=33&enc=abc">1.1 视频一</a>'
            '<div class="catalog_jindu"><span class="catalog_points_yi">1</span></div></div>'
        )
        items = F.parse_chapters(html, "https://mooc1.chaoxing.com/x")
        self.assertEqual(len(items), 1)
        self.assertEqual(items[0]["url"], "https://mooc1.chaoxing.com/mycourse/studentstudy?chapterId=111&courseId=22&clazzid=33&enc=abc")

    def test_legacy_li_fallback(self) -> None:
        html = """
        <ul>
          <li class="clearfix"><a class="posCatalog_select"><span class="catalog_name">1.1 函数的概念</span></a></li>
          <li class="clearfix"><a class="posCatalog_select"><span class="catalog_name">1.2 极限的定义</span><span class="icon">已完成</span></a></li>
          <li class="clearfix"><a class="posCatalog_select"><span class="catalog_name">1.3 连续与间断</span><span class="icon">未完成</span></a></li>
        </ul>
        """
        items = {i["title"]: i for i in F.parse_chapters(html, PAGE_URL)}
        self.assertFalse(items["1.1 函数的概念"]["done"])
        self.assertTrue(items["1.2 极限的定义"]["done"])
        self.assertFalse(items["1.3 连续与间断"]["done"])
        self.assertEqual(items["1.1 函数的概念"]["url"], PAGE_URL)

    def test_normalize_course_home_url(self) -> None:
        raw = "https://mooc2-ans.chaoxing.com/mooc2-ans/mycourse/stu?courseid=111&clazzid=222&enc=xx"
        self.assertEqual(
            F.normalize_url(raw),
            "https://mooc2-ans.chaoxing.com/mooc2-ans/mycourse/studentcourse?courseid=111&clazzid=222",
        )
        self.assertEqual(F.normalize_url(PAGE_URL), PAGE_URL)

    def test_login_like(self) -> None:
        self.assertTrue(F.looks_like_login("<html><body>请登录后继续</body></html>"))
        self.assertFalse(F.looks_like_login(REAL_MOOC2))


if __name__ == "__main__":
    unittest.main()
