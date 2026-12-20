"""整理守护单元测试：五个子命令的核心逻辑，全部离线、只用临时目录。"""

import os
import shutil
import sys
import tempfile
import time
import unittest
import zipfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app import downloads, materials, shots, slim, utils  # noqa: E402
from app import precheck as pc  # noqa: E402
from app.pdf import make_pdf  # noqa: E402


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


def make_docx(path, pages=6):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with zipfile.ZipFile(path, "w") as z:
        z.writestr("[Content_Types].xml", "<Types/>")
        z.writestr("word/document.xml", "<w:document><w:body><w:p/></w:body></w:document>")
        z.writestr("docProps/app.xml", "<Properties><Pages>%d</Pages></Properties>" % pages)
    return path


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="tidy_")

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def p(self, *parts):
        return os.path.join(self.tmp, *parts)


class PrecheckCase(Base):
    def test_pass_generates_zip_report_and_excludes_cache(self):
        root = self.p("20231234_张三_实验1")
        write(os.path.join(root, "实验1报告.docx"), os.urandom(0))  # 占位后重写
        make_docx(os.path.join(root, "实验1报告.docx"), pages=6)
        write(os.path.join(root, "src", "main.py"), "print('hi')\n")
        write(os.path.join(root, "node_modules", "pkg", "index.js"), "x" * 100)
        write(os.path.join(root, "__pycache__", "main.pyc"), b"pyc")
        out = self.p("out")
        res = pc.precheck(root, max_mb=1, max_pages=10, out_dir=out)
        self.assertTrue(res["ok"], res)
        self.assertEqual(res["stats"]["files"], 2)
        self.assertEqual(res["stats"]["pages"], 6)
        self.assertTrue(os.path.isfile(res["zip_path"]))
        with zipfile.ZipFile(res["zip_path"]) as z:
            names = z.namelist()
        self.assertIn("20231234_张三_实验1/实验1报告.docx", names)
        self.assertIn("20231234_张三_实验1/src/main.py", names)
        self.assertFalse(any("node_modules" in n or "__pycache__" in n for n in names))
        with open(res["report_path"], encoding="utf-8") as f:
            report = f.read()
        self.assertIn("通过", report)
        self.assertIn("缓存目录/临时文件", report)
        self.assertTrue(any(c["level"] == "warn" for c in res["checks"]))

    def test_bad_name_fails_and_as_name_fixes_it(self):
        root = self.p("实验一提交")
        make_docx(os.path.join(root, "实验一报告.docx"), pages=3)
        write(os.path.join(root, "main.py"), "print(1)\n")
        res = pc.precheck(root, max_mb=1, max_pages=10, out_dir=self.p("out"))
        self.assertFalse(res["ok"])
        self.assertEqual(res["zip_path"], "")
        self.assertIn("规范", res["zip_error"])
        res2 = pc.precheck(root, as_name="20231234_李四_实验1", max_mb=1, max_pages=10, out_dir=self.p("out2"))
        self.assertTrue(res2["ok"], res2)
        self.assertTrue(res2["zip_path"].endswith("20231234_李四_实验1.zip"))

    def test_size_missing_and_pages_fail(self):
        root = self.p("20231234_王五_实验2")
        write(os.path.join(root, "实验2报告.docx"), b"0" * (2 * 1024 * 1024))
        res = pc.precheck(root, max_mb=1, max_pages=10, out_dir=self.p("out"))
        self.assertFalse(res["ok"])
        self.assertTrue(any("超出上限" in c["detail"] for c in res["checks"] if not c["ok"]))
        self.assertTrue(any("缺少「源码」" in c["detail"] or "缺少「实验报告」" in c["detail"] for c in res["checks"] if not c["ok"]))
        make_docx(os.path.join(root, "实验2报告.docx"), pages=40)
        res2 = pc.precheck(root, require="源码=*.py", max_mb=20, max_pages=10, out_dir=self.p("out2"))
        self.assertFalse(res2["ok"])
        self.assertTrue(any(c["name"].startswith("页数") and not c["ok"] for c in res2["checks"]))

    def test_count_pages_docx_and_pdf(self):
        docx = make_docx(self.p("a.docx"), pages=7)
        self.assertEqual(pc.count_pages(docx), 7)
        self.assertIsNone(pc.count_pages(write(self.p("note.md"), "hello")))
        if have_pil():
            img = make_image(self.p("p.png"))
            pdf = self.p("a.pdf")
            self.assertEqual(make_pdf([img, img, img, img], pdf, title="测试"), 4)
            self.assertEqual(pc.count_pages(pdf), 4)

    def test_require_parser(self):
        groups = pc.parse_require("报告=*.docx|*.pdf; 源码=*.py,*.c")
        self.assertEqual([g[0] for g in groups], ["报告", "源码"])
        self.assertEqual(groups[0][1], ["*.docx", "*.pdf"])
        self.assertEqual(groups[1][1], ["*.py", "*.c"])
        self.assertEqual(pc.parse_require(""), [])


