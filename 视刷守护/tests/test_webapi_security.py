"""本地面板接口安全基线测试：跨站请求拦截、静态路径穿越、地址协议白名单。"""

import http.client
import json
import os
import shutil
import sys
import tempfile
import threading
import unittest
from http.server import ThreadingHTTPServer

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app import webapi  # noqa: E402
from app.engine import WatchEngine  # noqa: E402
from app.fetcher import http_get, is_http_url  # noqa: E402


class WebApiSecurityCase(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.mkdtemp(prefix="vg_web_")
        web = os.path.join(self.tmp, "web")
        os.makedirs(web)
        with open(os.path.join(web, "index.html"), "w", encoding="utf-8") as f:
            f.write("<h1>ok</h1>")
        sibling = os.path.join(self.tmp, "web2")
        os.makedirs(sibling)
        with open(os.path.join(sibling, "secret.txt"), "w", encoding="utf-8") as f:
            f.write("TOP-SECRET")
        self.old_web = webapi.WEB_DIR
        self.old_api = webapi.Handler.api
        webapi.WEB_DIR = web
        webapi.Handler.api = None
        self.httpd = ThreadingHTTPServer(("127.0.0.1", 0), webapi.Handler)
        self.port = self.httpd.server_address[1]
        self.thread = threading.Thread(target=self.httpd.serve_forever, daemon=True)
        self.thread.start()

    def tearDown(self) -> None:
        self.httpd.shutdown()
        self.httpd.server_close()
        webapi.WEB_DIR = self.old_web
        webapi.Handler.api = self.old_api
        shutil.rmtree(self.tmp, ignore_errors=True)

    def request(self, method, path, body=None, headers=None):
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=5)
        hdrs = dict(headers or {})
        if body is not None:
            hdrs.setdefault("Content-Type", "application/json")
        try:
            conn.request(method, path, body=body, headers=hdrs)
            res = conn.getresponse()
            return res.status, dict(res.getheaders()), res.read()
        finally:
            conn.close()

    def test_same_origin_and_local_client_allowed(self) -> None:
        status, _, data = self.request(
            "GET", "/api/ping", headers={"Origin": "http://127.0.0.1:%d" % self.port},
        )
        self.assertEqual(status, 200)
        self.assertTrue(json.loads(data)["ok"])
        status, _, _ = self.request("GET", "/api/ping")
        self.assertEqual(status, 200)

    def test_cross_origin_get_rejected(self) -> None:
        for headers in (
            {"Origin": "https://evil.example"},
            {"Origin": "null"},
            {"Sec-Fetch-Site": "cross-site"},
            {"Origin": "http://127.0.0.1:9999"},
        ):
            status, _, _ = self.request("GET", "/api/ping", headers=headers)
            self.assertEqual(status, 403, headers)

    def test_cross_origin_post_rejected_before_action(self) -> None:
        for headers in (
            {"Origin": "https://evil.example"},
            {"Origin": "null"},
            {"Sec-Fetch-Site": "cross-site"},
            {"Origin": "http://localhost:9999"},
        ):
            status, _, _ = self.request("POST", "/api/session/start", body="{}", headers=headers)
            self.assertEqual(status, 403, headers)

    def test_bad_host_rejected(self) -> None:
        status, _, _ = self.request("GET", "/api/ping", headers={"Host": "evil.example"})
        self.assertEqual(status, 403)

    def test_static_traversal_blocked(self) -> None:
        status, _, data = self.request("GET", "/..%2fweb2%2fsecret.txt")
        self.assertEqual(status, 404)
        self.assertNotIn(b"TOP-SECRET", data)

    def test_static_index_served(self) -> None:
        status, _, data = self.request("GET", "/")
        self.assertEqual(status, 200)
        self.assertIn(b"ok", data)


class UrlWhitelistCase(unittest.TestCase):
    def test_is_http_url(self) -> None:
        self.assertTrue(is_http_url("https://mooc2-ans.chaoxing.com/mooc2-ans/mycourse/studentcourse?courseid=1"))
        self.assertFalse(is_http_url("file:///C:/Windows/win.ini"))
        self.assertFalse(is_http_url("javascript:alert(1)"))
        self.assertFalse(is_http_url("ftp://example.com/a"))
        self.assertFalse(is_http_url(""))
        self.assertFalse(is_http_url("https://"))

    def test_http_get_refuses_file_url(self) -> None:
        with self.assertRaises(ValueError):
            http_get("file:///C:/Windows/win.ini")

    def test_add_course_refuses_non_http_url(self) -> None:
        api = webapi.Api.__new__(webapi.Api)  # 不走 __init__，避免读写真实 data/
        for url in ("file:///C:/Windows/win.ini", "javascript:alert(1)", "ftp://edu.cn/x"):
            res = api.add_course({"name": "测试课", "url": url})
            self.assertFalse(res["ok"], url)

    def test_engine_refuses_unsafe_node_url(self) -> None:
        engine = WatchEngine(None, None, open_url=lambda u: None)
        node = {"id": 1, "title": "示例", "course_id": "c1", "course_name": "示例课", "url": "javascript:alert(1)"}
        res = engine._open(node)
        self.assertFalse(res["ok"])


if __name__ == "__main__":
    unittest.main()
