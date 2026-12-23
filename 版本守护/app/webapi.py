"""本地网页接口 + 静态站点服务。

只监听 127.0.0.1：
  http://127.0.0.1:8789/          → 面板页面
  http://127.0.0.1:8789/api/...   → JSON 接口
"""

from __future__ import annotations

import json
import mimetypes
import os
import shutil
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any, Dict, List, Optional
from urllib.parse import unquote, urlparse

from .config import APP_DIR, DB_PATH, FROZEN, LOG_DIR, Config, Folder
from .differ import diff_files
from .grouper import Grouper
from .logger import LogBus
from .scheduler import Scheduler
from .state import StateStore
from .version import VERSION, VERSION_LABEL

HOST = "127.0.0.1"
DEFAULT_PORT = 8789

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


def _today_start() -> float:
    tm = time.localtime()
    return time.mktime((tm.tm_year, tm.tm_mon, tm.tm_mday, 0, 0, 0, 0, 0, -1))


class Api:
    """面板用到的所有读写操作。"""

    def __init__(self) -> None:
        self.cfg = Config.load()
        os.makedirs(LOG_DIR, exist_ok=True)
        self.log = LogBus(LOG_DIR)
        self.store = StateStore(DB_PATH)
        self.grouper = Grouper(self.store, self.log)
        self.scheduler = Scheduler(self.grouper, self.log)

    # ---------- 总览 ----------

    def overview(self) -> Dict[str, Any]:
        counts = self.store.stats_counts()
        last = self.store.events(1)
        latest = last[0] if last else None
        return {
            "counts": counts,
            "folders": len([f for f in self.cfg.folders if f.enabled]),
            "lastRun": (self.scheduler.last_at or (latest or {}).get("time") or "")[5:16],
            "lastNote": (latest or {}).get("note", ""),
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
                "groupId": ev["group_id"] or 0,
            })
        return rows

    # ---------- 分组 ----------

    def groups(self, query: Dict[str, List[str]]) -> Dict[str, Any]:
        mode = (query.get("filter") or ["all"])[0]
        today = _today_start()
        items = []
        for view in self.store.group_views():
            versions = view["versions"]
            dup_count = sum(1 for v in versions if v["dupOf"])
            is_today = any(float(v["mtime"] or 0) >= today for v in versions)
            if mode == "today" and not is_today:
                continue
            if mode == "dup" and dup_count == 0:
                continue
            current = next((v for v in versions if v["current"]), None)
            items.append({
                "id": view["id"],
                "title": view["title"],
                "count": len(versions),
                "duplicates": dup_count,
                "current": current["name"] if current else "—",
                "currentVersion": current["version"] if current else 0,
                "modified": current["modified"] if current else "",
                "today": is_today,
                "versions": versions,
            })
        return {
            "items": items,
            "summary": {
                "groups": len(items),
                "files": sum(i["count"] for i in items),
                "duplicates": sum(i["duplicates"] for i in items),
            },
        }

    def rename_group(self, body: Dict[str, Any]) -> Dict[str, Any]:
        gid = int(body.get("id") or 0)
        title = (body.get("title") or "").strip()
        if not gid or not title:
            return {"ok": False, "message": "缺少分组或名称"}
        if not self.store.group(gid):
            return {"ok": False, "message": "分组不存在"}
        self.store.rename_group(gid, title[:40])
        return {"ok": True}

    # ---------- 文件动作 ----------

    def _file_or_error(self, file_id: int):
        rec = self.store.get_file(file_id)
        if not rec:
            return None, {"ok": False, "message": "文件不在索引里，先扫一次"}
        if not os.path.isfile(rec["path"]):
            return None, {"ok": False, "message": "文件已经不在了：%s" % rec["path"]}
        return rec, None

    def open_file(self, body: Dict[str, Any]) -> Dict[str, Any]:
        rec, err = self._file_or_error(int(body.get("id") or 0))
        if err:
            return err
        try:
            os.startfile(rec["path"])  # noqa: S606
        except OSError as exc:
            return {"ok": False, "message": "打不开：%s" % exc}
        return {"ok": True}

    def restore_version(self, body: Dict[str, Any]) -> Dict[str, Any]:
        """把某一版复制一份当当前版，不覆盖任何原文件。"""
        rec, err = self._file_or_error(int(body.get("id") or 0))
        if err:
            return err
        path = rec["path"]
        stem, ext = os.path.splitext(os.path.basename(path))
        folder = os.path.dirname(path)
        stamp = time.strftime("%Y%m%d-%H%M%S")
        tag = self.cfg.behavior.restore_tag or "_恢复"
        version = int(rec["version_no"] or 0)
        target = os.path.join(folder, "%s%s_v%d_%s%s" % (stem, tag, version, stamp, ext))
        try:
            shutil.copyfile(path, target)  # 不保留旧时间戳，恢复副本按「现在」排到最新
        except OSError as exc:
            return {"ok": False, "message": "复制失败：%s" % exc}
        self.store.add_event(
            "恢复版本", name=os.path.basename(target),
            note="从 v%d 复制一份回来，原文件没动" % version, group_id=int(rec["group_id"] or 0),
        )
        self.log.info("恢复版本：v%d → %s" % (version, os.path.basename(target)))
        self.scheduler.scan_async()
        return {"ok": True, "file": os.path.basename(target), "path": target}

    def diff(self, query: Dict[str, List[str]]) -> Dict[str, Any]:
        try:
            a = int((query.get("a") or ["0"])[0])
            b = int((query.get("b") or ["0"])[0])
        except ValueError:
            return {"ok": False, "message": "参数不对"}
        rec_a, rec_b = self.store.get_file(a), self.store.get_file(b)
        if not rec_a or not rec_b:
            return {"ok": False, "message": "找不到这两版的文件记录"}
        if not os.path.isfile(rec_a["path"]) or not os.path.isfile(rec_b["path"]):
            return {"ok": False, "message": "文件已经不在了，先重新扫描"}
        result = diff_files(rec_a["path"], rec_b["path"],
                            max_bytes=int(self.cfg.group.max_text_mb) * 1024 * 1024)
        result.update({
            "ok": True,
            "a": {"id": rec_a["id"], "name": rec_a["name"], "version": rec_a["version_no"]},
            "b": {"id": rec_b["id"], "name": rec_b["name"], "version": rec_b["version_no"]},
        })
        return result

    # ---------- 文件夹 ----------

    def folders(self) -> Dict[str, Any]:
        items = []
        for f in self.cfg.folders:
            files = self.store.files_of_folder(f.id)
            exists = bool(f.path) and os.path.isdir(f.path)
            items.append({
                "id": f.id,
                "path": f.path,
                "label": f.label or os.path.basename(f.path.rstrip("\\/")) or f.path,
                "enabled": bool(f.enabled),
                "exists": exists,
                "count": len(files),
                "groups": len({x["group_id"] for x in files if x["group_id"]}),
            })
        return {"items": items}

    def add_folder(self, body: Dict[str, Any]) -> Dict[str, Any]:
        raw = (body.get("path") or "").strip().strip('"')
        if not raw:
            return {"ok": False, "message": "请填写文件夹路径"}
        path = os.path.abspath(os.path.expanduser(raw))
        if not os.path.isdir(path):
            return {"ok": False, "message": "这个路径不是文件夹：%s" % path}
        if any(os.path.abspath(f.path).lower() == path.lower() for f in self.cfg.folders):
            return {"ok": False, "message": "已经监控过这个文件夹了"}
        label = (body.get("label") or "").strip() or os.path.basename(path.rstrip("\\/")) or path
        folder = Folder(id=self.cfg.next_folder_id(), path=path, label=label,
                        enabled=True, created=_now())
        self.cfg.folders.append(folder)
        self.cfg.save()
        self.store.add_event("添加文件夹", name=label, note=path)
        self.scheduler.scan_async(folder.id)
        return {"ok": True, "id": folder.id}

    def remove_folders(self, body: Dict[str, Any]) -> Dict[str, Any]:
        ids = set(body.get("ids") or [])
        if not ids:
            return {"ok": False, "message": "没有选中文件夹"}
        self.cfg.folders = [f for f in self.cfg.folders if f.id not in ids]
        self.cfg.save()
        for fid in ids:
            self.store.delete_files_of_folder(fid)
        self.store.add_event("移除文件夹", note="移除了 %d 个监控文件夹（只删索引，不动文件）" % len(ids))
        return {"ok": True, "count": len(ids)}

    def enable_folders(self, body: Dict[str, Any]) -> Dict[str, Any]:
        ids, enabled = set(body.get("ids") or []), bool(body.get("enabled"))
        for f in self.cfg.folders:
            if f.id in ids:
                f.enabled = enabled
        self.cfg.save()
        return {"ok": True}

    def open_folder(self, body: Dict[str, Any]) -> Dict[str, Any]:
        folder = self.cfg.folder(str(body.get("id") or ""))
        if not folder or not os.path.isdir(folder.path):
            return {"ok": False, "message": "文件夹不存在或已移动"}
        try:
            os.startfile(folder.path)  # noqa: S606
        except OSError as exc:
            return {"ok": False, "message": "打不开：%s" % exc}
        return {"ok": True}

    # ---------- 记录 / 设置 ----------

    def records(self) -> Dict[str, Any]:
        events = []
        for ev in self.store.events(200):
            events.append({
                "time": (ev["time"] or "")[5:16],
                "action": ev["action"],
                "name": ev["name"] or "",
                "note": ev["note"] or "",
            })
        logs = [{"level": lv, "time": t, "text": tx} for lv, t, tx in self.log.recent_lines(80)]
        return {"events": events, "logs": logs}

    def settings(self) -> Dict[str, Any]:
        g, s, b = self.cfg.group, self.cfg.schedule, self.cfg.behavior
        return {
            "nameSim": g.name_sim,
            "textSim": g.text_sim,
            "timeWindow": g.time_window_h,
            "maxDepth": g.max_depth,
            "maxTextMb": g.max_text_mb,
            "interval": s.interval_min,
            "scheduleEnabled": s.enabled,
            "notifyTray": b.notify_tray,
            "version": VERSION_LABEL,
            "fullVersion": VERSION,
        }

    def save_settings(self, body: Dict[str, Any]) -> Dict[str, Any]:
        g, s, b = self.cfg.group, self.cfg.schedule, self.cfg.behavior
        try:
            if "nameSim" in body:
                g.name_sim = min(0.99, max(0.5, float(body["nameSim"])))
            if "textSim" in body:
                g.text_sim = min(0.99, max(0.1, float(body["textSim"])))
            if "timeWindow" in body:
                g.time_window_h = min(24 * 30, max(1, int(body["timeWindow"])))
            if "maxDepth" in body:
                g.max_depth = min(8, max(1, int(body["maxDepth"])))
            if "maxTextMb" in body:
                g.max_text_mb = min(64, max(1, int(body["maxTextMb"])))
            if "interval" in body:
                s.interval_min = min(240, max(1, int(body["interval"])))
            if "scheduleEnabled" in body:
                s.enabled = bool(body["scheduleEnabled"])
            if "notifyTray" in body:
                b.notify_tray = bool(body["notifyTray"])
        except (TypeError, ValueError):
            return {"ok": False, "message": "设置里有不合法的数字"}
        self.cfg.save()
        self.store.add_event("更新设置", note="归组与调度规则已保存")
        return {"ok": True, "settings": self.settings()}

    # ---------- 动作 ----------

    def scan(self) -> Dict[str, Any]:
        started = self.scheduler.scan_async()
        return {"ok": started, "message": "" if started else "上一轮还没扫完"}

    def scan_status(self) -> Dict[str, Any]:
        return self.scheduler.status()

    def scan_folder(self, body: Dict[str, Any]) -> Dict[str, Any]:
        fid = str(body.get("id") or "")
        if not self.cfg.folder(fid):
            return {"ok": False, "message": "文件夹不存在"}
        started = self.scheduler.scan_async(fid)
        return {"ok": started}


