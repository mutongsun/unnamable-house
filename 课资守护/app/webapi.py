"""本地网页接口 + 静态站点服务。

只监听 127.0.0.1：
  http://127.0.0.1:8788/          → 面板页面
  http://127.0.0.1:8788/api/...   → JSON 接口
"""

from __future__ import annotations

import json
import mimetypes
import os
import sys
import threading
import time
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any, Dict, List, Optional
from urllib.parse import unquote, urlparse

from . import classify as cls
from .config import APP_DIR, CONFIG_PATH, DB_PATH, FROZEN, LOG_DIR, Config, Source
from .fetcher import is_http_url
from .logger import LogBus
from .scheduler import Scheduler
from .scanner import Scanner
from .state import StateStore
from .version import VERSION, VERSION_LABEL

HOST = "127.0.0.1"
DEFAULT_PORT = 8788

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


class Api:
    def __init__(self) -> None:
        self.cfg = Config.load()
        self.store = StateStore(DB_PATH)
        self.log = LogBus(LOG_DIR)
        self.scanner = Scanner(self.store, self.log)
        self.scheduler = Scheduler(self.scanner, self.log)
        try:
            self._mtime = os.path.getmtime(CONFIG_PATH)
        except OSError:
            self._mtime = 0.0

    def refresh(self) -> None:
        try:
            mtime = os.path.getmtime(CONFIG_PATH)
        except OSError:
            return
        if mtime != self._mtime:
            self.cfg = Config.load()
            self._mtime = mtime

    # ---------- 读 ----------

    def _today_by_course(self) -> Dict[str, int]:
        out: Dict[str, int] = {}
        for row in self.store.files_today():
            key = row["course"] or "未分类"
            out[key] = out.get(key, 0) + 1
        return out

    def summary(self) -> Dict[str, int]:
        enabled = [c for c in self.cfg.courses if c.enabled]
        return {
            "courses": len(enabled),
            "today": len(self.store.files_today()),
            "notices": len(self.store.unacked_notices()),
            "archived": self.store.file_count(),
            "tasks": self.store.pending_task_count(),
        }

    def today_rows(self) -> List[Dict[str, Any]]:
        rows: List[Dict[str, Any]] = []
        for f in self.store.files_today()[:60]:
            rel = ""
            if f.get("archived"):
                try:
                    rel = os.path.relpath(f["archived"], self.cfg.library)
                except ValueError:
                    rel = os.path.basename(f["archived"])
            rows.append({
                "course": f["course"] or "未分类",
                "name": f["name"],
                "kind": f["kind"] or "其他",
                "status": "已归档",
                "note": rel or "已记录",
                "time": (f["created"] or "")[11:16],
            })
        for n in self.store.unacked_notices()[:20]:
            rows.append({
                "course": n["course"] or "未分类",
                "name": n["title"][:70],
                "kind": "通知",
                "status": "待确认",
                "note": n["published"] or "公告页",
                "time": (n["first_seen"] or "")[11:16],
            })
        rows.sort(key=lambda r: (0 if r["status"] == "待确认" else 1, r["time"]), reverse=False)
        return rows

    def plan(self) -> Dict[str, Any]:
        s = self.cfg.schedule
        return {
            "enabled": s.enabled,
            "interval": int(s.interval_min),
            "checkWeb": bool(s.check_web),
            "maxDepth": int(s.max_depth),
            "nextRun": ("每 %d 分钟" % int(s.interval_min)) if s.enabled else "已暂停",
            "library": self.cfg.library,
            "semester": self.cfg.semester,
        }

    def last_run(self) -> Dict[str, Any]:
        ev = self.store.last_event()
        if not ev:
            return {"title": "还没有扫描记录", "at": "—", "lines": ["点「立即扫描」看看能不能发现新资料。"]}
        return {"title": ev["action"], "at": (ev["time"] or "")[5:16], "lines": [ev["note"] or "—"]}

    def overview(self) -> Dict[str, Any]:
        return {
            "summary": self.summary(),
            "rows": self.today_rows()[:10],
            "plan": self.plan(),
            "lastRun": self.last_run(),
            "notices": [
                {"id": n["id"], "title": n["title"], "course": n["course"], "published": n["published"]}
                for n in self.store.unacked_notices()[:5]
            ],
        }

    def courses(self) -> List[Dict[str, Any]]:
        today = self._today_by_course()
        src_count: Dict[str, int] = {}
        for s in self.cfg.sources:
            src_count[s.course] = src_count.get(s.course, 0) + 1
        return [
            {
                "name": c.name,
                "enabled": bool(c.enabled),
                "keywords": list(c.keywords),
                "teacher": c.teacher,
                "today": today.get(c.name, 0),
                "sources": src_count.get(c.name, 0),
                "folder": self.cfg.library_sub(c.name),
            }
            for c in self.cfg.courses
        ]

    def sources(self) -> List[Dict[str, Any]]:
        out = []
        labels = {"folder": "本地文件夹", "web": "公告页", "chaoxing": "学习通任务点"}
        for s in self.cfg.sources:
            if s.kind == "folder":
                state = "正常" if s.path and os.path.isdir(s.path) else "目录不存在"
            elif s.kind == "chaoxing":
                if not s.url:
                    state = "未填地址"
                elif s.cookie:
                    state = "正常"
                else:
                    state = "缺少 Cookie"
            else:
                state = "正常" if s.url else "未填地址"
            out.append({
                "id": s.id,
                "kind": s.kind,
                "kindLabel": labels.get(s.kind, s.kind),
                "label": s.label or s.path or s.url,
                "course": s.course,
                "path": s.path,
                "url": s.url,
                "enabled": bool(s.enabled),
                "state": state,
                "hasCookie": bool(s.cookie),
                "pendingTasks": self.store.pending_task_count(s.id) if s.kind == "chaoxing" else 0,
                "watchCourses": list(s.watch_courses),
                "keywords": list(s.keywords),
            })
        return out

    def records(self) -> List[Dict[str, Any]]:
        rows = []
        for i, ev in enumerate(self.store.events(200)):
            rows.append({
                "id": "e%d" % ev["id"],
                "time": (ev["time"] or "")[5:16],
                "method": ev["action"],
                "object": ev["course"] or ev["name"] or "—",
                "result": ev["kind"] or "记录",
                "note": ev["note"] or "—",
            })
        for level, stamp, text in self.log.recent_lines(120):
            rows.append({
                "id": "g%d" % (abs(hash((stamp, text))) % 100000),
                "time": stamp,
                "method": "系统日志",
                "object": "—",
                "result": {"错误": "错误", "警告": "警告"}.get(level, "记录"),
                "note": text,
            })
        rows.sort(key=lambda r: r.get("time", ""), reverse=True)
        return rows[:200]

    def tasks(self) -> Dict[str, Any]:
        """任务点清单 + 最近变化，供「任务点」页使用。"""
        src_map = {s.id: s for s in self.cfg.sources}
        items = []
        for t in self.store.tasks(limit=500):
            src = src_map.get(t["source_id"])
            items.append({
                "id": t["id"],
                "course": t["course"] or "未分类",
                "title": t["title"],
                "done": bool(t["done"]),
                "pend": int(t["pend"] or 0) if "pend" in t.keys() else 0,
                "source": (src.label if src else (t["source_id"] or "—")),
                "firstSeen": (t["first_seen"] or "")[5:16],
                "updated": (t["updated"] or "")[5:16],
            })

        changes = []
        for ev in self.store.events(400):
            if ev["kind"] != "任务点":
                continue
            changes.append({
                "time": (ev["time"] or "")[5:16],
                "action": ev["action"],
                "course": ev["course"] or "未分类",
                "name": ev["name"] or "",
                "note": ev["note"] or "",
            })
            if len(changes) >= 40:
                break

        pending = sum(1 for i in items if not i["done"])
        return {
            "items": items,
            "changes": changes,
            "summary": {"total": len(items), "pending": pending, "done": len(items) - pending},
        }

    def settings(self) -> Dict[str, Any]:
        s, b = self.cfg.schedule, self.cfg.behavior
        return {
            "library": self.cfg.library,
            "semester": self.cfg.semester,
            "schedule": {
                "enabled": s.enabled,
                "interval": int(s.interval_min),
                "maxDepth": int(s.max_depth),
                "checkWeb": s.check_web,
                "skipTemp": s.skip_temp,
            },
            "behavior": {
                "copyMode": b.copy_mode,
                "renameWithDate": b.rename_with_date,
                "notifyTray": b.notify_tray,
                "debugSaveHtml": bool(getattr(self.cfg, "debug_save_html", False)),
            },
        }

    # ---------- 写 ----------

    def save_settings(self, body: Dict[str, Any]) -> Dict[str, Any]:
        if body.get("library"):
            self.cfg.library = str(body["library"]).strip()
        if body.get("semester"):
            self.cfg.semester = str(body["semester"]).strip()
        sc = body.get("schedule") or {}
        if "enabled" in sc:
            self.cfg.schedule.enabled = bool(sc["enabled"])
        if "interval" in sc:
            self.cfg.schedule.interval_min = max(1, int(sc["interval"]))
        if "maxDepth" in sc:
            self.cfg.schedule.max_depth = max(1, min(8, int(sc["maxDepth"])))
        if "checkWeb" in sc:
            self.cfg.schedule.check_web = bool(sc["checkWeb"])
        if "skipTemp" in sc:
            self.cfg.schedule.skip_temp = bool(sc["skipTemp"])
        bh = body.get("behavior") or {}
        if bh.get("copyMode") in ("copy", "move"):
            self.cfg.behavior.copy_mode = bh["copyMode"]
        if "renameWithDate" in bh:
            self.cfg.behavior.rename_with_date = bool(bh["renameWithDate"])
        if "notifyTray" in bh:
            self.cfg.behavior.notify_tray = bool(bh["notifyTray"])
        if "debugSaveHtml" in bh:
            self.cfg.debug_save_html = bool(bh["debugSaveHtml"])
        self.cfg.save()
        self._touch()
        return {"ok": True, "settings": self.settings()}

    def add_course(self, body: Dict[str, Any]) -> Dict[str, Any]:
        name = (body.get("name") or "").strip()
        if not name:
            return {"ok": False, "message": "课程名不能为空"}
        if any(c.name == name for c in self.cfg.courses):
            return {"ok": False, "message": "名单里已经有「%s」了" % name}
        from .config import Course

        kws = [k.strip() for k in (body.get("keywords") or []) if k and k.strip()]
        self.cfg.courses.append(Course(name=name, keywords=kws, teacher=(body.get("teacher") or "").strip()))
        self.cfg.save()
        self._touch()
        return {"ok": True, "added": name}

    def remove_courses(self, body: Dict[str, Any]) -> Dict[str, Any]:
        names = set(body.get("names") or [])
        self.cfg.courses = [c for c in self.cfg.courses if c.name not in names]
        self.cfg.save()
        self._touch()
        return {"ok": True, "count": len(names)}

    def enable_courses(self, body: Dict[str, Any]) -> Dict[str, Any]:
        names, enabled = set(body.get("names") or []), bool(body.get("enabled"))
        for c in self.cfg.courses:
            if c.name in names:
                c.enabled = enabled
        self.cfg.save()
        self._touch()
        return {"ok": True}

    def add_source(self, body: Dict[str, Any]) -> Dict[str, Any]:
        kind = body.get("kind") if body.get("kind") in ("folder", "web", "chaoxing") else "folder"
        path = (body.get("path") or "").strip()
        url = (body.get("url") or "").strip()
        if kind == "folder" and not path:
            return {"ok": False, "message": "请选择要监控的文件夹"}
        if kind in ("web", "chaoxing") and not url:
            return {"ok": False, "message": "请填写页面地址"}
        if kind in ("web", "chaoxing") and not is_http_url(url):
            return {"ok": False, "message": "页面地址只支持 http:// 或 https:// 开头"}
        course = (body.get("course") or "").strip()
        if course and course not in self.cfg.course_names():
            return {"ok": False, "message": "课程「%s」不在名单里，先加课程" % course}
        kws = [k.strip() for k in (body.get("keywords") or []) if k and k.strip()]
        watch = [c.strip() for c in (body.get("watchCourses") or []) if c and c.strip()]
        if kind != "chaoxing":
            watch = []
        if kind == "folder":
            default_label = os.path.basename(path.rstrip("\\/")) or path
        elif kind == "chaoxing":
            default_label = "学习通任务点"
        else:
            default_label = url
        src = Source(
            id=self.cfg.next_source_id(),
            kind=kind,
            course=course,
            label=(body.get("label") or "").strip() or default_label,
            path=path,
            url=url,
            enabled=True,
            keywords=kws,
            cookie=(body.get("cookie") or "").strip() if kind == "chaoxing" else "",
            watch_courses=watch,
            created=time.strftime("%Y-%m-%d %H:%M:%S"),
        )
        self.cfg.sources.append(src)
        self.cfg.save()
        self._touch()
        return {"ok": True, "id": src.id}

    def remove_sources(self, body: Dict[str, Any]) -> Dict[str, Any]:
        ids = set(body.get("ids") or [])
        self.cfg.sources = [s for s in self.cfg.sources if s.id not in ids]
        self.cfg.save()
        self._touch()
        return {"ok": True, "count": len(ids)}

    def enable_sources(self, body: Dict[str, Any]) -> Dict[str, Any]:
        ids, enabled = set(body.get("ids") or []), bool(body.get("enabled"))
        for s in self.cfg.sources:
            if s.id in ids:
                s.enabled = enabled
        self.cfg.save()
        self._touch()
        return {"ok": True}

    def ack_notice(self, body: Dict[str, Any]) -> Dict[str, Any]:
        nid = body.get("id")
        if nid is None:
            return {"ok": False, "message": "缺少通知 id"}
        self.store.ack_notice(int(nid))
        return {"ok": True}

    # ---------- 动作 ----------

    def start_scan(self, body: Dict[str, Any]) -> Dict[str, Any]:
        started = self.scheduler.scan_async(only_source_id=body.get("sourceId"))
        if not started:
            return {"ok": False, "message": "上一次扫描还没结束"}
        return {"ok": True}

    def scan_status(self) -> Dict[str, Any]:
        st = self.scheduler.status()
        st["summary"] = self.summary()
        return st

    def open_path(self, body: Dict[str, Any]) -> Dict[str, Any]:
        target = body.get("target") or "library"
        path = self.cfg.library
        if target == "source":
            src = next((s for s in self.cfg.sources if s.id == body.get("id")), None)
            path = src.path if src else ""
        if not path or not os.path.isdir(path):
            return {"ok": False, "message": "目录不存在：%s" % (path or "—")}
        try:
            os.startfile(path)  # noqa: S606
            return {"ok": True}
        except Exception as exc:  # noqa: BLE001
            return {"ok": False, "message": str(exc)}

    def _touch(self) -> None:
        try:
            self._mtime = os.path.getmtime(CONFIG_PATH)
        except OSError:
            pass


