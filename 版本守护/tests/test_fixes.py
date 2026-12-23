"""R5 回归测试：编号保留、删除对账、配置容错/原子写、聚合视图一致、diff 行数上限、调度互斥。"""

import json
import os
import shutil
import sys
import tempfile
import threading
import time
import unittest
from unittest.mock import patch

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app import grouper as grouper_mod  # noqa: E402
from app import scheduler as scheduler_mod  # noqa: E402
from app.config import Config, Folder  # noqa: E402
from app.differ import MAX_LINES, diff_files  # noqa: E402
from app.grouper import Grouper  # noqa: E402
from app.logger import LogBus  # noqa: E402
from app.scheduler import Scheduler  # noqa: E402
from app.similar import normalize_name  # noqa: E402
from app.state import StateStore  # noqa: E402


class NormalizeCase(unittest.TestCase):
    def test_numbers_of_assignments_are_kept(self) -> None:
        self.assertEqual(normalize_name("实验1"), "实验1")
        self.assertEqual(normalize_name("实验2"), "实验2")
        self.assertEqual(normalize_name("作业12"), "作业12")
        self.assertNotEqual(normalize_name("实验1"), normalize_name("实验2"))

    def test_version_numbers_after_version_words_are_stripped(self) -> None:
        self.assertEqual(normalize_name("实验1最终2"), "实验1")
        self.assertEqual(normalize_name("实验一最终2"), "实验一")
        self.assertEqual(normalize_name("实验一最终版3"), "实验一")
        self.assertEqual(normalize_name("实验1_副本"), "实验1")


class GrouperFixCase(unittest.TestCase):
    def setUp(self) -> None:
        self.root = tempfile.mkdtemp(prefix="vg_fix_")
        self.folder = os.path.join(self.root, "作业")
        os.makedirs(self.folder)
        self.store = StateStore(os.path.join(self.root, "state.db"))
        self.log = LogBus(os.path.join(self.root, "logs"))
        self.grouper = Grouper(self.store, self.log)
        self.cfg = Config(folders=[Folder(id="f1", path=self.folder)])

    def tearDown(self) -> None:
        self.store.close()
        shutil.rmtree(self.root, ignore_errors=True)

    def touch(self, name: str, text: str, mtime: float) -> str:
        path = os.path.join(self.folder, name)
        with open(path, "w", encoding="utf-8") as f:
            f.write(text)
        os.utime(path, (mtime, mtime))
        return path

    def titles(self):
        return sorted(g["title"] for g in self.store.groups())

    def test_numbered_assignments_stay_separate(self) -> None:
        base = time.time() - 600
        self.touch("实验1.md", "实验1：内容甲。\n", base)
        self.touch("实验2.md", "实验2：内容乙。\n", base + 10)
        self.grouper.scan(self.cfg)
        self.assertEqual(self.titles(), ["实验1", "实验2"])

    def test_deleted_file_is_pruned_and_group_rebuilt(self) -> None:
        base = time.time() - 600
        self.touch("实验一.md", "实验一：第一版。\n", base)
        self.touch("实验一最终.md", "实验一：第一版，补充了结论。\n", base + 60)
        self.touch("英语论文.md", "英语论文：语料分析。\n", base + 30)
        self.grouper.scan(self.cfg)
        self.assertEqual(sorted(self.titles()), ["实验一", "英语论文"])
        self.assertEqual(len(self.store.groups()), 2)

        # 删掉一个版本：索引记录清理，组里剩 1 个版本且重排为 v1
        os.remove(os.path.join(self.folder, "实验一最终.md"))
        stats = self.grouper.scan(self.cfg)
        self.assertEqual(stats["removed"], 1)
        exp = next(g for g in self.store.groups() if g["title"] == "实验一")
        view = self.store.group_view(int(exp["id"]))
        self.assertEqual([(v["name"], v["version"]) for v in view["versions"]], [("实验一.md", 1)])
        actions = [e["action"] for e in self.store.events(30)]
        self.assertIn("清理索引", actions)

        # 删掉某组的全部文件：空分组一起解散
        os.remove(os.path.join(self.folder, "英语论文.md"))
        stats2 = self.grouper.scan(self.cfg)
        self.assertEqual(stats2["removed"], 1)
        self.assertEqual(self.titles(), ["实验一"])

    def test_truncated_scan_does_not_prune(self) -> None:
        base = time.time() - 600
        self.touch("a.md", "a\n", base)
        self.touch("b.md", "b\n", base + 1)
        self.touch("c.md", "c\n", base + 2)
        self.grouper.scan(self.cfg)
        self.assertEqual(len(self.store.all_files()), 3)

        os.remove(os.path.join(self.folder, "c.md"))
        with patch.object(grouper_mod, "MAX_FILES", 1):
            stats = self.grouper.scan(self.cfg)
        self.assertEqual(stats["removed"], 0, "遍历被截断时不能清理，避免误删还没看到的文件")
        self.assertEqual(len(self.store.all_files()), 3)

    def test_group_views_match_single_views(self) -> None:
        base = time.time() - 600
        self.touch("实验一.md", "实验一：第一版。\n", base)
        self.touch("实验一最终.md", "实验一：第一版，补充。\n", base + 60)
        self.touch("英语论文.md", "英语论文。\n", base + 30)
        self.grouper.scan(self.cfg)
        bulk = {v["id"]: v for v in self.store.group_views()}
        single = {int(g["id"]): self.store.group_view(int(g["id"])) for g in self.store.groups()}
        self.assertEqual(bulk, single)