class SlimCase(Base):
    def _project(self):
        proj = self.p("proj")
        write(os.path.join(proj, "README.md"), "# demo\n")
        write(os.path.join(proj, "code", "app.py"), "print(1)\n")
        write(os.path.join(proj, "code", "data.json"), '{"a":1}')
        write(os.path.join(proj, "node_modules", "pkg", "index.js"), "x" * 300000)
        write(os.path.join(proj, ".venv", "lib", "a.py"), "x" * 1000)
        write(os.path.join(proj, "__pycache__", "app.cpython-312.pyc"), b"pyc")
        write(os.path.join(proj, "build", "out.bin"), b"b" * 5000)
        write(os.path.join(proj, "dist", "a.bin"), b"d" * 5000)
        write(os.path.join(proj, ".git", "config"), "[core]\n")
        write(os.path.join(proj, "debug.log"), "log line\n")
        write(os.path.join(proj, ".DS_Store"), b"junk")
        return proj

    def test_excludes_caches_and_generates_manifest(self):
        proj = self._project()
        out_zip = self.p("dist", "slim.zip")
        manifest = self.p("dist", "清单.md")
        res = slim.build_slim(proj, out_zip, manifest_path=manifest)
        self.assertTrue(res["ok"], res)
        with zipfile.ZipFile(out_zip) as z:
            names = set(z.namelist())
        self.assertEqual(names, {"README.md", "code/app.py", "code/data.json"})
        self.assertTrue(os.path.isfile(manifest))
        with open(manifest, encoding="utf-8") as f:
            text = f.read()
        self.assertIn("打包减重清单", text)
        self.assertIn("node_modules/", text)
        self.assertIn("目录树", text)
        excl_paths = {e["path"] for e in res["excluded"]}
        self.assertIn("node_modules/", excl_paths)
        self.assertTrue(any(e["path"] == ".venv/" for e in res["excluded"]))
        self.assertTrue(any(e["path"] == ".git/" for e in res["excluded"]))
        self.assertTrue(any(e["path"] == "debug.log" for e in res["excluded"]))
        self.assertGreater(res["saved_size"], 300000)
        self.assertEqual(res["kept_files"], 3)

    def test_keep_git_and_max_mb(self):
        proj = self._project()
        out_zip = self.p("dist", "withgit.zip")
        res = slim.build_slim(proj, out_zip, keep_git=True)
        self.assertTrue(res["ok"])
        with zipfile.ZipFile(out_zip) as z:
            self.assertIn(".git/config", z.namelist())
        bad = slim.build_slim(proj, self.p("dist", "x.zip"), max_mb=0.00001)
        self.assertFalse(bad["ok"])
        self.assertIn("超过上限", bad["message"])


