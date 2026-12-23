"""连播队列：排未完成任务点 → 打开章节页 → 定时复查 → 看完了自动切下一个。

程序只负责排队、打开和盯进度；视频本身要在浏览器里正常播放（可以静音挂着）。
"""

from __future__ import annotations

import threading
import time
import webbrowser
from typing import Any, Callable, Dict, Optional

from .config import Config
from .fetcher import fetch_chapters, is_http_url

FAIL_BACKOFF_THRESHOLD = 3   # 同一门课连续失败几次后，先跳过一段时间
FAIL_BACKOFF_SEC = 300       # 连续失败后冷却多少秒再重试


def _now() -> str:
    return time.strftime("%Y-%m-%d %H:%M:%S")


class WatchEngine:
    def __init__(self, store, log, open_url: Optional[Callable[[str], Any]] = None) -> None:
        self.store = store
        self.log = log
        self.open_url = open_url or (lambda url: webbrowser.open(url, new=2))
        self.lock = threading.RLock()
        self._fail_counts: Dict[str, int] = {}
        self._skip_until: Dict[str, float] = {}
        self.session: Dict[str, Any] = {
            "active": False,
            "status": "idle",  # idle | playing | done | empty
            "current": None,
            "started": "",
            "message": "",
        }
        saved = self._load_session()
        if saved:
            for key in ("active", "status", "current", "started", "message"):
                if key in saved:
                    self.session[key] = saved[key]

    # ---------- 会话持久化 ----------

    def _load_session(self) -> Optional[Dict[str, Any]]:
        if self.store is None:
            return None
        try:
            return self.store.load_session()
        except Exception:  # noqa: BLE001 读不出来就当没有会话
            return None

    def _save_session(self) -> None:
        if self.store is None:
            return
        try:
            self.store.save_session(dict(self.session))
        except Exception as exc:  # noqa: BLE001 存会话失败不影响连播
            if self.log is not None:
                self.log.warn("保存连播会话失败：%s" % exc)

    # ---------- 状态 ----------

    def snapshot(self) -> Dict[str, Any]:
        with self.lock:
            cur = self.session.get("current")
            return dict(self.session, current=dict(cur) if isinstance(cur, dict) else cur)

    # ---------- 刷新（只读） ----------

    def refresh(self, cfg: Config) -> Dict[str, int]:
        """读取所有启用课程的章节页，更新本机任务点快照；抓取失败的课程做退避。"""
        stats = {"courses": 0, "nodes": 0, "new": 0, "done": 0, "reopen": 0,
                 "failed": 0, "missing": 0, "skipped": 0}
        cookie = (cfg.cookie or "").strip()
        now = time.time()
        for course in cfg.enabled_courses():
            stats["courses"] += 1
            if self._skip_until.get(course.id, 0.0) > now:
                stats["skipped"] += 1
                continue
            res = fetch_chapters(course, cookie)
            if not res["ok"]:
                stats["failed"] += 1
                fails = self._fail_counts.get(course.id, 0) + 1
                self._fail_counts[course.id] = fails
                if fails >= FAIL_BACKOFF_THRESHOLD:
                    self._skip_until[course.id] = now + FAIL_BACKOFF_SEC
                    self.log.warn("读取失败：%s（%s），连续失败 %d 次，%d 秒内先跳过这门课" % (
                        course.name, res["error"], fails, FAIL_BACKOFF_SEC))
                else:
                    self.log.warn("读取失败：%s（%s）" % (course.name, res["error"]))
                continue
            self._fail_counts[course.id] = 0
            self._skip_until.pop(course.id, None)
            items = res["items"]
            for idx, item in enumerate(items):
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
            # 整页解析成功才做对账：这次没出现的节点标为失效（不再进连播队列）
            gone = self.store.mark_missing(course.id, [it["title"] for it in items])
            if gone:
                stats["missing"] += gone
                self.store.add_event(
                    "任务点失效", course.name,
                    "%d 个任务点在当前章节页里找不到了，已从待看队列移除" % gone,
                )
                self.log.warn("任务点失效：%s 有 %d 个不在最新页面里" % (course.name, gone))
        return stats

    # ---------- 连播 ----------

    def _next_pending(self, skip_id: Optional[int] = None) -> Optional[Dict[str, Any]]:
        for node in self.store.pending_nodes():
            if node.get("missing"):
                continue
            if skip_id and int(node["id"]) == int(skip_id):
                continue
            return node
        return None

    def _open(self, node: Dict[str, Any]) -> Dict[str, Any]:
        url = node.get("url") or ""
        if not is_http_url(url):
            return {"ok": False, "message": "这条任务点的地址不是 http/https，已拒绝打开"}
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
            self._save_session()
        self.store.add_event("打开章节", node["title"], "在浏览器里播放；看完后自动切下一个")
        self.log.info("打开章节：%s（%s）" % (node["title"], node["course_name"]))
        return {"ok": True, "node": node, "session": self.snapshot()}

    def start(self, cfg: Optional[Config] = None) -> Dict[str, Any]:
        with self.lock:
            cur = self.session.get("current")
            if self.session.get("active") and cur:
                # 已经在连播中：重复点「开始」不重开浏览器，也不重置进度
                node = self.store.get_node(int(cur["nodeId"])) if cur.get("nodeId") else None
                return {"ok": True, "node": node, "session": self.snapshot(), "already": True}
            node = self._next_pending()
            if node is None:
                self.session.update(
                    active=False, status="empty", current=None,
                    message="没有未完成的任务点；先添加课程并刷新一次。",
                )
                self._save_session()
                return {"ok": False, "message": self.session["message"]}
            self.store.add_event("开始连播", node["title"], "按未完成顺序排队")
            return self._open(node)

    def next(self, cfg: Optional[Config] = None) -> Dict[str, Any]:
        with self.lock:
            cur = dict(self.session.get("current") or {})
            node = self._next_pending(skip_id=cur.get("nodeId") if cur else None)
            if node is None:
                self.session.update(
                    active=False, status="done", current=None,
                    message="其余未完成的任务点已经排完了。",
                )
                self._save_session()
                return {"ok": False, "message": self.session["message"]}
            return self._open(node)

    def open_node(self, node_id: int) -> Dict[str, Any]:
        node = self.store.get_node(node_id)
        if not node:
            return {"ok": False, "message": "这条任务点不在本机记录里，先刷新一次"}
        if node.get("missing"):
            return {"ok": False, "message": "这一节在最新页面里已经找不到了，可能课程改版了"}
        return self._open(node)

    def stop(self) -> Dict[str, Any]:
        with self.lock:
            was_active = self.session["active"]
            self.session.update(active=False, status="idle", current=None,
                                message="已暂停连播；任务点记录都还在。")
            self._save_session()
        if was_active:
            self.store.add_event("暂停连播", "", "之后可以再点开始，会从最靠前的未完成项继续")
            self.log.info("连播已暂停")
        return {"ok": True, "session": self.snapshot()}

    def after_refresh(self, cfg: Optional[Config] = None) -> Dict[str, Any]:
        """每轮刷新后调用：当前这节变成已完成（或从页面上失效）→ 记一笔并自动切下一个。"""
        cfg = cfg or Config.load()
        with self.lock:
            active = bool(self.session["active"])
            cur = dict(self.session.get("current") or {})
        if not active or not cur:
            return {"advanced": False}
        node = self.store.get_node(int(cur["nodeId"]))
        gone = (not node) or bool(node.get("missing"))
        if not gone and not node.get("done"):
            return {"advanced": False}
        if gone:
            title = (node or {}).get("title") or cur.get("title") or "当前章节"
            course_name = (node or {}).get("course_name") or cur.get("courseName") or ""
            self.store.add_event("当前章节已失效", title, "最新页面里找不到这一节，自动跳过")
            self.log.warn("当前章节已失效：%s（%s）" % (title, course_name))
        else:
            title = node["title"]
            course_name = node["course_name"]
            self.store.add_event("看完一个", title, "来自 %s" % course_name)
            self.log.info("已完成：%s（%s）" % (title, course_name))
        if not cfg.behavior.auto_next:
            with self.lock:
                self.session.update(
                    active=False, status="done", current=None,
                    message="「%s」看完了；自动连播已关闭。" % title,
                )
                self._save_session()
            return {"advanced": True, "done": True, "next": None}
        res = self.next(cfg)
        if not res.get("ok"):
            self.store.add_event("全部完成", "", "未完成的任务点都看完了")
            self.log.info("未完成的任务点已经全部完成")
            with self.lock:
                self.session.update(status="done", message="未完成的任务点都看完了。")
                self._save_session()
        return {"advanced": True, "done": False, "next": res.get("node")}