class ConfigCase(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.mkdtemp(prefix="vg_cfg_")
        self.path = os.path.join(self.tmp, "config.json")

    def tearDown(self) -> None:
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_unknown_fields_are_ignored(self) -> None:
        raw = {
            "folders": [
                {"id": "f1", "path": self.tmp, "label": "作业", "enabled": True, "created": "",
                 "futureField": 123},
                {"id": "bad_no_path"},
                "not-a-dict",
            ],
            "group": {"name_sim": 0.9, "unknown_knob": True},
            "schedule": {"interval_min": 15, "legacy": "x"},
            "behavior": {"restore_tag": "_旧版", "other": 1},
            "topLevelExtra": {"a": 1},
        }
        with open(self.path, "w", encoding="utf-8") as f:
            json.dump(raw, f)
        cfg = Config.load(self.path)
        self.assertEqual([f.id for f in cfg.folders], ["f1"])
        self.assertEqual(cfg.group.name_sim, 0.9)
        self.assertEqual(cfg.schedule.interval_min, 15)
        self.assertEqual(cfg.behavior.restore_tag, "_旧版")

    def test_corrupted_config_falls_back_with_backup(self) -> None:
        with open(self.path, "w", encoding="utf-8") as f:
            f.write("{broken json")
        cfg = Config.load(self.path)
        self.assertIsInstance(cfg, Config)
        self.assertTrue(os.path.exists(self.path + ".bad"), "损坏的配置应另存备份")
        with open(self.path, "r", encoding="utf-8") as f:
            self.assertIsInstance(json.load(f), dict)

    def test_atomic_save_keeps_old_file_on_failure(self) -> None:
        cfg = Config(folders=[Folder(id="f1", path=self.tmp, label="旧")])
        cfg.save(self.path)
        self.assertFalse(os.path.exists(self.path + ".tmp"))

        cfg.folders[0].label = "新"
        with patch("app.config.json.dump", side_effect=OSError("模拟写盘失败")):
            with self.assertRaises(OSError):
                cfg.save(self.path)
        loaded = Config.load(self.path)
        self.assertEqual(loaded.folders[0].label, "旧")


class DiffLimitCase(unittest.TestCase):
    def test_long_text_is_capped_by_line_limit(self) -> None:
        tmp = tempfile.mkdtemp(prefix="vg_diff_")
        try:
            a = os.path.join(tmp, "a.txt")
            b = os.path.join(tmp, "b.txt")
            lines = ["line %d" % i for i in range(MAX_LINES + 500)]
            with open(a, "w", encoding="utf-8") as f:
                f.write("\n".join(lines) + "\n")
            lines2 = list(lines)
            lines2[0] = "line 0 changed"
            with open(b, "w", encoding="utf-8") as f:
                f.write("\n".join(lines2) + "\n")
            res = diff_files(a, b)
            self.assertTrue(res["truncated"])
            self.assertEqual(res["lineLimit"], MAX_LINES)
            self.assertEqual(res["lines"], [MAX_LINES + 500, MAX_LINES + 500])
        finally:
            shutil.rmtree(tmp, ignore_errors=True)


class _BlockingGrouper:
    def __init__(self) -> None:
        self.active = 0
        self.max_active = 0
        self.started = threading.Event()
        self.release = threading.Event()

    def scan(self, cfg, only_folder_id=None):
        self.active += 1
        self.max_active = max(self.max_active, self.active)
        self.started.set()
        self.release.wait(3)
        self.active -= 1
        return {"scanned": 0}


class SchedulerLockCase(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.mkdtemp(prefix="vg_sched_")
        self.log = LogBus(os.path.join(self.tmp, "logs"))
        scheduler_mod.JOB.update(running=False, stats=None, started="", error="")
        self.fake = _BlockingGrouper()
        self.sched = Scheduler(self.fake, self.log)
        self.cfg = Config()

    def tearDown(self) -> None:
        scheduler_mod.JOB.update(running=False, stats=None, started="", error="")
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_auto_and_manual_scan_do_not_overlap(self) -> None:
        t1 = threading.Thread(target=self.sched.scan_once, kwargs={"cfg": self.cfg})
        t1.start()
        self.assertTrue(self.fake.started.wait(2))
        self.assertFalse(self.sched.scan_async())
        t2 = threading.Thread(target=self.sched.scan_once, kwargs={"cfg": self.cfg})
        t2.start()
        time.sleep(0.15)
        self.fake.release.set()
        t1.join(3)
        t2.join(3)
        self.assertFalse(t1.is_alive())
        self.assertFalse(t2.is_alive())
        self.assertEqual(self.fake.max_active, 1)


if __name__ == "__main__":
    unittest.main()