class MaterialsCase(Base):
    def test_archive_layout_idempotent_and_manifest(self):
        src = self.p("lab_out")
        write(os.path.join(src, "实验2_数据.csv"), "a,b\n1,2\n")
        write(os.path.join(src, "实验1 报告.docx"), "doc")
        write(os.path.join(src, "Lab3_输出.log"), "log")
        write(os.path.join(src, "杂项备注.txt"), "note")
        write(os.path.join(src, "~$临时.docx"), "tmp")
        ts = time.mktime((2026, 12, 18, 12, 0, 0, 0, 0, -1))
        for name in os.listdir(src):
            os.utime(os.path.join(src, name), (ts, ts))
        dest = self.p("报告素材")
        res = materials.archive_materials(src, dest)
        self.assertTrue(res["ok"])
        self.assertEqual(res["archived"], 4)
        self.assertEqual(res["by_exp"], {"实验2": 1, "实验1": 1, "Lab3": 1, "未分类": 1})
        self.assertTrue(os.path.isfile(os.path.join(dest, "实验2", "2026-12-18_实验2_数据.csv")))
        self.assertTrue(os.path.isfile(os.path.join(dest, "Lab3", "2026-12-18_Lab3_输出.log")))
        self.assertTrue(os.path.isfile(os.path.join(dest, "未分类", "2026-12-18_杂项备注.txt")))
        with open(os.path.join(dest, "素材清单.md"), encoding="utf-8") as f:
            manifest = f.read()
        self.assertIn("## 实验2（1 个文件）", manifest)
        self.assertIn("实验2_数据.csv", manifest)
        res2 = materials.archive_materials(src, dest)
        self.assertEqual(res2["archived"], 0)
        self.assertEqual(res2["skipped"], 4)
        self.assertEqual(materials.guess_experiment("第3次实验数据.png"), "第3次")

    def test_override_experiment_and_move(self):
        src = self.p("src2")
        write(os.path.join(src, "result.csv"), "1,2")
        dest = self.p("dest2")
        res = materials.archive_materials(src, dest, experiment="实验九", move=True)
        self.assertEqual(res["archived"], 1)
        self.assertTrue(os.path.isfile(res["items"][0]["dest"]))
        self.assertFalse(os.path.exists(os.path.join(src, "result.csv")))


@unittest.skipUnless(have_pil(), "需要 Pillow 生成测试图片")
class ShotsCase(Base):
    def test_rename_archive_pdf_and_idempotent(self):
        src = self.p("shots_in")
        make_image(os.path.join(src, "Screenshot_2026-12-18-101530_高等数学.png"))
        make_image(os.path.join(src, "Screenshot_2026-12-18-102000_线性代数.jpg"), (20, 120, 220))
        make_image(os.path.join(src, "IMG_20261219_090000_数据结构.jpg"), (30, 200, 90))
        make_image(os.path.join(src, "misc_photo.png"), (200, 200, 30))
        write(os.path.join(src, "readme.txt"), "not an image")
        dest = self.p("复习归档")
        res = shots.archive_shots(src, dest, courses=["高等数学", "线性代数", "数据结构"])
        self.assertTrue(res["ok"], res)
        self.assertEqual(res["archived"], 4)
        self.assertEqual(res["by_course"], {"高等数学": 1, "线性代数": 1, "数据结构": 1, "未分类": 1})
        self.assertTrue(os.path.isfile(os.path.join(dest, "images", "高等数学", "2026-12-18_101530_高等数学_01.png")))
        self.assertTrue(os.path.isfile(os.path.join(dest, "images", "线性代数", "2026-12-18_102000_线性代数_01.jpg")))
        self.assertTrue(os.path.isfile(os.path.join(dest, "images", "数据结构", "2026-12-19_090000_数据结构_01.jpg")))
        pdfs = {p["course"]: p for p in res["pdfs"]}
        self.assertEqual(set(pdfs.keys()), {"高等数学", "线性代数", "数据结构", "未分类"})
        self.assertEqual(pdfs["高等数学"]["pages"], 1)
        self.assertEqual(pc.count_pages(pdfs["高等数学"]["path"]), 1)
        with open(os.path.join(dest, "截图归档清单.md"), encoding="utf-8") as f:
            manifest = f.read()
        self.assertIn("复习 PDF", manifest)
        self.assertIn("高等数学", manifest)
        res2 = shots.archive_shots(src, dest, courses=["高等数学", "线性代数", "数据结构"])
        self.assertEqual(res2["archived"], 0)
        self.assertEqual(res2["skipped"], 4)

    def test_parse_when(self):
        ts = time.mktime((2026, 1, 2, 3, 4, 5, 0, 0, -1))
        self.assertEqual(shots.parse_when("Screenshot_2026-12-18-101530_a.png", ts), ("2026-12-18", "101530"))
        self.assertEqual(shots.parse_when("wx_20261219_090000.png", ts), ("2026-12-19", "090000"))
        self.assertEqual(shots.parse_when("无日期.png", ts), ("2026-01-02", "030405"))

    def test_multi_page_pdf(self):
        imgs = [make_image(self.p("i%d.jpg" % i), (i * 40, 60, 90)) for i in range(3)]
        out = self.p("multi.pdf")
        self.assertEqual(make_pdf(imgs, out, title="复习"), 3)
        self.assertEqual(pc.count_pages(out), 3)