class Handler(BaseHTTPRequestHandler):
    api: Api = None  # type: ignore[assignment]

    def log_message(self, fmt: str, *args) -> None:  # noqa: A003
        return

    # ---------- 路由 ----------

    GET_ROUTES = {
        "/api/overview": lambda a, q: a.overview(),
        "/api/groups": lambda a, q: a.groups(q),
        "/api/folders": lambda a, q: a.folders(),
        "/api/records": lambda a, q: a.records(),
        "/api/settings": lambda a, q: a.settings(),
        "/api/scan/status": lambda a, q: a.scan_status(),
        "/api/diff": lambda a, q: a.diff(q),
        "/api/ping": lambda a, q: {"ok": True, "version": VERSION, "label": VERSION_LABEL},
    }

    POST_ROUTES = {
        "/api/scan": lambda a, b: a.scan(),
        "/api/scan/folder": lambda a, b: a.scan_folder(b),
        "/api/folders/add": lambda a, b: a.add_folder(b),
        "/api/folders/remove": lambda a, b: a.remove_folders(b),
        "/api/folders/enable": lambda a, b: a.enable_folders(b),
        "/api/folders/open": lambda a, b: a.open_folder(b),
        "/api/open": lambda a, b: a.open_file(b),
        "/api/restore": lambda a, b: a.restore_version(b),
        "/api/group/rename": lambda a, b: a.rename_group(b),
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

    # ---------- 工具 ----------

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
    httpd.versionguard_api = api  # type: ignore[attr-defined]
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
    api: Api = httpd.versionguard_api  # type: ignore[attr-defined]
    api.scheduler.start()
    thread = threading.Thread(target=httpd.serve_forever, daemon=True, name="versionguard-web")
    thread.start()
    if log:
        log.info("面板已启动：http://%s:%d/" % (HOST, port))
    return httpd


def stop_server(httpd: Optional[ThreadingHTTPServer]) -> None:
    if httpd is None:
        return
    api: Api = getattr(httpd, "versionguard_api", None)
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
    api: Api = httpd.versionguard_api  # type: ignore[attr-defined]
    api.scheduler.start()
    url = "http://%s:%d/" % (HOST, port)
    print("版本守护 · 面板已启动：%s" % url)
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
