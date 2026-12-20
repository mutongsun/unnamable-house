"""连播队列：排未完成任务点 → 打开章节页 → 定时复查 → 看完了自动切下一个。

程序只负责排队、打开和盯进度；视频本身要在浏览器里正常播放（可以静音挂着）。
"""

from __future__ import annotations

import threading
import time
import webbrowser
from typing import Any, Callable, Dict, List, Optional

from .config import Config
from .fetcher import fetch_chapters


def _now() -> str:
    return time.strftime("%Y-%m-%d %H:%M:%S")


class WatchEngine:
    def __init__(self, store, log, open_url: Optional[Callable[[str], Any]] = None) -> None:
        self.store = store
        self.log = log
        self.open_url = open_url or (lambda url: webbrowser.open(url, new=2))
        self.lock = threading.RLock()
        self.session: Dict[str, Any] = {
            "active": False,
            "status": "idle",  # idle | playing | done | empty
            "current": None,
            "started": "",
            "message": "",
        }

    # ---------- 状态 ----------

    def snapshot(self) -> Dict[str, Any]:
        with self.lock:
            return dict(self.session)

    # ---------- 刷新（只读） ----------

    def refresh(self, cfg: Config) -> Dict[str, int]:
        """读取所有启用课程的章节页，更新本机任务点快照。"""
        stats = {"courses": 0, "nodes": 0, "new": 0, "done": 0, "reopen": 0, "failed": 0}
        cookie = (cfg.cookie or "").strip()
        for course in cfg.enabled_courses():
            stats["courses"] += 1
            res = fetch_chapters(course, cookie)
            if not res["ok"]:
                stats["failed"] += 1
                self.log.warn("读取失败：%s（%s）" % (course.name, res["error"]))
                continue
            for idx, item in enumerate(res["items"]):
                change = self.store.upsert_node(
                    course.id, course.name, item["title"], item["url"],
                    bool(item["done"]), int(item.get("pend") or 0), idx,
                )
                stats["nodes"] += 1
                if change == "new":
                    stats["new"] += 1
                elif change == "done":
                    stats["done"] += 1
                    self.store.add_event("完成任务点", item["title"], "来自 %s" % course.name)
                elif change == "reopen":
                    stats["reopen"] += 1
                    self.store.add_event("重新打开", item["title"], "之前已完成，现在又变回未完成")
        return stats

    # ---------- 连播 ----------

    def _next_pending(self, skip_id: Optional[int] = None) -> Optional[Dict[str, Any]]:
        for node in self.store.pending_nodes():
            if skip_id and int(node["id"]) == int(skip_id):
                continue
            return node
        return None

    def _open(self, node: Dict[str, Any]) -> Dict[str, Any]:
        url = node.get("url") or ""
        try:
            self.open_url(url)
        except Exception as exc:  # noqa: BLE001 浏览器打不开也不让整个面板崩
            self.log.warn("打开浏览器失败：%s" % exc)
        with self.lock:
            self.session.update(
                active=True,
                status="playing",
                started=self.session.get("started") or _now(),
                current={
                    "nodeId": int(node["id"]),
                    "title": node["title"],
                    "courseId": node["course_id"],
                    "courseName": node["course_name"],
                    "url": url,
                    "openedAt": _now(),
                },
                message="已打开「%s」，看完后会自动排下一个。" % node["title"],
            )
        self.store.add_event("打开章节", node["title"], "在浏览器里播放；看完后自动切下一个")
        self.log.info("打开章节：%s（%s）" % (node["title"], node["course_name"]))
        return {"ok": True, "node": node, "session": self.snapshot()}

    def start(self, cfg: Optional[Config] = None) -> Dict[str, Any]:
        node = self._next_pending()
        if node is None:
            with self.lock:
                self.session.update(
                    active=False, status="empty", current=None,
                    message="没有未完成的任务点；先添加课程并刷新一次。",
                )
            return {"ok": False, "message": self.session["message"]}
        self.store.add_event("开始连播", node["title"], "按未完成顺序排队")
        return self._open(node)

    def next(self, cfg: Optional[Config] = None) -> Dict[str, Any]:
        cur = self.session.get("current")
        node = self._next_pending(skip_id=cur["nodeId"] if cur else None)
        if node is None:
            with self.lock:
                self.session.update(
                    active=False, status="done", current=None,
                    message="其余未完成的任务点已经排完了。",
                )
            return {"ok": False, "message": self.session["message"]}
        return self._open(node)

    def open_node(self, node_id: int) -> Dict[str, Any]:
        node = self.store.get_node(node_id)
        if not node:
            return {"ok": False, "message": "这条任务点不在本机记录里，先刷新一次"}
        return self._open(node)

    def stop(self) -> Dict[str, Any]:
        with self.lock:
            was_active = self.session["active"]
            self.session.update(active=False, status="idle", current=None,
                                message="已暂停连播；任务点记录都还在。")
        if was_active:
            self.store.add_event("暂停连播", "", "之后可以再点开始，会从最靠前的未完成项继续")
            self.log.info("连播已暂停")
        return {"ok": True, "session": self.snapshot()}

    def after_refresh(self, cfg: Optional[Config] = None) -> Dict[str, Any]:
        """每轮刷新后调用：当前这一节显示已完成 → 记一笔并自动切下一个。"""
        cfg = cfg or Config.load()
        with self.lock:
            active = bool(self.session["active"])
            cur = dict(self.session.get("current") or {})
        if not active or not cur:
            return {"advanced": False}
        node = self.store.get_node(int(cur["nodeId"]))
        if not node or not node["done"]:
            return {"advanced": False}
        self.store.add_event("看完一个", node["title"], "来自 %s" % node["course_name"])
        self.log.info("已完成：%s（%s）" % (node["title"], node["course_name"]))
        if not cfg.behavior.auto_next:
            with self.lock:
                self.session.update(active=False, status="done", current=None,
                                    message="「%s」看完了；自动连播已关闭。" % node["title"])
            return {"advanced": True, "done": True, "next": None}
        res = self.next(cfg)
        if not res.get("ok"):
            self.store.add_event("全部完成", "", "未完成的任务点都看完了")
            self.log.info("未完成的任务点已经全部完成")
            with self.lock:
                self.session.update(status="done", message="未完成的任务点都看完了。")
        return {"advanced": True, "done": False, "next": res.get("node")}
