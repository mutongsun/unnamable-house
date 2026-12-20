"""版本对比：文本行级 / docx 段落级。"""

import os
import shutil
import sys
import tempfile
import unittest
import zipfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app.differ import diff_files  # noqa: E402
from app.docio import extract_text  # noqa: E402

DOC_XML = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">
<w:body>%s</w:body></w:document>"""

P = '<w:p><w:r><w:t>%s</w:t></w:r></w:p>'

SLIDE_XML = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<p:sld xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main"
       xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main">
<p:cSld><p:spTree><a:p><a:r><a:t>%s</a:t></a:r></a:p></p:spTree></p:cSld></p:sld>"""


def make_docx(path: str, lines) -> None:
    with zipfile.ZipFile(path, "w") as z:
        z.writestr("word/document.xml", DOC_XML % "".join(P % line for line in lines))


def make_pptx(path: str, lines) -> None:
    with zipfile.ZipFile(path, "w") as z:
        for i, line in enumerate(lines, 1):
            z.writestr("ppt/slides/slide%d.xml" % i, SLIDE_XML % line)


class DiffCase(unittest.TestCase):
    def setUp(self) -> None:
        self.root = tempfile.mkdtemp(prefix="vg_diff_")

    def tearDown(self) -> None:
        shutil.rmtree(self.root, ignore_errors=True)

    def write(self, name: str, text: str) -> str:
        path = os.path.join(self.root, name)
        with open(path, "w", encoding="utf-8") as f:
            f.write(text)
        return path

    def test_text_line_diff(self) -> None:
        a = self.write("a.md", "第一行\n第二行\n第三行\n")
        b = self.write("b.md", "第一行\n第二行改了\n第三行\n第四行\n")
        result = diff_files(a, b)
        self.assertEqual(result["kind"], "code")
        self.assertGreaterEqual(result["stats"]["changed"], 1)
        self.assertGreaterEqual(result["stats"]["added"], 1)
        tags = [row["t"] for row in result["rows"]]
        self.assertIn("add", tags)
        self.assertIn("del", tags)

    def test_identical(self) -> None:
        a = self.write("a.txt", "同样的内容\n")
        b = self.write("b.txt", "同样的内容\n")
        result = diff_files(a, b)
        self.assertEqual(result["stats"], {"added": 0, "removed": 0, "changed": 0})

    def test_docx_paragraphs(self) -> None:
        a = os.path.join(self.root, "实验一.docx")
        b = os.path.join(self.root, "实验一最终.docx")
        make_docx(a, ["实验目的", "掌握排序算法", "实验步骤"])
        make_docx(b, ["实验目的", "掌握排序算法与复杂度分析", "实验步骤", "实验结论"])
        text, kind = extract_text(a)
        self.assertEqual(kind, "docx")
        self.assertIn("掌握排序算法", text)
        result = diff_files(a, b)
        self.assertEqual(result["kind"], "docx")
        self.assertGreaterEqual(result["stats"]["changed"], 1)
        self.assertGreaterEqual(result["stats"]["added"], 1)

    def test_pptx_slides(self) -> None:
        a = os.path.join(self.root, "汇报.pptx")
        b = os.path.join(self.root, "汇报_张三改.pptx")
        make_pptx(a, ["第一页：选题背景", "第二页：方法"])
        make_pptx(b, ["第一页：选题背景", "第二页：方法改进", "第三页：结果"])
        result = diff_files(a, b)
        self.assertEqual(result["kind"], "pptx")
        self.assertGreaterEqual(result["stats"]["added"], 1)

    def test_unsupported(self) -> None:
        a = os.path.join(self.root, "a.pdf")
        b = os.path.join(self.root, "b.pdf")
        with open(a, "wb") as f:
            f.write(b"%PDF-1.4 fake")
        with open(b, "wb") as f:
            f.write(b"%PDF-1.4 fake")
        result = diff_files(a, b)
        self.assertIn("error", result)


if __name__ == "__main__":
    unittest.main()
