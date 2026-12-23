你正在为「不可名状之屋」官网生成一个新的在线小工具页面，并在工具注册表里登记它。

## 本次想法

- id：{{IDEA_ID}}
- 名称：{{IDEA_TITLE}}
- 描述：{{IDEA_DESCRIPTION}}

## 只能修改这两个文件（文件白名单，改其他文件会被自动拒绝）

1. `火花守护-官网/tools/{{IDEA_ID}}/index.html`（新建）
2. `火花守护-官网/tools.json`（在数组末尾追加一条记录，已有条目不要动）

禁止修改 `ideas.json`、`README.md`、`package.json`、`.github/`、`ops/`、其他工具的页面和任何下载清单；不要新增依赖，不要联网，不要引入外部脚本 / 字体 / 图片 CDN。

## 必须遵守的页面约定（可参考 `火花守护-官网/tools/json-format/index.html` 的写法）

- 单个 HTML 文件，内嵌 CSS 与 JS，零依赖、断网可用；所有数据只在浏览器本地处理，不上传、不保存。
- 视觉风格与站点一致（新粗野主义）：亮黄底 `#FFD60A`、白卡片、2px 黑描边、硬投影（`box-shadow: 5px 5px 0 #111`）、强调色 `#FF4B2B`、圆角胶囊按钮、`--display / --body / --mono` 字体变量；移动端 375px 不横向溢出（小屏改单列）。
- 必备结构：
  - `<head>` 里要有：`<meta charset="UTF-8">`、`<meta name="viewport" content="width=device-width, initial-scale=1">`、`<title>... · 不可名状之屋</title>`、`<meta name="description" content="...">`
  - 顶栏返回链接必须是：`<a class="back" href="../../#tools">← 全部工具</a>`
  - `<h1>` 的文本必须与 `tools.json` 里的 `name` 完全一致
  - 页尾必须有：`<p class="privacy">本地处理 · 不上传 · 断网可用</p>`
- 功能要求：完整实现想法描述里的交互；空输入、错误输入给明确的中文提示（不要静默失败）；主按钮可点击、支持回车触发；不要写 `eval` / `new Function` / `fetch` / `XMLHttpRequest` / `WebSocket` / `document.cookie` / `<iframe>` / 任何 `http(s)://` 外链资源。
- 可用的图标 key（`tools.json` 的 `icon` 从这些里选）：`flame`、`monitor`、`layers`、`play`、`code`、`clock`、`lock`、`link`、`hash`、`key`、`type`、`diff`、`qr`、`timer`、`dice`、`keyboard`、`box`、`bolt`。

## tools.json 追加记录模板

```json
{
  "id": "{{IDEA_ID}}",
  "name": "{{IDEA_TITLE}}",
  "category": "web-tool",
  "status": "已上线",
  "platform": ["Web"],
  "version": "v1.0",
  "summary": "一句话说明它做什么，强调本地处理、不上传。",
  "icon": "code",
  "tags": ["断网不上传", "免安装"],
  "actions": [{ "label": "打开使用", "type": "primary", "href": "/tools/{{IDEA_ID}}/" }],
  "featured": false
}
```

## 交付前自检

确认文件路径正确、`tools.json` 追加后仍是合法 JSON 数组、页面没有外部请求、没有语法错误，且页面脚本对输入做了转义（不要把用户输入直接拼进 `innerHTML`）。
