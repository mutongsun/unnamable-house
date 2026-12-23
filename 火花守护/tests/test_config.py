import json
import os
import shutil
import sys
import tempfile
from unittest.mock import patch

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app.config import Anchor, Config, Target, merge_for_save  # noqa: E402


def make(names=(), times=("09:30",)):
    c = Config()
    c.targets = [Target(name=n) for n in names]
    c.schedule.times = list(times)
    return c


def test_web_only_fields_survive_desktop_save():
    disk = make(["A"])
    disk.schedule.catch_up = False
    disk.schedule.idle_wait = 30
    disk.behavior.default_text = "网页改过的文字"
    disk.behavior.autostart = True
    disk.anchors["msg_nav"] = Anchor(1, 2, "right-top")

    ui = make(["A"])  # 桌面内存里还是旧值
    ui.schedule.catch_up = True
    ui.behavior.default_text = "续火花"
    ui.anchors["msg_nav"] = Anchor(9, 9, "right-top")

    merged = merge_for_save(disk, ui, loaded_names={"A"})
    assert merged.schedule.catch_up is False
    assert merged.schedule.idle_wait == 30
    assert merged.behavior.default_text == "网页改过的文字"
    assert merged.behavior.autostart is True
    assert merged.anchors["msg_nav"].x == 1


def test_times_kept_when_not_edited_on_desktop():
    disk = make([], times=["20:00"])
    ui = make([], times=["09:30"])
    assert merge_for_save(disk, ui, times_dirty=False).schedule.times == ["20:00"]


def test_times_overridden_when_edited_on_desktop():
    disk = make([], times=["20:00"])
    ui = make([], times=["09:30"])
    assert merge_for_save(disk, ui, times_dirty=True).schedule.times == ["09:30"]


def test_web_added_target_not_dropped():
    disk = make(["A", "网页新增"])
    disk.targets[1].sparks = 40
    ui = make(["A"])
    merged = merge_for_save(disk, ui, loaded_names={"A"})
    assert [t.name for t in merged.targets] == ["A", "网页新增"]
    assert merged.targets[1].sparks == 40


def test_desktop_deleted_target_is_removed():
    disk = make(["A", "B"])
    ui = make(["A"])
    merged = merge_for_save(disk, ui, loaded_names={"A", "B"})
    assert [t.name for t in merged.targets] == ["A"]


def test_desktop_edited_row_applies():
    disk = make(["A"])
    ui = make(["A"])
    ui.targets[0].enabled = False
    ui.targets[0].text = "桌面文字"
    merged = merge_for_save(disk, ui, loaded_names={"A"})
    assert merged.targets[0].enabled is False
    assert merged.targets[0].text == "桌面文字"


def test_desktop_added_row_appended():
    disk = make(["A"])
    ui = make(["A", "桌面新增"])
    merged = merge_for_save(disk, ui, loaded_names={"A"})
    assert [t.name for t in merged.targets] == ["A", "桌面新增"]


def test_sparks_preserved_for_matched_rows():
    disk = make(["A"])
    disk.targets[0].sparks = 88
    ui = make(["A"])
    merged = merge_for_save(disk, ui, loaded_names={"A"})
    assert merged.targets[0].sparks == 88


def test_load_ignores_unknown_fields_and_bad_entries():
    tmp = tempfile.mkdtemp(prefix="sg_cfg_")
    try:
        path = os.path.join(tmp, "config.json")
        raw = {
            "window": {"title": "抖音自定义", "futureField": 1},
            "reference": {"width": 1920, "height": 1080},
            "anchors": {
                "msg_nav": {"x": 10, "y": 20, "origin": "right-top", "extra": True},
                "bad_anchor": "not-a-dict",
            },
            "targets": [
                {"name": "好友A", "sparks": 12, "unknown": "x"},
                {"name": ""},
                "not-a-dict",
                {"sparks": 5},
            ],
            "schedule": {"enabled": False, "futureField": "x"},
            "safety": {"consecutive_fail_stop": 5, "extra": 1},
            "behavior": {"default_text": "来啦", "newKnob": True},
            "topLevelExtra": {"a": 1},
        }
        with open(path, "w", encoding="utf-8") as f:
            json.dump(raw, f, ensure_ascii=False)
        cfg = Config.load(path)
        assert cfg.window.title == "抖音自定义"
        assert cfg.reference == {"width": 1920, "height": 1080}
        assert cfg.anchors["msg_nav"].x == 10
        assert [t.name for t in cfg.targets] == ["好友A"]
        assert cfg.targets[0].sparks == 12
        assert cfg.schedule.enabled is False
        assert cfg.safety.consecutive_fail_stop == 5
        assert cfg.behavior.default_text == "来啦"
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def test_corrupt_config_is_backed_up_and_falls_back():
    tmp = tempfile.mkdtemp(prefix="sg_cfg_")
    try:
        path = os.path.join(tmp, "config.json")
        with open(path, "w", encoding="utf-8") as f:
            f.write("{broken json")
        cfg = Config.load(path)
        assert cfg.targets == []
        assert cfg.anchors["msg_nav"].is_set()
        assert os.path.exists(path + ".bad"), "损坏配置应另存 .bad 备份"
        with open(path, "r", encoding="utf-8") as f:
            assert isinstance(json.load(f), dict)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def test_save_is_atomic():
    tmp = tempfile.mkdtemp(prefix="sg_cfg_")
    try:
        path = os.path.join(tmp, "config.json")
        cfg = Config()
        cfg.window.title = "旧标题"
        cfg.save(path)
        assert not os.path.exists(path + ".tmp")

        cfg.window.title = "新标题"
        with patch("app.config.json.dump", side_effect=OSError("模拟写盘失败")):
            try:
                cfg.save(path)
                assert False, "应当抛出 OSError"
            except OSError:
                pass
        loaded = Config.load(path)
        assert loaded.window.title == "旧标题"
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
