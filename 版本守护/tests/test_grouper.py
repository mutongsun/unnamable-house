"""扫描与归组端到端：真实临时文件夹，不动用户文件。"""

import os
import shutil
import sys
import tempfile
import time
import unittest
import zipfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app.config import Config, Folder  # noqa: E402
from app.grouper import Grouper  # noqa: E402
from app.logger import LogBus  # noqa: E402
from app.state import StateStore  # noqa: E402

DOC_XML = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">
<w:body><w:p><w:r><w:t>%s</w:t></w:r></w:p></w:body></w:document>"""


def make_docx(path: str, text: str) -> None:
    with zipfile.ZipFile(path, "w") as z:
        z.writestr("word/document.xml", DOC_XML % text)


class GrouperCase(unittest.TestCase):
    def setUp(self) -> None:
        self.root = tempfile.mkdtemp(prefix="vg_group_")
        self.folder = os.path.join(self.root, "作业")
        os.makedirs(self.folder)
        self.store = StateStore(os.path.join(self.root, "state.db"))
        self.log = LogBus(os.path.join(self.root, "logs"))
        self.grouper = Grouper(self.store, self.log)
        self.cfg = Config(folders=[Folder(id="f1", path=self.folder)])

    def tearDown(self) -> None:
        self.store.close()
        shutil.rmtree(self.root, ignore_errors=True)

    def touch(self, name: str, text: str, mtime: float, docx: bool = False) -> str:
        path = os.path.join(self.folder, name)
        if docx:
            make_docx(path, text)
        else:
            with open(path, "w", encoding="utf-8") as f:
                f.write(text)
        os.utime(path, (mtime, mtime))
        return path

    def test_groups_versions_and_current(self) -> None:
        base = time.time() - 3000
        self.touch("实验一.md", "实验一：冒泡排序与快速排序的实现。\n", base)
        self.touch("实验一最终.md", "实验一：冒泡排序与快速排序的实现，加上复杂度分析。\n", base + 600)
        self.touch("实验一最终2.md", "实验一：冒泡排序、快速排序与归并排序，含复杂度分析。\n", base + 1200)
        self.touch("英语论文.md", "英语论文：被动语态的语料库分析。\n", base + 60)

        stats = self.grouper.scan(self.cfg)
        self.assertEqual(stats["added"], 4)
        self.assertEqual(stats["new_groups"], 2)
        self.assertEqual(stats["new_versions"], 0, "首次接入只登记新分组，不刷「新版本」")

        groups = {g["title"]: self.store.group_view(g["id"]) for g in self.store.groups()}
        self.assertIn("实验一", groups)
        exp = groups["实验一"]
        self.assertEqual([v["version"] for v in exp["versions"]], [1, 2, 3])
        self.assertTrue(exp["versions"][-1]["current"])
        self.assertEqual(exp["versions"][-1]["name"], "实验一最终2.md")
        self.assertEqual(self.store.stats_counts()["todayVersions"], 0)

        actions = [e["action"] for e in self.store.events(20)]
        self.assertIn("新分组", actions)
        self.assertNotIn("新版本", actions)

    def test_new_version_after_baseline(self) -> None:
        base = time.time() - 900
        self.touch("实验四.md", "实验四：第一版。\n", base)
        self.grouper.scan(self.cfg)
        self.touch("实验四最终.md", "实验四：第一版，补充了结论。\n", base + 60)
        stats = self.grouper.scan(self.cfg)
        self.assertEqual(stats["new_versions"], 1)
        actions = [e["action"] for e in self.store.events(20)]
        self.assertIn("新版本", actions)
        self.assertEqual(self.store.stats_counts()["todayVersions"], 1)

    def test_rescan_is_cheap(self) -> None:
        now = time.time() - 100
        self.touch("实验二.md", "实验二内容", now)
        self.grouper.scan(self.cfg)
        stats = self.grouper.scan(self.cfg)
        self.assertEqual(stats["added"], 0)
        self.assertEqual(stats["skipped"], 1)
        events = self.store.events(3)
        self.assertEqual(events[0]["action"], "扫描完成")
        self.assertIn("没有变化", events[0]["note"])

    def test_duplicate_copy(self) -> None:
        now = time.time() - 100
        self.touch("论文.md", "同一份论文正文。", now)
        path = self.touch("论文_备份.md", "同一份论文正文。", now + 50)
        self.grouper.scan(self.cfg)
        view = [self.store.group_view(g["id"]) for g in self.store.groups()][0]
        dup = [v for v in view["versions"] if v["dupOf"]]
        self.assertEqual(len(dup), 1, "内容相同的副本要标成重复")
        self.assertEqual(dup[0]["name"], os.path.basename(path))
        actions = [e["action"] for e in self.store.events(20)]
        self.assertIn("重复文件", actions)

    def test_docx_version_and_content_update(self) -> None:
        now = time.time() - 200
        first = self.touch("报告.docx", "实验目的：了解排序算法。", now, docx=True)
        self.grouper.scan(self.cfg)
        # 改同一份文件的内容
        make_docx(first, "实验目的：了解排序算法与复杂度。")
        os.utime(first, (now + 10, now + 10))
        self.grouper.scan(self.cfg)
        actions = [e["action"] for e in self.store.events(20)]
        self.assertIn("内容更新", actions)

    def test_missing_folder(self) -> None:
        self.cfg.folders.append(Folder(id="f2", path=os.path.join(self.root, "不存在")))
        stats = self.grouper.scan(self.cfg)
        self.assertEqual(stats["missing"], 1)

    def test_restored_copy_becomes_new_version(self) -> None:
        """恢复副本即使内容和旧版一样，也算新版本，不会被当成重复。"""
        base = time.time() - 700
        first = self.touch("实验五.md", "实验五：原始版本内容。\n", base)
        self.grouper.scan(self.cfg)
        restored = os.path.join(self.folder, "实验五_恢复_v1_20261220.md")
        shutil.copy2(first, restored)
        os.utime(restored, (base + 500, base + 500))
        self.grouper.scan(self.cfg)

        gid = self.store.groups()[0]["id"]
        view = self.store.group_view(gid)
        versions = [(v["version"], v["name"], v["dupOf"]) for v in view["versions"]]
        self.assertEqual(len(versions), 2, versions)
        self.assertEqual(versions[-1][0], 2)
        self.assertTrue(view["versions"][-1]["current"], "恢复回来的副本应成为当前版")
        self.assertEqual(versions[-1][2], 0, "恢复副本不标重复")

    def test_group_work_multi_person(self) -> None:
        """「小组汇报」和「小组汇报_张三改」应归到一组；「实验一」「实验二」不能混。"""
        base = time.time() - 800
        make_docx(os.path.join(self.folder, "小组汇报.docx"), "第一页：选题背景\n第二页：方法")
        make_docx(os.path.join(self.folder, "小组汇报_张三改.docx"),
                  "第一页：选题背景\n第二页：方法改进\n第三页：结果")
        os.utime(os.path.join(self.folder, "小组汇报.docx"), (base, base))
        os.utime(os.path.join(self.folder, "小组汇报_张三改.docx"), (base + 300, base + 300))

        self.touch("实验一.md", "实验目的：掌握排序算法。\n实验步骤：写代码并测试。\n", base + 10)
        self.touch("实验二.md", "实验目的：掌握排序算法。\n实验步骤：写代码并测试。\n", base + 20)

        self.grouper.scan(self.cfg)
        titles = [g["title"] for g in self.store.groups()]
        self.assertIn("小组汇报", titles)
        self.assertNotIn("小组汇报 张三改", titles)
        self.assertIn("实验一", titles)
        self.assertIn("实验二", titles, "同模板但编号不同的作业必须分开")
        view = next(self.store.group_view(g["id"]) for g in self.store.groups()
                    if g["title"] == "小组汇报")
        self.assertEqual(len(view["versions"]), 2)

    def test_group_title_prefers_shorter_name(self) -> None:
        """先扫到「小组汇报_张三改」再看「小组汇报」时，组名也要归成更短的基础名，不受目录枚举顺序影响。"""
        base = time.time() - 800
        long_name = os.path.join(self.folder, "小组汇报_张三改.docx")
        make_docx(long_name, "第一页：选题背景\n第二页：方法改进\n第三页：结果")
        os.utime(long_name, (base + 300, base + 300))
        self.grouper.scan(self.cfg)
        self.assertTrue(self.store.groups(), "先扫长名应建立分组")

        short_name = os.path.join(self.folder, "小组汇报.docx")
        make_docx(short_name, "第一页：选题背景\n第二页：方法")
        os.utime(short_name, (base, base))
        self.grouper.scan(self.cfg)

        titles = [g["title"] for g in self.store.groups()]
        self.assertEqual(titles, ["小组汇报"])
        gid = self.store.groups()[0]["id"]
        self.assertEqual(len(self.store.group_view(gid)["versions"]), 2)


if __name__ == "__main__":
    unittest.main()