class Handler(BaseHTTPRequestHandler):
    api: Api = None  # type: ignore[assignment]
    server_version = "CourseGuard"

    def log_message(self, fmt: str, *args: Any) -> None:  # 静音默认访问日志
        return

    # ---------- 响应 ----------

    def _send(self, code: int, body: bytes, ctype: str = "application/json; charset=utf-8") -> None:
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        try:
            self.wfile.write(body)
        except (BrokenPipeError, ConnectionResetError):
            pass

    def _json(self, data: Any, code: int = 200) -> None:
        self._send(code, json.dumps(data, ensure_ascii=False).encode("utf-8"))

    def _body(self) -> Dict[str, Any]:
        try:
            length = int(self.headers.get("Content-Length") or 0)
            if not length:
                return {}
            return json.loads(self.rfile.read(length).decode("utf-8"))
        except Exception:  # noqa: BLE001
            return {}

    # ---------- 路由 ----------

    GET_ROUTES = {
        "/api/ping": lambda a: {"ok": True, "version": VERSION, "label": VERSION_LABEL},
        "/api/overview": lambda a: a.overview(),
        "/api/courses": lambda a: a.courses(),
        "/api/sources": lambda a: a.sources(),
        "/api/records": lambda a: a.records(),
        "/api/tasks": lambda a: a.tasks(),
        "/api/settings": lambda a: a.settings(),
        "/api/scan/status": lambda a: a.scan_status(),
    }

    POST_ROUTES = {
        "/api/settings": lambda a, b: a.save_settings(b),
        "/api/courses/add": lambda a, b: a.add_course(b),
        "/api/courses/remove": lambda a, b: a.remove_courses(b),
        "/api/courses/enable": lambda a, b: a.enable_courses(b),
        "/api/sources/add": lambda a, b: a.add_source(b),
        "/api/sources/remove": lambda a, b: a.remove_sources(b),
        "/api/sources/enable": lambda a, b: a.enable_sources(b),
        "/api/notices/ack": lambda a, b: a.ack_notice(b),
        "/api/scan": lambda a, b: a.start_scan(b),
        "/api/open": lambda a, b: a.open_path(b),
    }

    def _guard(self) -> bool:
        """只接受本面板同源页面或本机无 Origin 的调用，拒绝其它网页的跨站请求。"""
        try:
            port = int(self.server.server_address[1])
        except (AttributeError, IndexError, TypeError, ValueError):
            port = DEFAULT_PORT
        if _safe_hostname(self.headers.get("Host") or "") not in _LOOPBACK_HOSTS:
            self._json({"ok": False, "message": "仅接受本机访问"}, 403)
            return False
        site = (self.headers.get("Sec-Fetch-Site") or "").strip().lower()
        if site and site not in ("same-origin", "none"):
            self._json({"ok": False, "message": "仅接受面板同源请求"}, 403)
            return False
        origin = (self.headers.get("Origin") or "").strip()
        if origin and not _is_same_panel_origin(origin, port):
            self._json({"ok": False, "message": "仅接受面板同源请求"}, 403)
            return False
        return True

    def do_GET(self) -> None:  # noqa: N802
        path = urlparse(self.path).path
        handler = self.GET_ROUTES.get(path)
        if handler:
            if not self._guard():
                return
            self.api.refresh()
            try:
                self._json(handler(self.api))
            except Exception as exc:  # noqa: BLE001
                self._json({"ok": False, "message": str(exc)}, 500)
            return
        self._static(path)

    def do_POST(self) -> None:  # noqa: N802
        if not self._guard():
            return
        path = urlparse(self.path).path
        handler = self.POST_ROUTES.get(path)
        if not handler:
            self._json({"ok": False, "message": "not found"}, 404)
            return
        self.api.refresh()
        try:
            self._json(handler(self.api, self._body()))
        except Exception as exc:  # noqa: BLE001
            self._json({"ok": False, "message": str(exc)}, 500)

    # ---------- 静态文件 ----------

    def _static(self, path: str) -> None:
        if path in ("/", ""):
            path = "/index.html"
        rel = unquote(path).lstrip("/")
        root = os.path.realpath(WEB_DIR)
        full = os.path.realpath(os.path.join(root, rel))
        full_cmp, root_cmp = os.path.normcase(full), os.path.normcase(root)
        if (full_cmp != root_cmp and not full_cmp.startswith(root_cmp + os.sep)) or not os.path.isfile(full):
            return self._send(404, b"404 Not Found", "text/plain; charset=utf-8")
        ctype = mimetypes.guess_type(full)[0] or "application/octet-stream"
        if ctype.startswith("text/") or ctype in ("application/javascript", "application/json"):
            ctype += "; charset=utf-8"
        with open(full, "rb") as f:
            self._send(200, f.read(), ctype)


def create_server(port: int = DEFAULT_PORT) -> ThreadingHTTPServer:
    api = Api()
    Handler.api = api
    httpd = ThreadingHTTPServer((HOST, port), Handler)
    httpd.courseguard_api = api  # type: ignore[attr-defined]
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
    api: Api = httpd.courseguard_api  # type: ignore[attr-defined]
    api.scheduler.start()
    thread = threading.Thread(target=httpd.serve_forever, daemon=True, name="courseguard-web")
    thread.start()
    if log:
        log.info("面板已启动：http://%s:%d/" % (HOST, port))
    return httpd


def stop_server(httpd: Optional[ThreadingHTTPServer]) -> None:
    if httpd is None:
        return
    api: Api = getattr(httpd, "courseguard_api", None)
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
    api: Api = httpd.courseguard_api  # type: ignore[attr-defined]
    api.scheduler.start()
    url = "http://%s:%d/" % (HOST, port)
    print("课资守护 · 面板已启动：%s" % url)
    print("接口示例：%sapi/overview" % url)
    print("按 Ctrl+C 停止。")
    if open_browser:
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
