"""状态库：版本编号、重复标记、分组视图与文件夹清理。"""

import os
import shutil
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app.state import StateStore  # noqa: E402


class StoreCase(unittest.TestCase):
    def setUp(self) -> None:
        self.root = tempfile.mkdtemp(prefix="vg_store_")
        self.store = StateStore(os.path.join(self.root, "state.db"))

    def tearDown(self) -> None:
        self.store.close()
        shutil.rmtree(self.root, ignore_errors=True)

    def add(self, name: str, mtime: float, sha: str = "", group_id: int = 0) -> int:
        fid = self.store.upsert_file(
            "f1", name, os.path.splitext(name)[1], os.path.join(self.root, name),
            10, mtime, sha or ("sha-" + name), 123, 20, "code",
        )
        if group_id:
            self.store.assign_group(fid, group_id, mtime, 123)
        return fid

    def test_versions_and_current(self) -> None:
        gid = self.store.create_group("实验一", "实验一", 1000, 123)
        self.add("实验一.md", 1000, group_id=gid)
        self.add("实验一最终.md", 2000, group_id=gid)
        self.add("实验一最终2.md", 3000, group_id=gid)
        result = self.store.rebuild_versions(gid)
        self.assertEqual(result["versions"], 3)
        self.assertEqual(result["duplicates"], 0)

        view = self.store.group_view(gid)
        versions = [(v["version"], v["name"], v["current"]) for v in view["versions"]]
        self.assertEqual(versions, [
            (1, "实验一.md", False),
            (2, "实验一最终.md", False),
            (3, "实验一最终2.md", True),
        ])

    def test_duplicate_does_not_take_version(self) -> None:
        gid = self.store.create_group("论文", "论文", 1000, 123)
        self.add("论文.md", 1000, sha="same", group_id=gid)
        self.add("论文_备份.md", 2000, sha="same", group_id=gid)
        result = self.store.rebuild_versions(gid)
        self.assertEqual(result["versions"], 1)
        self.assertEqual(result["duplicates"], 1)

        view = self.store.group_view(gid)
        dup = [v for v in view["versions"] if v["dupOf"]]
        self.assertEqual(len(dup), 1)
        self.assertEqual(dup[0]["version"], 1)
        self.assertFalse(dup[0]["current"])
        counts = self.store.stats_counts()
        self.assertEqual(counts["duplicates"], 1)

    def test_delete_folder_cleans_index_only(self) -> None:
        gid = self.store.create_group("实验二", "实验二", 1000, 123)
        self.add("实验二.md", 1000, group_id=gid)
        self.store.delete_files_of_folder("f1")
        self.assertIsNone(self.store.group(gid), "没有文件的分组要一起清掉")
        self.assertEqual(self.store.files_of_folder("f1"), [])

    def test_seen_and_rename(self) -> None:
        path = self.add("实验三.md", 1500)
        self.assertTrue(self.store.seen(os.path.join(self.root, "实验三.md"), 10, 1500))
        self.assertFalse(self.store.seen(os.path.join(self.root, "实验三.md"), 10, 1600))
        self.assertFalse(self.store.seen(os.path.join(self.root, "实验三.md"), 11, 1500))
        gid = self.store.create_group("实验三", "实验三", 1500, 0)
        self.store.rename_group(gid, "实验三（改名）")
        self.assertEqual(self.store.group(gid)["title"], "实验三（改名）")
        self.assertIsNotNone(self.store.get_file(path))


if __name__ == "__main__":
    unittest.main()
