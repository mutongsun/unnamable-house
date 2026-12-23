"""本地接口与静态页服务（只监听 127.0.0.1:8790）。

  http://127.0.0.1:8790/api/...   → JSON 接口
  http://127.0.0.1:8790/          → 面板页面（web/）
"""

from __future__ import annotations

import json
import mimetypes
import os
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any, Dict, List, Optional
from urllib.parse import unquote, urlparse

from .config import APP_DIR, DB_PATH, FROZEN, LOG_DIR, Config, Course
from .engine import WatchEngine
from .fetcher import is_http_url, normalize_url
from .logger import LogBus
from .scheduler import Scheduler
from .state import StateStore
from .version import VERSION, VERSION_LABEL

HOST = "127.0.0.1"
DEFAULT_PORT = 8790

if FROZEN:
    WEB_DIR = os.path.join(getattr(sys, "_MEIPASS", APP_DIR), "web")
else:
    WEB_DIR = os.path.join(APP_DIR, "web")

_LOOPBACK_HOSTS = {"127.0.0.1", "localhost", "::1"}


def _safe_hostname(value: str) -> str:
    host = (value or "").strip().lower()
    if not host:
        return ""
    if host.startswith("["):
        return host[1:].split("]", 1)[0]
    return host.split(":", 1)[0]


def _is_same_panel_origin(origin: str, port: int) -> bool:
    """Origin 必须是本面板自己的 http://127.0.0.1:<port>（或 localhost）。"""
    try:
        parsed = urlparse(origin)
        origin_port = parsed.port or 80
    except ValueError:
        return False
    return parsed.scheme == "http" and parsed.hostname in _LOOPBACK_HOSTS and origin_port == port


def _now() -> str:
    return time.strftime("%Y-%m-%d %H:%M:%S")


def _mask_cookie(cookie: str) -> str:
    cookie = (cookie or "").strip()
    if not cookie:
        return ""
    if len(cookie) <= 10:
        return "已保存（%d 位）" % len(cookie)
    return "已保存（尾号 …%s）" % cookie[-6:]


