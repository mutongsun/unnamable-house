"""本地网页接口 + 静态站点服务。

只监听 127.0.0.1，不对外网开放：
  http://127.0.0.1:8787/            → 前端页面（火花守护-web）
  http://127.0.0.1:8787/api/...     → JSON 接口

前端既可以直接双击 index.html（走 CORS），也可以打开上面这个地址（同源）。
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

from . import state as st
from .config import APP_DIR, CONFIG_PATH, DB_PATH, FROZEN, LOG_DIR, Config, Target
from .logger import LogBus
from .runner import Runner
from .version import VERSION

HOST = "127.0.0.1"
DEFAULT_PORT = 8787

if FROZEN:
    # 打包后前端被塞进临时解包目录（--add-data 火花守护-web;web）
    WEB_DIR = os.path.join(getattr(sys, "_MEIPASS", APP_DIR), "web")
else:
    WEB_DIR = os.path.join(os.path.dirname(APP_DIR), "火花守护-web")

JOB: Dict[str, Any] = {
    "running": False,
    "done": 0,
    "total": 0,
    "result": None,
    "started": "",
}
JOB_LOCK = threading.Lock()

STATUS_MAP = {st.SENT: "sent", st.UNVERIFIED: "review", st.FAILED: "review", st.PENDING: "pending"}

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


def _target_payload(t, row) -> Dict[str, Any]:
    status = STATUS_MAP.get(row.status, "pending") if row else "pending"
    note = (row.note if row and row.note else "")
    if not note:
        note = "今天还没发" if status == "pending" else ""
    return {
        "id": t.name,
        "name": t.name,
        "kind": "群聊" if t.kind == "group" else "好友",
        "enabled": bool(t.enabled),
        "status": status,
        "content": "续火花表情" if t.method == "emoji" else "文字消息",
        "sparks": int(getattr(t, "sparks", 0) or 0),
        "lastSuccess": row.sent_at[:10] if (row and row.status == st.SENT and row.sent_at) else "—",
        "note": note,
    }


class Api:
    """所有接口的真实实现，Handler 只做取参和序列化。"""

    def __init__(self) -> None:
        self.cfg = Config.load()
        self.store = st.StateStore(DB_PATH)
        self.log = LogBus(LOG_DIR)
        try:
            self._mtime = os.path.getmtime(CONFIG_PATH)
        except OSError:
            self._mtime = 0.0

    def refresh(self) -> None:
        """配置文件被桌面端改过就重新加载，保证两边看到同一份设置。"""
        try:
            mtime = os.path.getmtime(CONFIG_PATH)
        except OSError:
            return
        if mtime != self._mtime:
            self.cfg = Config.load()
            self._mtime = mtime

    # ---------- 读 ----------

    def targets(self) -> List[Dict[str, Any]]:
        rows = {r.target: r for r in self.store.rows()}
        return [_target_payload(t, rows.get(t.name)) for t in self.cfg.targets]

    def summary(self) -> Dict[str, int]:
        items = [x for x in self.targets() if x["enabled"]]
        return {
            "enabled": len(items),
            "sent": len([x for x in items if x["status"] == "sent"]),
            "pending": len([x for x in items if x["status"] == "pending"]),
            "review": len([x for x in items if x["status"] == "review"]),
        }

    def plan(self) -> Dict[str, Any]:
        s = self.cfg.schedule
        time_str = s.times[0] if s.times else "09:30"
        return {
            "time": time_str,
            "enabled": bool(s.enabled),
            "catchUp": bool(s.catch_up),
            "idleWait": int(s.idle_wait),
            "nextRun": ("今天 " + time_str) if s.enabled else "尚未开启",
        }

    def settings(self) -> Dict[str, Any]:
        b = self.cfg.behavior
        return {
            "method": b.default_method,
            "text": b.default_text,
            "waitMin": int(self.cfg.schedule.random_delay[0]),
            "waitMax": int(self.cfg.schedule.random_delay[1]),
            "idle": int(self.cfg.schedule.idle_wait),
            "autostart": bool(b.autostart),
        }

    def last_run(self) -> Dict[str, Any]:
        logs = self.store.logs(30)
        summary = next((l for l in logs if l["object"] == "—"), None)
        if not summary:
            return {"title": "还没有运行记录", "at": "—", "lines": ["点「立即续火花」开始第一轮。"]}
        return {
            "title": "%s · %s" % (summary["method"], summary["note"].split("；")[0]),
            "at": summary["time"],
            "lines": [summary["note"], "记录保存在本地 data/logs，不会上传。"],
        }

    def overview(self) -> Dict[str, Any]:
        return {
            "summary": self.summary(),
            "targets": self.targets()[:6],
            "plan": self.plan(),
            "lastRun": self.last_run(),
        }

    def records(self) -> List[Dict[str, Any]]:
        """结构化运行记录 + 历史日志，合并后按时间倒序。"""
        rows = self.store.logs(200)

        names = [t.name for t in self.cfg.targets if t.name]
        result_of_level = {"错误": "错误", "警告": "警告"}
        for idx, (level, stamp, text) in enumerate(self.log.recent_lines(200)):
            obj = "—"
            for n in names:
                if n and n in text:
                    obj = n
                    break
            rows.append(
                {
                    "id": "g%d" % idx,
                    "time": stamp,
                    "method": "系统日志",
                    "object": obj,
                    "result": result_of_level.get(level, "记录"),
                    "note": text,
                }
            )

        rows.sort(key=lambda r: r.get("time", ""), reverse=True)
        return rows[:200]

    # ---------- 写 ----------

    def save_plan(self, body: Dict[str, Any]) -> Dict[str, Any]:
        s = self.cfg.schedule
        if "enabled" in body:
            s.enabled = bool(body["enabled"])
        if body.get("time"):
            s.times = [str(body["time"])]
        if "catchUp" in body:
            s.catch_up = bool(body["catchUp"])
        if "idleWait" in body:
            s.idle_wait = int(body["idleWait"])
        self.cfg.save()
        return {"ok": True, "plan": self.plan()}

    def save_settings(self, body: Dict[str, Any]) -> Dict[str, Any]:
        s = body.get("settings") or {}
        b = self.cfg.behavior
        if "method" in s:
            b.default_method = s["method"]
        if "text" in s:
            b.default_text = str(s["text"])[:120]
        if "waitMin" in s or "waitMax" in s:
            lo = float(s.get("waitMin", self.cfg.schedule.random_delay[0]))
            hi = float(s.get("waitMax", self.cfg.schedule.random_delay[1]))
            self.cfg.schedule.random_delay = [min(lo, hi), max(lo, hi)]
        if "idle" in s:
            self.cfg.schedule.idle_wait = int(s["idle"])
        if "autostart" in s:
            b.autostart = bool(s["autostart"])
        self.cfg.save()
        return {"ok": True, "settings": self.settings()}

    def set_enabled(self, body: Dict[str, Any]) -> Dict[str, Any]:
        ids = set(body.get("ids") or [])
        enabled = bool(body.get("enabled"))
        for t in self.cfg.targets:
            if t.name in ids:
                t.enabled = enabled
        self.cfg.save()
        return {"ok": True}

    def remove(self, body: Dict[str, Any]) -> Dict[str, Any]:
        ids = set(body.get("ids") or [])
        self.cfg.targets = [t for t in self.cfg.targets if t.name not in ids]
        self.cfg.save()
        return {"ok": True, "count": len(ids)}

    def add(self, body: Dict[str, Any]) -> Dict[str, Any]:
        name = (body.get("name") or "").strip()
        if not name:
            return {"ok": False, "message": "名字不能为空"}
        if any(t.name == name for t in self.cfg.targets):
            return {"ok": False, "message": "名单里已经有「%s」了" % name}
        self.cfg.targets.insert(
            0,
            Target(
                name=name,
                kind="group" if body.get("kind") == "群聊" else "friend",
                method=self.cfg.behavior.default_method,
                text=self.cfg.behavior.default_text,
                enabled=True,
            ),
        )
        self.cfg.save()
        return {"ok": True, "added": name}

    def detect(self) -> Dict[str, Any]:
        from .douyin import DouyinDriver, DriverError

        driver = DouyinDriver(self.cfg, self.log)
        try:
            driver.ensure_ready()
            names = driver.scan_candidates()
        except DriverError as exc:
            return {"ok": False, "message": str(exc), "added": []}
        from .config import Target

        existing = {t.name for t in self.cfg.targets}
        added = []
        for name in names:
            if name in existing or len(name) < 2:
                continue
            self.cfg.targets.append(
                Target(name=name, kind="friend", method=self.cfg.behavior.default_method,
                       text=self.cfg.behavior.default_text, enabled=True)
            )
            existing.add(name)
            added.append(name)
        self.cfg.save()
        return {"ok": True, "added": added}

    def quickcheck(self) -> Dict[str, Any]:
        from . import winapi
        from .douyin import DouyinDriver, DriverError

        msgs = []
        msgs.append("管理员权限：%s" % ("正常" if winapi.is_admin() else "不足（发送会失败）"))
        driver = DouyinDriver(self.cfg, self.log)
        try:
            rect = driver.ensure_ready()
            msgs.append("抖音窗口：已找到（%d×%d）" % (rect.width, rect.height))
            if driver.open_panel():
                msgs.append("私信面板：可以打开")
            else:
                msgs.append("私信面板：打不开，可能在登录页")
        except DriverError as exc:
            msgs.append("窗口：%s" % exc)
        return {"ok": True, "lines": msgs}

    # ---------- 运行 ----------

    def run_status(self) -> Dict[str, Any]:
        with JOB_LOCK:
            return dict(JOB)

    def start_run(self, body: Dict[str, Any]) -> Dict[str, Any]:
        from . import winapi

        if not winapi.is_admin():
            return {
                "ok": False,
                "message": "发送需要管理员权限：请以管理员身份重新运行 run_web.bat",
            }
        with JOB_LOCK:
            if JOB["running"]:
                return {"ok": False, "message": "上一轮还在跑"}
            JOB.update(running=True, done=0, total=0, result=None,
                       started=time.strftime("%H:%M:%S"))
        dry_run = bool(body.get("dryRun"))
        method_label = "手动执行"

        def worker() -> None:
            cfg = Config.load()
            store = st.StateStore(DB_PATH)
            log = LogBus(LOG_DIR)
            try:
                runner = Runner(cfg, store, log)

                def on_event(kind: str, payload: Dict[str, Any]) -> None:
                    if kind == "start":
                        with JOB_LOCK:
                            JOB["total"] = int(payload.get("count") or 0)
                    elif kind == "target_done":
                        with JOB_LOCK:
                            JOB["done"] = JOB["done"] + 1

                res = runner.run_round(dry_run=dry_run, on_event=on_event,
                                       method_label=method_label)
                with JOB_LOCK:
                    JOB["result"] = res
            except Exception as exc:  # noqa: BLE001
                with JOB_LOCK:
                    JOB["result"] = {"ok": False, "stopped": "异常：%s" % exc}
            finally:
                with JOB_LOCK:
                    JOB["running"] = False
                store.close()

        threading.Thread(target=worker, daemon=True).start()
        return {"ok": True}


class Handler(BaseHTTPRequestHandler):
    server_version = "SparkGuard/" + VERSION
    api: Optional[Api] = None

    def log_message(self, fmt: str, *args) -> None:  # 静音默认日志
        return

    # ---------- 工具 ----------

    def _guard(self) -> bool:
        """只接受本面板同源页面或本机无 Origin 的调用，拒绝其它网页的跨站请求。

        浏览器跨站请求一定带 Origin / Sec-Fetch-Site（页面脚本改不了），
        离线双击（file://）会被 Origin: null 挡下，回到内置 mock 预览。
        """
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

    def _send(self, code: int, body: bytes, ctype: str) -> None:
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

    def _json(self, data: Any, code: int = 200) -> None:
        self._send(code, json.dumps(data, ensure_ascii=False).encode("utf-8"),
                   "application/json; charset=utf-8")

    def _body(self) -> Dict[str, Any]:
        length = int(self.headers.get("Content-Length") or 0)
        if not length:
            return {}
        raw = self.rfile.read(length)
        try:
            return json.loads(raw.decode("utf-8"))
        except Exception:  # noqa: BLE001
            return {}

    # ---------- 路由 ----------

    def do_OPTIONS(self) -> None:  # noqa: N802
        if not self._guard():
            return
        self._send(204, b"", "text/plain")

    def do_GET(self) -> None:  # noqa: N802
        path = urlparse(self.path).path
        if not path.startswith("/api/"):
            return self._static(path)
        if not self._guard():
            return
        try:
            self.api.refresh()
            if path == "/api/ping":
                return self._json({"ok": True, "version": VERSION})
            if path == "/api/overview":
                return self._json(self.api.overview())
            if path == "/api/targets":
                return self._json(self.api.targets())
            if path == "/api/logs":
                return self._json(self.api.records())
            if path == "/api/settings":
                return self._json({"plan": self.api.plan(), "settings": self.api.settings()})
            if path == "/api/run/status":
                return self._json(self.api.run_status())
            return self._json({"ok": False, "message": "未知接口"}, 404)
        except Exception as exc:  # noqa: BLE001
            return self._json({"ok": False, "message": str(exc)}, 500)

    def do_POST(self) -> None:  # noqa: N802
        if not self._guard():
            return
        path = urlparse(self.path).path
        body = self._body()
        try:
            self.api.refresh()
            if path == "/api/plan":
                return self._json(self.api.save_plan(body))
            if path == "/api/settings":
                return self._json(self.api.save_settings(body))
            if path == "/api/targets/enable":
                return self._json(self.api.set_enabled(body))
            if path == "/api/targets/remove":
                return self._json(self.api.remove(body))
            if path == "/api/targets/add":
                return self._json(self.api.add(body))
            if path == "/api/targets/detect":
                return self._json(self.api.detect())
            if path == "/api/quickcheck":
                return self._json(self.api.quickcheck())
            if path == "/api/run":
                return self._json(self.api.start_run(body))
            return self._json({"ok": False, "message": "未知接口"}, 404)
        except Exception as exc:  # noqa: BLE001
            return self._json({"ok": False, "message": str(exc)}, 500)

    # ---------- 静态文件 ----------

    def _static(self, path: str) -> None:
        if path in ("/", ""):
            path = "/index.html"
        rel = unquote(path).lstrip("/")
        root = os.path.realpath(WEB_DIR)
        full = os.path.realpath(os.path.join(root, rel))
        full_cmp, root_cmp = os.path.normcase(full), os.path.normcase(root)
        if (full_cmp != root_cmp and not full_cmp.startswith(root_cmp + os.sep)) or not os.path.isfile(full):
            return self._send(404, "404 Not Found".encode("utf-8"), "text/plain; charset=utf-8")
        ctype = mimetypes.guess_type(full)[0] or "application/octet-stream"
        if ctype.startswith("text/") or ctype in ("application/javascript", "application/json"):
            ctype += "; charset=utf-8"
        with open(full, "rb") as f:
            self._send(200, f.read(), ctype)


def create_server(port: int = DEFAULT_PORT) -> ThreadingHTTPServer:
    api = Api()
    Handler.api = api
    httpd = ThreadingHTTPServer((HOST, port), Handler)
    httpd.sparkguard_api = api  # type: ignore[attr-defined]
    return httpd


def start_in_thread(port: int = DEFAULT_PORT, log=None) -> Optional[ThreadingHTTPServer]:
    """给桌面版用：在后台线程里跑接口服务。端口被占用时返回 None，不影响主程序。"""
    if not os.path.isdir(WEB_DIR):
        if log:
            log.info("未找到网页版目录，跳过本地网页服务（桌面功能不受影响）")
        return None
    try:
        httpd = create_server(port)
    except OSError as exc:
        if log:
            log.warn("网页版未启动（端口 %d 被占用？%s），桌面功能不受影响" % (port, exc))
        return None
    thread = threading.Thread(target=httpd.serve_forever, kwargs={"poll_interval": 0.5},
                              daemon=True, name="sparkguard-web")
    thread.start()
    if log:
        log.info("网页版已随主程序启动：http://%s:%d/" % (HOST, port))
    return httpd


def stop_server(httpd: Optional[ThreadingHTTPServer]) -> None:
    if httpd is None:
        return
    try:
        httpd.shutdown()
    except Exception:  # noqa: BLE001
        pass
    try:
        httpd.server_close()
    except Exception:  # noqa: BLE001
        pass
    api = getattr(httpd, "sparkguard_api", None)
    if api is not None:
        try:
            api.store.close()
        except Exception:  # noqa: BLE001
            pass


def serve(port: int = DEFAULT_PORT, open_browser: bool = True) -> None:
    httpd = create_server(port)
    url = "http://%s:%d/" % (HOST, port)
    print("火花守护 · 本地网页已启动：%s" % url)
    print("接口示例：%sapi/overview" % url)
    print("按 Ctrl+C 停止。")
    if open_browser:
        threading.Timer(0.6, lambda: webbrowser.open(url)).start()
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        print("\n已停止。")
    finally:
        stop_server(httpd)


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description="火花守护本地网页接口")
    parser.add_argument("--port", type=int, default=DEFAULT_PORT)
    parser.add_argument("--no-browser", action="store_true")
    args = parser.parse_args()
    serve(args.port, not args.no_browser)
