"""核心逻辑测试：分类、归档、去重、跳过临时文件。"""

import os
import shutil
import sys
import tempfile
import time
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app import classify as cls  # noqa: E402
from app.config import Config, Course, Source  # noqa: E402
from app.logger import LogBus  # noqa: E402
from app.scanner import Scanner  # noqa: E402
from app.state import StateStore  # noqa: E402


class CoreCase(unittest.TestCase):
    def setUp(self) -> None:
        self.root = tempfile.mkdtemp(prefix="cg_")
        self.src_dir = os.path.join(self.root, "群文件")
        os.makedirs(self.src_dir)
        self.cfg = Config(
            library=os.path.join(self.root, "课资库"),
            semester="2026春",
            courses=[Course(name="高等数学", keywords=["高数"])],
        )
        self.cfg.sources = [
            Source(id="s1", kind="folder", course="高等数学", path=self.src_dir, label="群文件")
        ]
        self.store = StateStore(os.path.join(self.root, "state.db"))
        self.log = LogBus(os.path.join(self.root, "logs"))
        self.scanner = Scanner(self.store, self.log)

    def tearDown(self) -> None:
        self.store.close()
        shutil.rmtree(self.root, ignore_errors=True)

    def put(self, name: str, content: str = "x") -> str:
        path = os.path.join(self.src_dir, name)
        with open(path, "w", encoding="utf-8") as f:
            f.write(content)
        return path

    # ---------- 分类 ----------

    def test_classify(self) -> None:
        self.assertEqual(cls.classify("第8章 级数课件.pptx"), "课件")
        self.assertEqual(cls.classify("期末考试安排.docx"), "考试通知")
        self.assertEqual(cls.classify("实验三报告模板.docx"), "实验")
        self.assertEqual(cls.classify("复习提纲.pdf"), "参考资料")
        self.assertEqual(cls.classify("作业3.pdf"), "作业")
        self.assertEqual(cls.classify("随便一个文件.zip"), "课件")

    # ---------- 归档 ----------

    def test_archive_then_dedupe(self) -> None:
        self.put("第8章 级数课件.pptx", "abc")
        stats = self.scanner.scan(self.cfg, check_web=False)
        self.assertEqual(stats["archived"], 1)

        target = os.path.join(self.cfg.library, "2026春", "高等数学", "课件", "第8章 级数课件.pptx")
        self.assertTrue(os.path.isfile(target))

        # 同一路径再扫：不应重复归档
        again = self.scanner.scan(self.cfg, check_web=False)
        self.assertEqual(again["archived"], 0)

        # 同样的内容换个名字：记为重复，不产生第二个副本
        dup = self.put("副本-级数.pptx", "abc")
        os.utime(dup, (time.time() + 5, time.time() + 5))
        third = self.scanner.scan(self.cfg, check_web=False)
        self.assertEqual(third["archived"], 0)
        self.assertEqual(third["duplicate"], 1)

    def test_course_guessed_from_filename(self) -> None:
        self.cfg.sources[0].course = ""  # 源不绑定课程时，靠文件名关键词猜
        self.put("高数 第9章 多元函数.pptx", "z")
        self.scanner.scan(self.cfg, check_web=False)
        folder = os.path.join(self.cfg.library, "2026春", "高等数学", "课件")
        self.assertEqual(os.listdir(folder), ["高数 第9章 多元函数.pptx"])

    def test_temp_files_skipped(self) -> None:
        self.put("~$草稿.docx", "q")
        self.put("还在下载.pdf.crdownload", "q")
        self.put("空文件.pdf", "")
        stats = self.scanner.scan(self.cfg, check_web=False)
        self.assertEqual(stats["archived"], 0)

    def test_same_name_keeps_both(self) -> None:
        """同名不同内容时保留两份，不覆盖。"""
        self.put("讲义.pdf", "v1")
        self.scanner.scan(self.cfg, check_web=False)
        p = self.put("讲义.pdf", "v2-different")
        os.utime(p, (time.time() + 10, time.time() + 10))
        self.scanner.scan(self.cfg, check_web=False)
        folder = os.path.join(self.cfg.library, "2026春", "高等数学", "课件")
        self.assertEqual(sorted(os.listdir(folder)), ["讲义 (2).pdf", "讲义.pdf"])

    # ---------- 统计 ----------

    def test_today_stats(self) -> None:
        self.put("第1章 绪论.pptx", "a")
        self.put("作业1.pdf", "b")
        self.scanner.scan(self.cfg, check_web=False)
        self.assertEqual(self.store.file_count(), 2)
        self.assertEqual(len(self.store.files_today()), 2)
        self.assertEqual(self.store.files_today_by_course().get("高等数学"), 2)


if __name__ == "__main__":
    unittest.main()
