"""配置健壮性测试：未知字段容错、损坏备份回退、原子写。"""

import json
import os
import shutil
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app.config import Config  # noqa: E402


class ConfigCase(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.mkdtemp(prefix="vg_cfg_")
        self.path = os.path.join(self.tmp, "config.json")

    def tearDown(self) -> None:
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_unknown_fields_are_ignored_and_bad_courses_skipped(self) -> None:
        raw = {
            "cookie": "c=1",
            "courses": [
                {"id": "c1", "name": "高等数学", "url": "https://mooc2-ans.chaoxing.com/x", "futureField": 1},
                {"id": "c2", "name": "缺地址"},
                {"name": "缺 id"},
                "bad",
            ],
            "schedule": {"interval_min": 20, "unknown": True},
            "behavior": {"poll_sec": 45, "newKnob": 1},
            "topLevelExtra": {"a": 1},
        }
        with open(self.path, "w", encoding="utf-8") as f:
            json.dump(raw, f)
        cfg = Config.load(self.path)
        self.assertEqual([c.id for c in cfg.courses], ["c1"])
        self.assertEqual(cfg.cookie, "c=1")
        self.assertEqual(cfg.schedule.interval_min, 20)
        self.assertEqual(cfg.behavior.poll_sec, 45)

    def test_corrupted_config_is_backed_up_and_falls_back(self) -> None:
        with open(self.path, "w", encoding="utf-8") as f:
            f.write("{broken json")
        cfg = Config.load(self.path)
        self.assertEqual(cfg.courses, [])
        self.assertTrue(os.path.exists(self.path + ".bad"))
        with open(self.path, "r", encoding="utf-8") as f:
            self.assertIsInstance(json.load(f), dict)

    def test_atomic_save_keeps_old_config_on_failure(self) -> None:
        cfg = Config(cookie="old")
        cfg.save(self.path)
        self.assertFalse(os.path.exists(self.path + ".tmp"))

        cfg.cookie = "new"
        with patch("app.config.json.dump", side_effect=OSError("模拟写盘失败")):
            with self.assertRaises(OSError):
                cfg.save(self.path)
        loaded = Config.load(self.path)
        self.assertEqual(loaded.cookie, "old")


if __name__ == "__main__":
    unittest.main()