class Api:
    """面板用到的所有读写操作。"""

    def __init__(self) -> None:
        self.cfg = Config.load()
        os.makedirs(LOG_DIR, exist_ok=True)
        self.log = LogBus(LOG_DIR)
        self.store = StateStore(DB_PATH)
        self.engine = WatchEngine(self.store, self.log)
        self.scheduler = Scheduler(self.engine, self.log)

    # ---------- 总览 ----------

    def overview(self) -> Dict[str, Any]:
        counts = self.store.counts()
        last = self.store.events(1)
        latest = last[0] if last else None
        if self.scheduler.last_stats is not None:
            st = self.scheduler.last_stats
            note = "本轮检查 %d 门课、%d 个任务点 · 新发现 %d、完成 %d、失败 %d" % (
                st.get("courses", 0), st.get("nodes", 0), st.get("new", 0),
                st.get("done", 0), st.get("failed", 0),
            )
        elif latest:
            note = latest.get("note") or latest.get("action") or ""
        else:
            note = "还没有检查过"
        return {
            "counts": counts,
            "enabledCourses": len(self.cfg.enabled_courses()),
            "totalCourses": len(self.cfg.courses),
            "hasCookie": bool(self.cfg.cookie),
            "session": self.engine.snapshot(),
            "lastRun": (self.scheduler.last_at or (latest or {}).get("time") or "")[5:16],
            "lastNote": note,
            "scan": self.scheduler.status(),
            "recent": self._recent_rows(8),
        }

    def _recent_rows(self, limit: int) -> List[Dict[str, str]]:
        rows = []
        for ev in self.store.events(limit):
            rows.append({
                "time": (ev["time"] or "")[5:16],
                "action": ev["action"],
                "name": ev["name"] or "",
                "note": ev["note"] or "",
            })
        return rows

    # ---------- 任务点 ----------

    def nodes(self, query: Dict[str, List[str]]) -> Dict[str, Any]:
        status = (query.get("filter") or ["all"])[0]
        if status not in ("all", "pending", "done", "missing"):
            status = "all"
        course_id = (query.get("course") or [""])[0] or None
        items = self.store.nodes(course_id=course_id, status=status)
        counts = self.store.counts()
        return {
            "items": items,
            "summary": {
                "total": counts["total"],
                "pending": counts["pending"],
                "done": counts["done"],
                "missing": counts["missing"],
            },
        }

    def open_node(self, body: Dict[str, Any]) -> Dict[str, Any]:
        try:
            node_id = int(body.get("id") or 0)
        except (TypeError, ValueError):
            return {"ok": False, "message": "参数不对"}
        return self.engine.open_node(node_id)

    # ---------- 连播 ----------

    def session_start(self, body: Dict[str, Any]) -> Dict[str, Any]:
        return self.engine.start(self.cfg)

    def session_next(self, body: Dict[str, Any]) -> Dict[str, Any]:
        return self.engine.next(self.cfg)

    def session_stop(self, body: Dict[str, Any]) -> Dict[str, Any]:
        return self.engine.stop()

    def session_state(self) -> Dict[str, Any]:
        return self.engine.snapshot()

    # ---------- 课程 ----------

    def courses(self) -> Dict[str, Any]:
        counts = self.store.course_counts()
        items = []
        for c in self.cfg.courses:
            mine = counts.get(c.id, {"total": 0, "done": 0})
            total, done = mine["total"], mine["done"]
            items.append({
                "id": c.id,
                "name": c.name,
                "url": c.url,
                "enabled": bool(c.enabled),
                "total": total,
                "pending": total - done,
                "done": done,
            })
        return {"items": items, "hasCookie": bool(self.cfg.cookie)}

    def add_course(self, body: Dict[str, Any]) -> Dict[str, Any]:
        url = normalize_url(str(body.get("url") or ""))
        name = str(body.get("name") or "").strip()
        if not is_http_url(url):
            return {"ok": False, "message": "请填课程「章节」页地址（https://mooc2-ans.chaoxing.com/…/studentcourse?courseid=…&clazzid=…）"}
        if "chaoxing" not in url and "edu.cn" not in url:
            return {"ok": False, "message": "这看起来不是学习通的课程地址"}
        if not name:
            return {"ok": False, "message": "请给这门课起个名字（例如：高等数学）"}
        for c in self.cfg.courses:
            if normalize_url(c.url).lower() == url.lower():
                return {"ok": False, "message": "这门课的地址已经加过了"}
        course = Course(id=self.cfg.next_course_id(), name=name[:40], url=url,
                        enabled=True, created=_now())
        self.cfg.courses.append(course)
        self.cfg.save()
        self.store.add_event("添加课程", course.name, "开始读取章节与任务点")
        self.log.info("添加课程：%s（%s）" % (course.name, url))
        self.scheduler.scan_async()
        return {"ok": True, "id": course.id}

    def remove_courses(self, body: Dict[str, Any]) -> Dict[str, Any]:
        ids = {str(x) for x in (body.get("ids") or [])}
        if not ids:
            return {"ok": False, "message": "没有选中课程"}
        kept = []
        removed = []
        for c in self.cfg.courses:
            if c.id in ids:
                removed.append(c)
                self.store.prune_course(c.id)
            else:
                kept.append(c)
        self.cfg.courses = kept
        self.cfg.save()
        if removed:
            self.store.add_event("移除课程", "、".join(c.name for c in removed), "只清掉本机记录，不影响学习通")
        return {"ok": True, "removed": len(removed)}

    def enable_courses(self, body: Dict[str, Any]) -> Dict[str, Any]:
        ids = {str(x) for x in (body.get("ids") or [])}
        enabled = bool(body.get("enabled"))
        for c in self.cfg.courses:
            if c.id in ids:
                c.enabled = enabled
        self.cfg.save()
        return {"ok": True}

    # ---------- 刷新 ----------

    def scan(self) -> Dict[str, Any]:
        if not self.cfg.enabled_courses():
            return {"ok": False, "message": "还没有启用的课程，先去「课程与章节」添加一门"}
        started = self.scheduler.scan_async(self.cfg)
        return {"ok": True, "started": started}

    def scan_status(self) -> Dict[str, Any]:
        return self.scheduler.status()

    # ---------- 记录 ----------

    def records(self) -> Dict[str, Any]:
        events = []
        for ev in self.store.events(200):
            events.append({
                "time": (ev["time"] or "")[5:16],
                "action": ev["action"],
                "name": ev["name"] or "",
                "note": ev["note"] or "",
            })
        logs = []
        for level, stamp, text in self.log.recent_lines(200):
            logs.append({"level": level, "time": stamp, "text": text})
        return {"events": events, "logs": logs}

    # ---------- 设置 ----------

    def settings(self) -> Dict[str, Any]:
        cfg = self.cfg
        return {
            "hasCookie": bool(cfg.cookie),
            "cookieHint": _mask_cookie(cfg.cookie),
            "interval": cfg.schedule.interval_min,
            "scheduleEnabled": cfg.schedule.enabled,
            "autoNext": cfg.behavior.auto_next,
            "pollSec": cfg.behavior.poll_sec,
            "notifyTray": cfg.behavior.notify_tray,
            "version": VERSION_LABEL,
            "fullVersion": VERSION,
        }

    def save_settings(self, body: Dict[str, Any]) -> Dict[str, Any]:
        cfg = self.cfg
        if body.get("clearCookie"):
            cfg.cookie = ""
        elif "cookie" in body and str(body.get("cookie") or "").strip():
            cfg.cookie = str(body["cookie"]).strip()
        try:
            cfg.schedule.interval_min = max(1, min(240, int(body.get("interval", cfg.schedule.interval_min))))
            cfg.schedule.enabled = bool(body.get("scheduleEnabled", cfg.schedule.enabled))
            cfg.behavior.auto_next = bool(body.get("autoNext", cfg.behavior.auto_next))
            cfg.behavior.poll_sec = max(10, min(600, int(body.get("pollSec", cfg.behavior.poll_sec))))
            cfg.behavior.notify_tray = bool(body.get("notifyTray", cfg.behavior.notify_tray))
        except (TypeError, ValueError):
            return {"ok": False, "message": "设置里的数字填得不对"}
        cfg.save()
        self.store.add_event("保存设置", "", "Cookie %s" % ("已更新" if cfg.cookie else "已清空") if (body.get("clearCookie") or body.get("cookie")) else "已保存")
        return {"ok": True, "settings": self.settings()}


