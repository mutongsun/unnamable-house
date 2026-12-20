const http = require("http");
const { URL } = require("url");

// 该函数通过 HTTP 网关访问，跨域响应头由网关按环境「安全域名」白名单统一注入。
// 这里不要再设置 Access-Control-Allow-Origin，否则会拼出非法值被浏览器拦截。
const CORS_HEADERS = {};

const ENV_ID = process.env.TCB_ENV || process.env.SCF_NAMESPACE || "unknown";

function sendJson(res, statusCode, data) {
  res.writeHead(statusCode, {
    "Content-Type": "application/json; charset=utf-8",
    "Cache-Control": "no-store",
    ...CORS_HEADERS,
  });
  res.end(JSON.stringify(data));
}

function sendOptions(res) {
  res.writeHead(204, CORS_HEADERS);
  res.end();
}

const server = http.createServer((req, res) => {
  if (req.method === "OPTIONS") {
    sendOptions(res);
    return;
  }

  const url = new URL(req.url || "/", "http://127.0.0.1");

  if (req.method === "GET" && url.pathname === "/health") {
    sendJson(res, 200, { ok: true });
    return;
  }

  if (req.method === "GET") {
    const name = url.searchParams.get("name") || "CloudBase";
    sendJson(res, 200, {
      ok: true,
      message: `Hello, ${name}!`,
      source: "hello 云函数（HTTP 类型）",
      envId: ENV_ID,
      path: url.pathname,
      runtime: process.version,
      serverTime: new Date().toISOString(),
    });
    return;
  }

  sendJson(res, 405, { ok: false, error: "Method Not Allowed" });
});

server.listen(9000, () => {
  console.log("hello http function listening on 9000");
});
