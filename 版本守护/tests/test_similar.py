"""名称归一化与相似度：判断「这是不是同一份作业」。"""

import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app.similar import name_similarity, normalize_name, simhash, text_similarity  # noqa: E402


class NormalizeCase(unittest.TestCase):
    def test_strip_version_words(self) -> None:
        cases = {
            "实验一最终": "实验一",
            "实验一最终2": "实验一",
            "实验一真的最终": "实验一",
            "实验一(1)": "实验一",
            "实验一（最终版）": "实验一",
            "实验一 v2": "实验一",
            "实验一_备份": "实验一",
            "实验一最终版(2)": "实验一",
        }
        for raw, expect in cases.items():
            self.assertEqual(normalize_name(raw), expect, raw)

    def test_keep_meaningful_names(self) -> None:
        self.assertEqual(normalize_name("main_final"), "main")
        self.assertEqual(normalize_name("main_备份"), "main")
        self.assertEqual(normalize_name("论文_备份"), "论文")
        self.assertEqual(normalize_name("数据结构大作业"), "数据结构大作业")

    def test_name_similarity(self) -> None:
        self.assertEqual(name_similarity("实验一", "实验一"), 1.0)
        self.assertGreater(name_similarity("实验一", "实验一报告"), 0.7)
        self.assertLess(name_similarity("实验一", "英语论文"), 0.4)


class SimhashCase(unittest.TestCase):
    def test_same_text(self) -> None:
        text = "这是同一份实验报告的内容，讲的是排序算法和时间复杂度分析。" * 3
        h1, h2 = simhash(text), simhash(text)
        self.assertEqual(h1, h2)
        self.assertGreater(text_similarity(h1, h2), 0.99)

    def test_different_text(self) -> None:
        a = simhash("排序算法：快速排序与归并排序的复杂度分析。" * 3)
        b = simhash("英语论文：从语料库看被动语态的使用习惯。" * 3)
        self.assertLess(text_similarity(a, b), 0.75)

    def test_empty_text(self) -> None:
        self.assertEqual(simhash(""), 0)
        self.assertEqual(text_similarity(0, 0), 0.0)


if __name__ == "__main__":
    unittest.main()