class Handler(BaseHTTPRequestHandler):
    api: Api = None  # type: ignore[assignment]

    def log_message(self, fmt: str, *args) -> None:  # noqa: A003
        return

    GET_ROUTES = {
        "/api/overview": lambda a, q: a.overview(),
        "/api/nodes": lambda a, q: a.nodes(q),
        "/api/courses": lambda a, q: a.courses(),
        "/api/records": lambda a, q: a.records(),
        "/api/settings": lambda a, q: a.settings(),
        "/api/scan/status": lambda a, q: a.scan_status(),
        "/api/session": lambda a, q: a.session_state(),
        "/api/ping": lambda a, q: {"ok": True, "version": VERSION, "label": VERSION_LABEL},
    }

    POST_ROUTES = {
        "/api/scan": lambda a, b: a.scan(),
        "/api/open": lambda a, b: a.open_node(b),
        "/api/session/start": lambda a, b: a.session_start(b),
        "/api/session/next": lambda a, b: a.session_next(b),
        "/api/session/stop": lambda a, b: a.session_stop(b),
        "/api/courses/add": lambda a, b: a.add_course(b),
        "/api/courses/remove": lambda a, b: a.remove_courses(b),
        "/api/courses/enable": lambda a, b: a.enable_courses(b),
        "/api/settings": lambda a, b: a.save_settings(b),
    }

    def _guard(self) -> bool:
        """只接受本面板同源页面或本机无 Origin 的调用，拒绝其它网页的跨站请求。"""
        try:
            port = int(self.server.server_address[1])
        except (AttributeError, IndexError, TypeError, ValueError):
            port = DEFAULT_PORT
        if _safe_hostname(self.headers.get("Host") or "") not in _LOOPBACK_HOSTS:
            self._send_json(403, {"ok": False, "message": "仅接受本机访问"})
            return False
        site = (self.headers.get("Sec-Fetch-Site") or "").strip().lower()
        if site and site not in ("same-origin", "none"):
            self._send_json(403, {"ok": False, "message": "仅接受面板同源请求"})
            return False
        origin = (self.headers.get("Origin") or "").strip()
        if origin and not _is_same_panel_origin(origin, port):
            self._send_json(403, {"ok": False, "message": "仅接受面板同源请求"})
            return False
        return True

    def do_GET(self) -> None:  # noqa: N802
        parsed = urlparse(self.path)
        path = unquote(parsed.path)
        if path.startswith("/api/"):
            if not self._guard():
                return
            fn = self.GET_ROUTES.get(path)
            if not fn:
                self._send_json(404, {"ok": False, "message": "接口不存在"})
                return
            try:
                self._send_json(200, fn(self.api, self._query(parsed.query)))
            except Exception as exc:  # noqa: BLE001
                self._send_json(500, {"ok": False, "message": str(exc)})
            return
        self._serve_static(path)

    def do_POST(self) -> None:  # noqa: N802
        if not self._guard():
            return
        parsed = urlparse(self.path)
        path = unquote(parsed.path)
        fn = self.POST_ROUTES.get(path)
        if not fn:
            self._send_json(404, {"ok": False, "message": "接口不存在"})
            return
        try:
            body = self._read_json()
            self._send_json(200, fn(self.api, body))
        except Exception as exc:  # noqa: BLE001
            self._send_json(500, {"ok": False, "message": str(exc)})

    @staticmethod
    def _query(raw: str) -> Dict[str, List[str]]:
        from urllib.parse import parse_qs

        return parse_qs(raw)

    def _read_json(self) -> Dict[str, Any]:
        length = int(self.headers.get("Content-Length") or 0)
        if length <= 0:
            return {}
        raw = self.rfile.read(length)
        try:
            return json.loads(raw.decode("utf-8"))
        except (ValueError, UnicodeDecodeError):
            return {}

    def _send_json(self, status: int, payload: Dict[str, Any]) -> None:
        data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self._send(status, data, "application/json; charset=utf-8")

    def _send(self, status: int, data: bytes, ctype: str) -> None:
        self.send_response(status)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        try:
            self.wfile.write(data)
        except (BrokenPipeError, ConnectionResetError):
            pass

    def _serve_static(self, path: str) -> None:
        if path in ("", "/"):
            path = "/index.html"
        root = os.path.realpath(WEB_DIR)
        full = os.path.realpath(os.path.join(root, path.lstrip("/")))
        full_cmp, root_cmp = os.path.normcase(full), os.path.normcase(root)
        if (full_cmp != root_cmp and not full_cmp.startswith(root_cmp + os.sep)) or not os.path.isfile(full):
            self._send(404, b"404 Not Found", "text/plain; charset=utf-8")
            return
        ctype = mimetypes.guess_type(full)[0] or "application/octet-stream"
        if ctype.startswith("text/") or ctype in ("application/javascript", "application/json"):
            ctype += "; charset=utf-8"
        with open(full, "rb") as f:
            self._send(200, f.read(), ctype)


