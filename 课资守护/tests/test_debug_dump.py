"""调试开关：开启时把抓到的原始网页存到 data/debug/，关闭时不动磁盘。"""

import os
import shutil
import sys
import tempfile
import time
import unittest
from unittest.mock import patch

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app import fetcher as F  # noqa: E402
from app.config import Config, Source  # noqa: E402
from app.logger import LogBus  # noqa: E402
from app.state import StateStore  # noqa: E402

PAGE = """
<html><body><ul>
<li><a class="posCatalog_select"><span class="catalog_name">1.1 函数</span>
<span class="icon">未完成</span></a></li>
</ul></body></html>
"""


class DebugDumpCase(unittest.TestCase):
    def setUp(self) -> None:
        self.root = tempfile.mkdtemp(prefix="cg_dbg_")
        self.debug_dir = os.path.join(self.root, "debug")
        self._old_dir = F.DEBUG_DIR
        F.DEBUG_DIR = self.debug_dir
        self.store = StateStore(os.path.join(self.root, "state.db"))
        self.log = LogBus(os.path.join(self.root, "logs"))
        self.cfg = Config(library=os.path.join(self.root, "课资库"))
        self.src = Source(
            id="s9", kind="chaoxing", label="调试源",
            url="https://mooc1.chaoxing.com/x", cookie="cx=1",
        )

    def tearDown(self) -> None:
        F.DEBUG_DIR = self._old_dir
        self.store.close()
        shutil.rmtree(self.root, ignore_errors=True)

    def _run(self) -> None:
        with patch.object(F, "http_get", return_value=PAGE):
            F.fetch_chaoxing(self.cfg, self.store, self.src, self.log)

    def test_dump_when_enabled(self) -> None:
        self.cfg.debug_save_html = True
        self._run()
        files = [f for f in os.listdir(self.debug_dir) if f.endswith(".html")]
        self.assertEqual(len(files), 1)
        self.assertIn("s9", files[0])
        self.assertIn("chaoxing", files[0])
        with open(os.path.join(self.debug_dir, files[0]), encoding="utf-8") as f:
            self.assertIn("1.1 函数", f.read())

    def test_no_dump_when_disabled(self) -> None:
        self.cfg.debug_save_html = False
        self._run()
        self.assertFalse(os.path.exists(self.debug_dir))

    def test_only_latest_60_kept(self) -> None:
        self.cfg.debug_save_html = True
        os.makedirs(self.debug_dir, exist_ok=True)
        past = time.time() - 3600
        for i in range(F.DEBUG_KEEP + 5):
            path = os.path.join(self.debug_dir, "old-%03d.html" % i)
            with open(path, "w", encoding="utf-8") as f:
                f.write("x")
            os.utime(path, (past + i, past + i))
        self._run()
        files = [f for f in os.listdir(self.debug_dir) if f.endswith(".html")]
        self.assertEqual(len(files), F.DEBUG_KEEP)
        self.assertTrue(any("s9" in f for f in files), "最新那份应该保留")


if __name__ == "__main__":
    unittest.main()
