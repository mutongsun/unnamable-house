"""R6 回归测试：PDF 页数（含压缩对象流/未知告警）、状态原子写与 schema、shots 增量 PDF、materials 幂等与 move 冲突。"""

import json
import os
import shutil
import sys
import tempfile
import unittest
import zlib
from unittest.mock import patch

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app import downloads, materials, shots, utils  # noqa: E402
from app import precheck as pc  # noqa: E402


def have_pil() -> bool:
    try:
        import PIL  # noqa: F401
        return True
    except Exception:  # noqa: BLE001
        return False


def write(path, content="x"):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    mode = "wb" if isinstance(content, bytes) else "w"
    with open(path, mode) as f:
        f.write(content)
    return path


def make_image(path, color=(230, 60, 60), size=(240, 160)):
    from PIL import Image
    os.makedirs(os.path.dirname(path), exist_ok=True)
    Image.new("RGB", size, color).save(path)
    return path


def make_compressed_pdf(path, pages=3):
    """把 /Type /Page 全部压进 FlateDecode 对象流的 PDF：明文里看不到 Page 字样。"""
    parts = [b"1 0 obj << /Type /Pages /Kids [%s] /Count %d >>" % (
        b" ".join(b"%d 0 R" % (i + 2) for i in range(pages)), pages)]
    for i in range(pages):
        parts.append(b"%d 0 obj << /Type /Page /Parent 1 0 R >>" % (i + 2))
    blob = zlib.compress(b" ".join(parts))
    data = (b"%%PDF-1.5\n1 0 obj << /Type /ObjStm /N %d /First 0 /Filter /FlateDecode /Length %d >>\nstream\n"
            % (pages + 1, len(blob))) + blob + b"\nendstream\nendobj\n%%EOF\n"
    return write(path, data)


class PdfCountCase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="tidy_pdf_")

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_count_pages_compressed_object_stream(self):
        pdf = make_compressed_pdf(os.path.join(self.tmp, "compressed.pdf"), pages=3)
        with open(pdf, "rb") as f:
            self.assertNotIn(b"/Type /Page", f.read(), "测试前提：明文里不应出现 Page 对象")
        self.assertEqual(pc.count_pages(pdf), 3)

    def test_count_pages_broken_pdf_is_none(self):
        pdf = write(os.path.join(self.tmp, "broken.pdf"), b"%PDF-1.4 broken")
        self.assertIsNone(pc.count_pages(pdf))

    def test_unknown_pages_warn_and_fail_when_limit_set(self):
        root = os.path.join(self.tmp, "20231234_张三_实验3")
        write(os.path.join(root, "实验3报告.pdf"), b"%PDF-1.4 broken")
        write(os.path.join(root, "main.py"), "print(1)\n")
        res = pc.precheck(root, max_mb=1, max_pages=10, out_dir=os.path.join(self.tmp, "out"))
        self.assertFalse(res["ok"])
        self.assertEqual(res["stats"]["pagesUnknown"], 1)
        check = next(c for c in res["checks"] if c["name"].startswith("页数"))
        self.assertFalse(check["ok"])
        self.assertEqual(check["level"], "warn")
        self.assertIn("无法校验页数", check["detail"])
        with open(res["report_path"], encoding="utf-8") as f:
            self.assertIn("无法校验页数", f.read())

    def test_unknown_pages_without_limit_only_warns(self):
        root = os.path.join(self.tmp, "20231234_张三_实验4")
        write(os.path.join(root, "实验4报告.pdf"), b"%PDF-1.4 broken")
        write(os.path.join(root, "main.py"), "print(1)\n")
        res = pc.precheck(root, max_mb=1, max_pages=0, out_dir=os.path.join(self.tmp, "out2"))
        self.assertTrue(res["ok"])
        check = next(c for c in res["checks"] if c["name"] == "页数")
        self.assertEqual(check["level"], "warn")
        self.assertIn("无法校验页数", check["detail"])