class DownloadsCase(Base):
    def test_classify_copy_keep_original_and_today_list(self):
        src = self.p("Downloads")
        dest = self.p("归位")
        write(os.path.join(src, "高等数学第3章.pdf"), "pdf")
        write(os.path.join(src, "线性代数作业.docx"), "docx")
        write(os.path.join(src, "线代笔记.docx"), "docx2")
        write(os.path.join(src, "数据结构课设.zip"), "zip")
        write(os.path.join(src, "setup.exe"), "exe")
        write(os.path.join(src, "截图.png"), "png")
        write(os.path.join(src, "half.crdownload"), "part")
        write(os.path.join(src, "unknown.xyz"), "other")
        res = downloads.tidy_downloads(src, dest, courses=["高等数学", "线性代数"])
        self.assertTrue(res["ok"], res)
        self.assertEqual(res["copied"], 6)
        self.assertEqual(res["ignored"], 2)
        self.assertTrue(os.path.isfile(os.path.join(dest, "课资库", "高等数学", "高等数学第3章.pdf")))
        self.assertTrue(os.path.isfile(os.path.join(dest, "课资库", "线性代数", "线性代数作业.docx")))
        self.assertTrue(os.path.isfile(os.path.join(dest, "课程资料", "线代笔记.docx")))
        self.assertTrue(os.path.isfile(os.path.join(dest, "项目源码", "数据结构课设.zip")))
        self.assertTrue(os.path.isfile(os.path.join(dest, "安装包", "setup.exe")))
        self.assertTrue(os.path.isfile(os.path.join(dest, "图片素材", "截图.png")))
        # 原文件一个都不能少
        for name in ["高等数学第3章.pdf", "setup.exe", "half.crdownload"]:
            self.assertTrue(os.path.isfile(os.path.join(src, name)))
        list_path = res["today_list"]
        self.assertTrue(os.path.isfile(list_path))
        self.assertIn(utils.today(), os.path.basename(list_path))
        with open(list_path, encoding="utf-8") as f:
            text = f.read()
        self.assertIn("课资库 · 高等数学", text)
        self.assertIn("setup.exe", text)
        # 再跑一次：不重复复制，清单仍然保留今天已归位的记录
        res2 = downloads.tidy_downloads(src, dest, courses=["高等数学", "线性代数"])
        self.assertEqual(res2["copied"], 0)
        self.assertEqual(res2["skipped"], 6)
        with open(list_path, encoding="utf-8") as f:
            text2 = f.read()
        self.assertIn("高等数学第3章.pdf", text2)
        self.assertEqual(text2.count("| 课资库 · 高等数学 |"), 1)

    def test_min_age_filters_fresh_files(self):
        src = self.p("dl2")
        dest = self.p("dest_dl2")
        write(os.path.join(src, "new.pdf"), "new")
        res = downloads.tidy_downloads(src, dest, courses=[], min_age_sec=3600)
        self.assertEqual(res["copied"], 0)
        self.assertEqual(res["ignored"], 1)
        self.assertFalse(os.path.exists(os.path.join(dest, "课程资料", "new.pdf")))


if __name__ == "__main__":
    unittest.main()
