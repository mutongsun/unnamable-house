"""扫描正确性回归测试：重复文件去重落库、单次哈希、失败事件、调度互斥、配置原子写。"""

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

from app import scanner as scanner_mod  # noqa: E402
from app import scheduler as scheduler_mod  # noqa: E402
from app.config import Config, Course, Source  # noqa: E402
from app.logger import LogBus  # noqa: E402
from app.scanner import Scanner  # noqa: E402
from app.scheduler import Scheduler  # noqa: E402
from app.state import StateStore  # noqa: E402


class ScannerFixCase(unittest.TestCase):
    def setUp(self) -> None:
        self.root = tempfile.mkdtemp(prefix="cg_fix_")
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

    def test_duplicate_file_is_recorded_and_not_rehashed(self) -> None:
        self.put("作业1.pdf", "same-content")
        first = self.scanner.scan(self.cfg, check_web=False)
        self.assertEqual(first["archived"], 1)

        dup = self.put("作业1-副本.pdf", "same-content")
        os.utime(dup, (time.time() + 5, time.time() + 5))

        calls = {"n": 0}
        real_sha = scanner_mod.sha256_of

        def counting_sha(path):
            calls["n"] += 1
            return real_sha(path)

        with patch.object(scanner_mod, "sha256_of", side_effect=counting_sha):
            second = self.scanner.scan(self.cfg, check_web=False)
        self.assertEqual(second["duplicate"], 1)
        self.assertEqual(calls["n"], 1, "重复文件这一轮只算一次哈希")
        dup_events = [e for e in self.store.events(100) if e["action"] == "重复跳过"]
        self.assertEqual(len(dup_events), 1)
        self.assertEqual([e["name"] for e in dup_events], ["作业1-副本.pdf"])

        # 第三轮：重复文件的路径已被 seen 记住，不再算哈希、不再写重复事件
        calls["n"] = 0
        with patch.object(scanner_mod, "sha256_of", side_effect=counting_sha):
            third = self.scanner.scan(self.cfg, check_web=False)
        self.assertEqual(third["duplicate"], 0)
        self.assertEqual(calls["n"], 0)
        self.assertEqual(len([e for e in self.store.events(100) if e["action"] == "重复跳过"]), 1)

    def test_archive_does_not_hash_twice(self) -> None:
        self.put("讲义.pdf", "content")
        # scanner 自己算一次哈希后传给 archive_file；archive_file 再算就会命中这里的断言
        with patch("app.archiver.sha256_of", side_effect=AssertionError("同一文件不应算两遍哈希")):
            stats = self.scanner.scan(self.cfg, check_web=False)
        self.assertEqual(stats["archived"], 1)

    def test_failed_archive_records_event_and_accurate_summary(self) -> None:
        bad_lib = os.path.join(self.root, "library_is_a_file")
        with open(bad_lib, "w", encoding="utf-8") as f:
            f.write("not a directory")
        self.cfg.library = bad_lib
        self.put("讲义.pdf", "content")
        stats = self.scanner.scan(self.cfg, check_web=False)
        self.assertEqual(stats["failed"], 1)
        self.assertEqual(stats["missing"], 0)
        actions = [e["action"] for e in self.store.events(50)]
        self.assertIn("归档失败", actions)
        summary = [e for e in self.store.events(50) if e["action"] == "扫描完成"][0]
        self.assertIn("1 个源/文件处理失败", summary["note"])
        self.assertNotIn("0 个", summary["note"])

    def test_seen_paths_backfills_from_existing_files(self) -> None:
        path = self.put("旧讲义.pdf", "old-content")
        self.scanner.scan(self.cfg, check_web=False)
        # 模拟老库升级：seen_paths 为空时，重建 StateStore 应从 files 表回填路径
        with self.store.lock:
            self.store.conn.execute("DELETE FROM seen_paths")
            self.store.conn.commit()
        self.store.close()
        self.store = StateStore(os.path.join(self.root, "state.db"))
        st = os.stat(path)
        self.assertTrue(self.store.seen(path, st.st_size, st.st_mtime))