@unittest.skipUnless(have_pil(), "需要 Pillow 生成测试图片")
class ShotsIncrementalCase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="tidy_shots_")

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_pdf_incremental_and_state_schema(self):
        src = os.path.join(self.tmp, "in")
        dest = os.path.join(self.tmp, "out")
        make_image(os.path.join(src, "Screenshot_2026-12-18-101530_高等数学.png"))
        res = shots.archive_shots(src, dest, courses=["高等数学"])
        self.assertTrue(res["ok"])
        self.assertEqual(res["archived"], 1)
        self.assertFalse(res["pdfs"][0].get("reused"))
        state_path = os.path.join(dest, ".shots_state.json")
        with open(state_path, encoding="utf-8") as f:
            state = json.load(f)
        self.assertEqual(state["schema"], 1)
        self.assertIn("高等数学", state["pdfs"])
        self.assertFalse(os.path.exists(state_path + ".tmp"))

        # 图片没变：不重渲 PDF，复用已有文件
        with patch("app.shots.make_pdf", side_effect=AssertionError("图片没变不应重渲 PDF")):
            res2 = shots.archive_shots(src, dest, courses=["高等数学"])
        self.assertTrue(res2["ok"])
        self.assertEqual(res2["archived"], 0)
        self.assertTrue(res2["pdfs"][0].get("reused"))

        # 新增一张图：只重渲这门课的 PDF，页数变 2
        make_image(os.path.join(src, "Screenshot_2026-12-19-090000_高等数学.png"), (20, 120, 220))
        res3 = shots.archive_shots(src, dest, courses=["高等数学"])
        self.assertEqual(res3["archived"], 1)
        pdf = next(p for p in res3["pdfs"] if p["course"] == "高等数学")
        self.assertFalse(pdf.get("reused"))
        self.assertEqual(pdf["pages"], 2)
        self.assertEqual(pc.count_pages(pdf["path"]), 2)


class MaterialsFixCase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="tidy_mat_")

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_state_file_idempotent_with_schema(self):
        src = os.path.join(self.tmp, "src")
        dest = os.path.join(self.tmp, "dest")
        write(os.path.join(src, "实验1_结果.csv"), "1,2\n")
        r1 = materials.archive_materials(src, dest)
        self.assertEqual(r1["archived"], 1)
        state_path = os.path.join(dest, ".materials_state.json")
        with open(state_path, encoding="utf-8") as f:
            state = json.load(f)
        self.assertEqual(state["schema"], 1)
        self.assertEqual(len(state["seen"]), 1)
        self.assertFalse(os.path.exists(state_path + ".tmp"))
        with patch("app.materials.shutil.copy2", side_effect=AssertionError("已收过不应再复制")):
            r2 = materials.archive_materials(src, dest)
        self.assertEqual(r2["archived"], 0)
        self.assertEqual(r2["skipped"], 1)
        self.assertEqual(r2["skip_reasons"]["already_seen"], 1)

    def test_copy_same_name_same_size_without_state_skips_with_reason(self):
        src = os.path.join(self.tmp, "src")
        dest = os.path.join(self.tmp, "dest")
        full = write(os.path.join(src, "result.csv"), "A")
        date = materials._mtime_date(full)
        target = os.path.join(dest, "实验九", "%s_result.csv" % date)
        write(target, "B")  # 同名同大小（1 字节），但状态里没有记录
        res = materials.archive_materials(src, dest, experiment="实验九")
        self.assertEqual(res["archived"], 0)
        self.assertEqual(res["skipped"], 1)
        self.assertEqual(res["skip_reasons"]["same_name_same_size"], 1)
        self.assertTrue(os.path.isfile(full))

    def test_move_same_name_same_size_does_not_leave_source(self):
        src = os.path.join(self.tmp, "src2")
        dest = os.path.join(self.tmp, "dest2")
        full = write(os.path.join(src, "result.csv"), "A")
        date = materials._mtime_date(full)
        existing = os.path.join(dest, "实验九", "%s_result.csv" % date)
        write(existing, "B")
        res = materials.archive_materials(src, dest, experiment="实验九", move=True)
        self.assertEqual(res["archived"], 1)
        self.assertEqual(res["skip_reasons"]["same_size_moved_as_new"], 1)
        self.assertFalse(os.path.exists(full), "move 模式下源文件不应滞留")
        self.assertTrue(res["items"][0]["dest"].endswith("(2).csv"))
        self.assertTrue(os.path.isfile(existing))


class DownloadsFixCase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="tidy_dl_")

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_state_schema_and_download_suffix(self):
        src = os.path.join(self.tmp, "dl")
        dest = os.path.join(self.tmp, "out")
        write(os.path.join(src, "a.pdf"), "a")
        write(os.path.join(src, "b.pdf.download"), "part")
        write(os.path.join(src, "c.pdf.part"), "part")
        res = downloads.tidy_downloads(src, dest, courses=[])
        self.assertTrue(res["ok"])
        self.assertEqual(res["copied"], 1)
        self.assertEqual(res["ignored"], 2)
        state_path = os.path.join(dest, ".tidy_state.json")
        with open(state_path, encoding="utf-8") as f:
            state = json.load(f)
        self.assertEqual(state["schema"], 1)
        self.assertFalse(os.path.exists(state_path + ".tmp"))

    def test_is_temp_file_covers_download(self):
        self.assertTrue(utils.is_temp_file("a.pdf.download"))
        self.assertTrue(utils.is_temp_file("~$报告.docx"))
        self.assertFalse(utils.is_temp_file("报告.docx"))


if __name__ == "__main__":
    unittest.main()
