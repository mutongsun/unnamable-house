"""本地面板接口安全基线测试：跨站请求拦截、CORS 头、静态路径穿越。"""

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


class FakeApi:
    def refresh(self) -> None:
        return None


class WebApiSecurityCase(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.mkdtemp(prefix="sg_web_")
        web = os.path.join(self.tmp, "web")
        os.makedirs(web)
        with open(os.path.join(web, "index.html"), "w", encoding="utf-8") as f:
            f.write("<h1>ok</h1>")
        # 名字以 web 开头的兄弟目录：老的 startswith 前缀校验会放行它，新校验必须拦住
        sibling = os.path.join(self.tmp, "web2")
        os.makedirs(sibling)
        with open(os.path.join(sibling, "secret.txt"), "w", encoding="utf-8") as f:
            f.write("TOP-SECRET")
        self.old_web = webapi.WEB_DIR
        self.old_api = webapi.Handler.api
        webapi.WEB_DIR = web
        webapi.Handler.api = FakeApi()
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

    def test_same_origin_api_allowed_without_wildcard_cors(self) -> None:
        status, headers, data = self.request(
            "GET", "/api/ping", headers={"Origin": "http://127.0.0.1:%d" % self.port},
        )
        self.assertEqual(status, 200)
        self.assertTrue(json.loads(data)["ok"])
        self.assertNotIn("Access-Control-Allow-Origin", headers)

    def test_local_client_without_origin_allowed(self) -> None:
        status, _, _ = self.request("GET", "/api/ping")
        self.assertEqual(status, 200)

    def test_cross_origin_get_rejected(self) -> None:
        status, headers, _ = self.request("GET", "/api/ping", headers={"Origin": "https://evil.example"})
        self.assertEqual(status, 403)
        self.assertNotIn("Access-Control-Allow-Origin", headers)

    def test_cross_site_post_rejected_before_action(self) -> None:
        for headers in (
            {"Origin": "https://evil.example"},
            {"Origin": "null"},
            {"Sec-Fetch-Site": "cross-site"},
            {"Sec-Fetch-Site": "same-site"},
            {"Origin": "http://127.0.0.1:9999"},
        ):
            status, _, _ = self.request("POST", "/api/run", body='{"dryRun": true}', headers=headers)
            self.assertEqual(status, 403, headers)

    def test_same_origin_post_allowed_through_router(self) -> None:
        # 不带 Origin 的同源/本机调用能通过守卫，走到路由（这里落在未知接口 404，而不是 403）
        status, _, _ = self.request("POST", "/api/unknown", body="{}")
        self.assertEqual(status, 404)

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


if __name__ == "__main__":
    unittest.main()