def create_server(port: int = DEFAULT_PORT) -> ThreadingHTTPServer:
    api = Api()
    Handler.api = api
    httpd = ThreadingHTTPServer((HOST, port), Handler)
    httpd.videoguard_api = api  # type: ignore[attr-defined]
    return httpd


def start_in_thread(port: int = DEFAULT_PORT, log=None) -> Optional[ThreadingHTTPServer]:
    if not os.path.isdir(WEB_DIR):
        if log:
            log.info("未找到面板目录，跳过本地网页服务")
        return None
    try:
        httpd = create_server(port)
    except OSError as exc:
        if log:
            log.warn("端口 %d 被占用，跳过本地网页服务（%s）" % (port, exc))
        return None
    api: Api = httpd.videoguard_api  # type: ignore[attr-defined]
    api.scheduler.start()
    thread = threading.Thread(target=httpd.serve_forever, daemon=True, name="videoguard-web")
    thread.start()
    if log:
        log.info("面板已启动：http://%s:%d/" % (HOST, port))
    return httpd


def stop_server(httpd: Optional[ThreadingHTTPServer]) -> None:
    if httpd is None:
        return
    api: Api = getattr(httpd, "videoguard_api", None)
    if api:
        api.scheduler.stop()
    try:
        httpd.shutdown()
    except Exception:  # noqa: BLE001
        pass
    if api:
        api.store.close()


def serve(port: int = DEFAULT_PORT, open_browser: bool = True) -> None:
    httpd = create_server(port)
    api: Api = httpd.videoguard_api  # type: ignore[attr-defined]
    api.scheduler.start()
    url = "http://%s:%d/" % (HOST, port)
    print("视刷守护 · 面板已启动：%s" % url)
    print("按 Ctrl+C 停止。")
    if open_browser:
        import webbrowser

        threading.Timer(0.8, lambda: webbrowser.open(url)).start()
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        api.scheduler.stop()
        api.store.close()


if __name__ == "__main__":
    serve()
