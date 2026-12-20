"""界面自检：只识别、不发送。

用途：抖音改版或换分辨率后，先跑这个确认每个环节都还能认出来：
窗口 → 私信抽屉（列表视图）→ 聊天视图 → 表情面板 → 续火花火焰表情。
结果同时打印并写入 data/logs/selfcheck.txt。
"""

from __future__ import annotations

import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app import winapi  # noqa: E402
from app.config import LOG_DIR, Config  # noqa: E402
from app.douyin import DouyinDriver, DriverError  # noqa: E402
from app.logger import LogBus  # noqa: E402

OUT = os.path.join(LOG_DIR, "selfcheck.txt")


def main() -> int:
    if not winapi.is_admin():
        print("需要管理员权限，正在提权…")
        if winapi.relaunch_as_admin():
            return 0
        print("提权失败")
        return 1

    lines = []

    def note(msg: str) -> None:
        print(msg, flush=True)
        lines.append(msg)

    cfg = Config.load()
    log = LogBus(LOG_DIR)
    driver = DouyinDriver(cfg, log)
    code = 0

    try:
        rect = driver.ensure_ready()
        note("OK   窗口就绪 rect=(%d,%d,%d,%d) 尺寸 %dx%d"
             % (rect.left, rect.top, rect.right, rect.bottom, rect.width, rect.height))

        driver.ensure_drawer_list()
        note("OK   私信抽屉已停在「会话列表」视图")

        if not driver.chat_mode():
            driver._click("first_result")  # 点第一行，进入聊天视图（不发消息）
            time.sleep(1.8)
        if driver.chat_mode():
            note("OK   已进入聊天视图（输入栏与表情按钮可见）")
        else:
            note("FAIL 进入聊天视图失败")
            code = 2

        try:
            hit = driver.ensure_emoji_panel()
            note("OK   表情面板已打开，续火花表情位置=(%d,%d) 相似度=%.3f"
                 % (hit.x, hit.y, hit.score))
            winapi.press_esc()
            note("OK   已关闭表情面板（未发送任何消息）")
        except DriverError as exc:
            note("FAIL 表情面板/火焰表情识别失败：%s" % exc)
            code = 3
    except DriverError as exc:
        note("FAIL 界面未就绪：%s" % exc)
        code = 1
    except Exception as exc:  # noqa: BLE001
        note("FAIL 未预期异常：%r" % exc)
        code = 9

    note("结论：%s" % ("自检通过" if code == 0 else "自检未通过"))
    os.makedirs(LOG_DIR, exist_ok=True)
    with open(OUT, "w", encoding="utf-8") as f:
        f.write("\n".join(lines))
    return code


if __name__ == "__main__":
    raise SystemExit(main())