class _BlockingScanner:
    def __init__(self) -> None:
        self.active = 0
        self.max_active = 0
        self.started = threading.Event()
        self.release = threading.Event()

    def scan(self, cfg, only_source_id=None):
        self.active += 1
        self.max_active = max(self.max_active, self.active)
        self.started.set()
        self.release.wait(3)
        self.active -= 1
        return {"scanned": 0}


class SchedulerLockCase(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.mkdtemp(prefix="cg_sched_")
        self.log = LogBus(os.path.join(self.tmp, "logs"))
        scheduler_mod.JOB.update(running=False, stats=None, started="", error="")
        self.fake = _BlockingScanner()
        self.sched = Scheduler(self.fake, self.log)
        self.cfg = Config(library=os.path.join(self.tmp, "lib"))

    def tearDown(self) -> None:
        scheduler_mod.JOB.update(running=False, stats=None, started="", error="")
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_auto_and_manual_scan_do_not_overlap(self) -> None:
        t1 = threading.Thread(target=self.sched.scan_once, kwargs={"cfg": self.cfg})
        t1.start()
        self.assertTrue(self.fake.started.wait(2))
        # 定时扫描进行中：手动「立即扫描」不应再起一轮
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

    def test_scan_async_runs_and_clears_job(self) -> None:
        self.fake.release.set()
        self.assertTrue(self.sched.scan_async())
        for _ in range(100):
            if not scheduler_mod.JOB["running"]:
                break
            time.sleep(0.02)
        self.assertFalse(scheduler_mod.JOB["running"])
        self.assertEqual(self.fake.max_active, 1)


class ConfigAtomicCase(unittest.TestCase):
    def test_atomic_save_keeps_old_config_on_failure(self) -> None:
        tmp = tempfile.mkdtemp(prefix="cg_cfg_")
        path = os.path.join(tmp, "config.json")
        try:
            cfg = Config(library=os.path.join(tmp, "旧课资库"), semester="2026春")
            cfg.save(path)
            with open(path, "r", encoding="utf-8") as f:
                self.assertEqual(json.load(f)["library"], os.path.join(tmp, "旧课资库"))
            self.assertFalse(os.path.exists(path + ".tmp"))

            cfg.library = os.path.join(tmp, "新课资库")
            with patch("app.config.json.dump", side_effect=OSError("模拟磁盘写满")):
                with self.assertRaises(OSError):
                    cfg.save(path)
            loaded = Config.load(path)
            self.assertEqual(loaded.library, os.path.join(tmp, "旧课资库"))
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    def test_unknown_fields_are_ignored_and_bad_entries_skipped(self) -> None:
        tmp = tempfile.mkdtemp(prefix="cg_cfg2_")
        path = os.path.join(tmp, "config.json")
        try:
            raw = {
                "library": tmp,
                "courses": [{"name": "高等数学", "futureField": 1}, {"name": ""}, "bad", {"noName": 1}],
                "sources": [
                    {"id": "s1", "kind": "folder", "path": tmp, "futureField": "x"},
                    {"kind": "folder", "path": tmp},
                    "bad",
                ],
                "schedule": {"interval_min": 15, "unknown": True},
                "behavior": {"notify_tray": False, "unknown": 1},
                "debug_save_html": True,
                "topLevelExtra": {"a": 1},
            }
            with open(path, "w", encoding="utf-8") as f:
                json.dump(raw, f)
            cfg = Config.load(path)
            self.assertEqual([c.name for c in cfg.courses], ["高等数学"])
            self.assertEqual([s.id for s in cfg.sources], ["s1"])
            self.assertEqual(cfg.schedule.interval_min, 15)
            self.assertFalse(cfg.behavior.notify_tray)
            self.assertTrue(cfg.debug_save_html)
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    def test_corrupted_config_is_backed_up_and_falls_back(self) -> None:
        tmp = tempfile.mkdtemp(prefix="cg_cfg3_")
        path = os.path.join(tmp, "config.json")
        try:
            with open(path, "w", encoding="utf-8") as f:
                f.write("{broken json")
            cfg = Config.load(path)
            self.assertEqual([c.name for c in cfg.courses], ["高等数学", "数据结构"], "应回退示例配置")
            self.assertTrue(os.path.exists(path + ".bad"))
            with open(path, "r", encoding="utf-8") as f:
                self.assertIsInstance(json.load(f), dict)
        finally:
            shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    unittest.main()
