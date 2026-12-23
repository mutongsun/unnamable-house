# 不可名状之屋 · 个人工具集

> 本地优先的小工具集合：到点自动处理、自动归档、自动归版本。数据尽量留在本机，不登录、不上传、不做会员。

这个仓库放着「不可名状之屋」这间个人工具屋的全部源码：桌面程序、网页面板、官网落地页和一个云函数示例。
每个工具都是从自己的麻烦里长出来的，先自用，再公开。

## 工具一览

| 工具 | 一句话 | 形态 | 目录 |
|---|---|---|---|
| **火花守护** | 到点自动给抖音好友/群聊发「续火花」表情 | Windows 桌面（PyQt5，需管理员） | [`火花守护/`](火花守护/) |
| **火花守护-web** | 同一套界面的网页版，用于演示与内嵌面板 | 静态页面 + 本地接口 | [`火花守护-web/`](火花守护-web/) |
| **课资守护** | 盯课程群文件、学习通任务点和教务通知，自动归档 | Windows 桌面（PyQt5 + 本地面板） | [`课资守护/`](课资守护/) |
| **版本守护** | 把同一份作业的多个版本自动归组、对比、找回旧版 | Windows 桌面（PyQt5 + 本地面板） | [`版本守护/`](版本守护/) |
| **视刷守护** | 盯学习通视频任务点，排队打开章节页、看完自动切下一节 | Windows 桌面（PyQt5 + 本地面板） | [`视刷守护/`](视刷守护/) |
| **整理守护** | 命令行五合一：提交包预检、打包减重、实验素材归档、截图板书归档、下载归位 | Windows 命令行（PyInstaller） | [`整理守护/`](整理守护/) |
| **在线小工具** | 12 个纯前端单页：JSON 整理、时间戳、Base64/URL 编解码、UUID、密码机、字数、文本对比、二维码、番茄钟、抽签、键屏检测 | 静态单页（断网可用） | [`火花守护-官网/tools/`](火花守护-官网/tools/) |
| **官网** | 工具集主页、各工具落地页与下载/校验总览页 | 纯静态站点 | [`火花守护-官网/`](火花守护-官网/) |
| **云函数示例** | CloudBase HTTP 云函数（hello） | Node.js | [`cloudfunctions/`](cloudfunctions/) |

## 截图

截图里的名单、课程、作业都是示例数据（页面的离线演示模式或临时示例目录），不含真实账号内容。

### 官网首页

![官网首页](docs/screenshots/site-home.jpg)

### 火花守护 · 守护总览（网页版面板）

![火花守护面板](docs/screenshots/sparkguard-panel.jpg)

### 课资守护 · 守护总览

![课资守护面板](docs/screenshots/kezi-overview.jpg)

### 版本守护 · 作业分组

![版本守护分组](docs/screenshots/versionguard-groups.jpg)

### 视刷守护 · 官网落地页

![视刷守护落地页](docs/screenshots/shishua-landing.jpg)

### 整理守护 · 官网落地页

![整理守护落地页](docs/screenshots/zhengli-landing.jpg)

## 目录结构

```text
.
├─ 火花守护/            # 抖音续火花桌面程序（源码 + spec + README）
├─ 火花守护-web/        # 网页版面板（静态，接口不通时用内置示例数据）
├─ 课资守护/            # 课程资料归档 + 学习通任务点（app/ web/ tests/）
├─ 版本守护/            # 作业版本归组与对比（app/ web/ tests/）
├─ 视刷守护/            # 学习通视频任务点排队与连播（app/ web/ tests/）
├─ 整理守护/            # 命令行五合一：提交预检 / 打包减重 / 素材与截图归档 / 下载归位（app/ tests/）
├─ 火花守护-官网/       # 官网静态站点（index.html / tools.json / changelog.json / changelog/ 完整更新日志页 / download/ 清单与下载校验总览页 / 各工具落地页）
├─ ops/                 # 自动化校验 / 巡检 / 一键发版脚本 + Playwright 冒烟 + 自测（Node）
├─ .github/workflows/   # GitHub Actions：CI（校验/冒烟/单测）+ 自动部署 + 每 6 小时线上巡检
├─ package.json         # npm 脚本入口（validate / test:e2e / monitor / release）
├─ cloudfunctions/      # CloudBase 云函数示例
├─ docs/screenshots/    # README 截图
└─ .gitignore           # 排除构建产物、安装包与本机 data/
```

## 各项目运行方式

每个子项目目录下都有一份自己的 README（运行、端口、数据/配置字段、接口与已知边界）：

- [火花守护/README.md](火花守护/README.md)（另含校准、模板与打包排障）
- [课资守护/README.md](课资守护/README.md)
- [版本守护/README.md](版本守护/README.md)
- [视刷守护/README.md](视刷守护/README.md)
- [整理守护/README.md](整理守护/README.md)

### 火花守护（桌面程序）

```bat
cd 火花守护
pip install -r requirements.txt
run.bat            :: 会自检管理员权限并提权，然后启动
```

必须使用管理员权限运行（抖音电脑版权限更高，否则窗口操作会被 UIPI 拦掉）。
首次使用要打开抖音电脑版并登录，然后在「校准界面」里逐项校准，再添加名单与时间点。
细节见 [`火花守护/README.md`](火花守护/README.md)。

### 火花守护-web（网页面板）

直接双击 `火花守护-web/index.html` 就能看：连不上 `127.0.0.1:8787` 时会自动退回内置示例数据。
也可以先启动桌面程序（它自带本地服务），再在浏览器打开面板，看到的就是真实数据。

### 课资守护（桌面程序）

```bat
cd 课资守护
python main.py            :: 起本地面板 http://127.0.0.1:8788，窗口 + 托盘
:: 或者只跑面板，用浏览器看
python -m app.webapi
```

- 配置：`data/config.json`（首次启动自动生成示例配置）
- 索引与任务点：`data/state.db`
- 首次运行在「课程名单」「监控源」里加课程、填群文件目录 / 学习通章节页 / 教务公告页，然后点「立即扫描」

测试：

```bat
cd 课资守护
python -m pytest tests -q
```

### 版本守护（桌面程序）

```bat
cd 版本守护
python main.py            :: 本地面板 http://127.0.0.1:8789，窗口 + 托盘
python -m app.webapi      :: 只跑面板
```

- 在「监控文件夹」里填一个作业目录（桌面 / 下载 / 课程文件夹都行），首次扫描只登记，不提醒
- 「作业分组」里按修改时间排 v1、v2、v3，重复副本标「同 vN」；可对比、可恢复旧版（复制副本，不覆盖）
- 规则（名字/正文相似度、时间窗口、扫描间隔）在「设置与说明」里调

测试：

```bat
cd 版本守护
python -m pytest tests -q
```

### 视刷守护（桌面程序）

```bat
cd 视刷守护
python main.py            :: 本地面板 http://127.0.0.1:8790，窗口 + 托盘
python -m app.webapi      :: 只跑面板
```

- 在「设置与说明」粘贴一段学习通 Cookie（只存本机 `data/config.json`）
- 在「课程与章节」加课程「章节」页地址，刷新一次后去「任务点清单」看哪些还没完成
- 「开始连播」会按未完成顺序打开章节页，定时复查完成状态，看完自动切下一节；视频要在浏览器里正常播放，程序不伪造观看进度

测试：

```bat
cd 视刷守护
python -m pytest tests -q
```

### 整理守护（命令行）

```bat
cd 整理守护
python main.py --help
python main.py precheck D:\作业\20231234_张三_实验1 --max-mb 50 --max-pages 30   :: 预检报告 + 规范 ZIP
python main.py slim D:\项目\课程设计 -o D:\课程设计_交.zip --keep-git             :: 排除依赖缓存再打包，出体积清单
python main.py materials D:\桌面\实验输出 --dest D:\报告素材 --watch              :: 按实验名/日期归档素材
python main.py shots D:\截图 --dest D:\复习归档 --courses "高等数学,线性代数"       :: 重命名归档 + 每门课复习 PDF
python main.py downloads C:\Users\你\Downloads --dest D:\课资库 --courses "高等数学" :: 只复制不删原文件，出今日清单
```

- 五个子命令分别对应：提交包预检、打包减重、实验素材归档、截图/板书归档、下载目录归位；默认只复制不删原文件，只有 `--move` 才移动
- 复习 PDF 生成依赖 Pillow；打包版已内置，源码运行需 `pip install pillow`
- 预检时 PDF 页数优先用 `pypdf` 读取（可选，`pip install pypdf`）；没装或解析失败时退回内置扫描（能处理压缩对象流 PDF），仍算不出的文件会在报告里明确标「无法校验页数」，有 `--max-pages` 上限时按未通过处理
- 测试：`cd 整理守护 && python -m pytest tests -q`（24 个用例，覆盖预检规则与页数告警、减重排除、素材/截图归档幂等、截图 PDF 增量、下载归位与状态原子写）

### 官网（静态站点）

```bat
cd 火花守护-官网
python -m http.server 8899
:: 打开 http://127.0.0.1:8899/
```

- 工具卡片来自 [`tools.json`](火花守护-官网/tools.json)，新增工具只需加一条 JSON；在线小工具统一放 `火花守护-官网/tools/<id>/index.html`，`category` 用 `web-tool`，首页「在线小工具」胶囊会自动筛出来
- 首页工具网格默认只展示前 6 张紧凑卡片（`featured` 优先），底部「展开全部」可展开/收起，切换分类或搜索时自动回到折叠状态；卡片描述单行省略（`title` 悬停看全文）、标签最多 2 个（其余合并成 `+N`）、只保留主按钮，「查看详情」等次要操作是低干扰文字链接
- 各工具落地页的版本号/大小/SHA-256 从各自的下载清单动态读取（火花守护 `download/version.json`，其余 `download/<工具 id>.json`）；`/download/` 是统一的「下载与校验」总览页，读取 [`tools.json`](火花守护-官网/tools.json) 与全部下载清单，渲染 5 个安装包的版本、大小、SHA-256 和发布日期，新增带 zip 的工具只要清单齐全就会自动出现
- 更新日志来自 [`changelog.json`](火花守护-官网/changelog.json)（数组，最新在前，每条 `date` / `tag` / `title` / `body`，均按纯文本渲染）：首页 `#changelog` 只展示最近 6 条，完整记录在 `/changelog/` 页，按月分组并支持关键词搜索与按工具筛选；新增一条只需在数组最前面插一条，或直接用 `npm run release` 自动写入

### cloudfunctions（CloudBase 云函数）

`cloudfunctions/hello` 是一个 Node.js HTTP 云函数示例（通过 HTTP 网关访问，跨域头由网关按安全域名注入）。
**去留决定**：保留作 CloudBase 调试 / 参考示例——官网与任何本地工具都不依赖它，它不是网站后端；如果不再需要，删除整个 `cloudfunctions/` 目录不影响校验、测试与部署。
用 CloudBase CLI 部署：

```bat
tcb fn deploy hello --dir cloudfunctions/hello --httpFn
:: 再补一条网关路由（不要用 --path 自动建路由，它会生成 SCF 类型路由，HTTP 访问报 400）
tcb gateway route add --path /hello --target function:hello
```

## AI 自更新（想法 → PR → 人工合并 → 自动部署）

半自动更新流程：**不直接推送 main**，由定时任务生成工具页并开 PR，人工审核合并后由 CI 自动部署。

```text
ideas.json（选题池）
   │  每周一 02:00 UTC（或 Actions 手动触发） idea-tool.yml
   ▼
取第一条 built=N 的 idea → 新建分支 ai/tool-<id>
   ▼
Claude Code headless 生成 火花守护-官网/tools/<id>/index.html + tools.json 追加一条
   ▼
ops/ideas.mjs guard（白名单）→ check-web-tool → validate → test:ops
   ▼
ideas.json 标记 built=Y → 提交到分支 → gh pr create（不自动合并）
   ▼
人工审核、Merge → ci.yml 自动跑 Playwright + 校验 + 部署
```

- `ideas.json`（仓库根目录）：`[{ "id": "json-diff", "title": "JSON 对比工具", "description": "……", "built": "N" }]`；平时往数组里加条目即可，`built` 改成 `"Y"` 表示已经生成过（工作流会自动改）。
- 可选 Secrets（三者配一个即可；不配置时工作流只打印跳过提示，不会失败）：`ANTHROPIC_API_KEY` 或 `CLAUDE_CODE_OAUTH_TOKEN`（Claude Code 官方凭据）；或 `DEEPSEEK_API_KEY`（用 DeepSeek 的 Anthropic 兼容接口 `https://api.deepseek.com/anthropic` 驱动 Claude Code，模型 `deepseek-chat`）。`GITHUB_TOKEN` 用默认令牌即可（workflow 已声明 `contents: write`、`pull-requests: write`）。
- 手动触发：Actions → `AI 工具灵感 · 自动开 PR` → Run workflow，可填 `idea_id` 指定想法；本地可先 `npm run idea:prompt` 看 prompt，再 `npm run check:tool -- --id <工具 id>` 检查生成结果。
- 安全边界：① **不开 auto-merge**，唯一上线入口是人工 Merge（建议在分支保护里把 `main` 设为必须 PR）；② 文件白名单由 `ops/ideas.mjs guard` 强制校验，只允许 `火花守护-官网/tools/<id>/index.html` 与 `火花守护-官网/tools.json`，超出即失败、不开 PR；③ `ops/check-web-tool.mjs` 禁止外链、网络请求、`eval`、`iframe` 等，并要求页面带返回链接、本地处理声明、`<h1>` 与 `tools.json` 一致；④ 新建 PR 后 `ci.yml` 会自动跑校验与 Playwright 冒烟。
- 相关文件：`ideas.json`、`.github/workflows/idea-tool.yml`、`.github/prompts/new-web-tool.md`、`ops/ideas.mjs`、`ops/check-web-tool.mjs`。

## 打包与发布

### 桌面程序（PyInstaller）

通用前提：`pip install pyinstaller`，在 Windows 上执行，产物在 `dist*/`（已加入 `.gitignore`）。

推荐用统一打包脚本（自动补 conda 运行库 PATH、带 web 目录、自检产物里 `_internal/web` 存在且不含 `data/`，并生成 `dist_release\<id>-<版本>-win64.zip`）：

```powershell
powershell -ExecutionPolicy Bypass -File ops\build.ps1 -Tool kezi   # huohua / kezi / banben / shishua / zhengli
powershell -ExecutionPolicy Bypass -File ops\build.ps1 -Tool zhengli -DryRun   # 只看命令不打包
```

下面的手动命令保留作排障参考（参数与脚本一致）。

**火花守护**（自带 spec）：

```bat
cd 火花守护
python -m PyInstaller --noconfirm --clean 火花守护.spec
:: 产物：dist\火花守护\火花守护.exe
```

**课资守护**：

```bat
cd 课资守护
pyinstaller --noconfirm --windowed --name 课资守护 --icon assets/icon.ico ^
  --add-data "web;web" --add-data "assets;assets" ^
  --exclude-module PySide6 --exclude-module PySide2 --exclude-module PyQt6 --exclude-module tkinter ^
  --distpath dist_kezi --workpath build_kezi main.py
```

**版本守护**：

```bat
cd 版本守护
set PATH=D:\anaconda3\Library\bin;%PATH%
pyinstaller --noconfirm --windowed --name 版本守护 ^
  --add-data "web;web" ^
  --exclude-module PySide6 --exclude-module PySide2 --exclude-module PyQt6 --exclude-module tkinter ^
  --distpath dist --workpath build main.py
```

**视刷守护**：

```bat
cd 视刷守护
set PATH=D:\anaconda3\Library\bin;%PATH%
pyinstaller --noconfirm --windowed --name 视刷守护 ^
  --add-data "web;web" ^
  --exclude-module PySide6 --exclude-module PySide2 --exclude-module PyQt6 --exclude-module tkinter ^
  --distpath dist --workpath build main.py
```

**整理守护**（命令行版，体积小很多，不需要 Qt）：

```bat
cd 整理守护
pyinstaller --noconfirm --console --name 整理守护 ^
  --exclude-module PyQt5 --exclude-module PySide6 --exclude-module PySide2 --exclude-module PyQt6 --exclude-module tkinter ^
  --exclude-module numpy --exclude-module matplotlib --exclude-module cv2 ^
  --distpath dist --workpath build main.py
```

打包注意事项（都是踩过的坑）：

- **打包前先把 conda 的运行库目录加进 PATH**（Git Bash：`PATH="/d/anaconda3/Library/bin:$PATH" python -m PyInstaller ...`，cmd：`set PATH=D:\anaconda3\Library\bin;%PATH%`）。
  否则 PyInstaller 找不到 `Qt5Widgets_conda.dll`、`Qt5WebEngineWidgets_conda.dll`、`sqlite3.dll` 等依赖，打出来的 exe 在没装 conda 的机器上会直接弹 `ImportError: DLL load failed while importing QtWidgets` / `Unhandled exception in script`。
- 面板靠 QtWebEngine 显示，**必须**把 `web` 目录一起打进去（`--add-data "web;web"`），否则窗口是空白。
- 排除列表别删：PySide6 / PySide2 / PyQt6 / tkinter 和 PyQt5 同时存在会让 PyInstaller 直接中止。
- 版本守护目前没有图标文件，想加图标先放 `版本守护/assets/icon.ico` 再补 `--icon`。
- 装在中文目录时，打包版会自动创建英文目录联接重启一次（`main.py` 里的 `_relaunch_via_ascii_link`），
  数据仍写回真实安装目录（环境变量 `COURSEGUARD_HOME` / `VERSIONGUARD_HOME` / `VIDEOGUARD_HOME`）。
- 升级时**不要覆盖 `data/`**：里面是监控配置、索引库，可能还有你自己粘贴的学习通 Cookie。
- 课资守护打包完成后，把 `dist_kezi\课资守护` 里的**内容**（`_internal` 与 exe，不要多包一层目录）压缩成 zip 上传官网，别只发 exe；版本守护、视刷守护、整理守护同理（`banben-1.0-win64.zip`、`shishua-1.0-win64.zip`、`zhengli-1.0-win64.zip`）。
- 命令行程序在 GBK 控制台里不要直接 print ✔/✘ 这类非 GBK 符号，会 `UnicodeEncodeError`；用「通过 / 提示 / 失败」这种中文文字即可（markdown 报告里可以保留符号）。
- 每次打包后先把 `data/` 删掉再压缩，别把本机配置和索引库发出去。

### 官网发布

推荐直接用一键发版脚本（自动算 SHA-256、放包、改清单 / tools.json / 落地页 / 更新日志、校验、提交打标签）：

```bat
npm run release -- --tool kezi --version 1.4 --zip D:\build\kezi-1.4-win64.zip ^
  --title "课资守护 v1.4 · 某某改进" --notes "这次改了什么……" --deploy
```

更新日志会自动插到 `火花守护-官网/changelog.json` 最前面，`tag` 默认取工具名（如「课资守护」），也可以用 `--tag "官网"` 之类覆盖；首页和 `/changelog/` 都读这一份数据。
不带 `--deploy` 时只提交并推送，由 GitHub Actions 在 main 上自动部署（需先配好 Secrets，见下文）。
手动发布仍然可行：

1. 把新的 zip 放进 `火花守护-官网/download/`，删掉旧版本包；
2. 更新 `download/kezi.json`、`download/banben.json`、`download/shishua.json`、`download/zhengli.json`、`download/version.json` 的 `version` / `file` / `size` / `sha256` / `released`；落地页里写死的后备文件名、大小、哈希也一起改成新值；
3. 在 `changelog.json` 数组最前面插入一条 `{ "date", "tag", "title", "body" }`（不要写 HTML 标签，页面按纯文本渲染）；
4. 更新 `tools.json` 里的版本号与下载链接，详情链接加 `?v=新版本` 绕过静态托管缓存；
5. `npm run validate` 确认全部一致后，再用 `tcb hosting deploy` 上传并跑 `npm run validate:online` 复核。

> `download/*.zip` 被 `.gitignore` 忽略，CI 的 checkout 里没有这些大文件；`tcb hosting deploy 火花守护-官网` 不带 `--prune` 时不会删除线上已有的 zip，所以日常改页面 / 清单只需 push，zip 会留在线上不动。CI 部署后跑 `validate.mjs --online` 会逐个核对这些 zip 是否可达、大小是否与清单一致，不一致就让流水线变红。**新版本的新文件名**第一次发布前，仍需先在本地执行一次 `tcb hosting deploy "火花守护-官网/download/<file>" "download/<file>" --env-id ...` 把包传上去，再提交清单。不要在 CI 里「先从线上下载再传回去」：Runner 跨境下载大包容易超时截断，会把线上好包覆盖成坏包。

## 自动化测试与运维

网站是纯静态站点（不需要构建），本地工具是 Python；所以整套自动化用 Node 脚本做校验 / 冒烟 / 巡检，用 pytest 跑各守护的核心逻辑，统一收在同一个 GitHub Actions 流水线里。

```text
改代码 / tools.json / 发新版
        ↓ git push / PR
CI（.github/workflows/ci.yml）
  ├─ ops/validate.mjs：tools.json 字段、id 唯一、清单 ↔ 版本 ↔ SHA-256 ↔ 落地页、站内链接与 #锚点、下载总览页引用、changelog.json 格式与页面引用
  ├─ Playwright 冒烟：首页卡片/搜索/筛选、更新日志页搜索与筛选、下载与校验页、下载按钮、在线演示跳转、375px 与手机顶栏不溢出/不折行
  └─ pytest：火花守护（Windows）、课资守护、版本守护、视刷守护、整理守护
        ↓ 合并 main（四项全绿）
CD：自动部署 火花守护-官网/ 到 CloudBase 静态托管（需仓库 Secrets）→ 发布后线上复核
        ↓
定时巡检（.github/workflows/monitor.yml，每 6 小时）：首页 200 / 清单一致 / 安装包可达且大小一致，失败发 Webhook 告警
```

### 本地命令

```bash
npm install                          # 只装 Playwright 测试依赖（官网本身零依赖）
npx playwright install chromium      # 首次需要下载浏览器
npm run validate                     # 本地官网校验（清单 / 链接 / 更新日志 / 本地有 zip 时核对哈希）
npm run validate:online              # 再查一遍线上：tools.json 与 changelog.json 一致、安装包大小、各页面 200
npm run test:ops                     # 校验脚本自身的单元测试（node --test）
npm run test:e2e                     # Playwright 端到端冒烟（自动起本地静态服务器 4321）
npm run monitor                      # 线上巡检（等价于 validate:online，带本地日志 ops/logs/）
npm run monitor -- --deep            # 线上巡检 + 把安装包完整下回来核对 SHA-256（慢）
npm run sync:sparkguard              # 改完 火花守护-web 后同步官网 /sparkguard/ 在线演示副本
npm run idea:prompt                  # 预览下一条 AI 工具想法的提示词（不调用模型）
npm run check:tool -- --id <id>      # 检查某个在线小工具页面是否满足接入规范
bash ops/run-tests.sh                # 本地一键跑全部：校验 + 自测 + 5 个守护 pytest + Playwright
powershell -ExecutionPolicy Bypass -File ops\run-tests.ps1   # 同上，Windows 原生版（可加 -SkipE2e）
```

### GitHub Actions 与所需 Secrets

工作流文件在 `.github/workflows/`（`ci.yml`、`monitor.yml`）。如果之后要改工作流并推送，本机 `gh` 令牌需要带 `workflow` 权限（当前已配好；换令牌时用 `gh auth refresh -h github.com -s workflow` 补）。

仓库 `Settings → Secrets and variables → Actions` 里配置：

| Secret | 用途 | 是否必需 |
|---|---|---|
| `CLOUDBASE_API_KEY` | CloudBase 控制台生成的 API Key（JWT 形式），CLI 通过 `CLOUDBASE_API_KEY` 环境变量识别，优先级高于腾讯云密钥 | 自动部署首选；已配置 |
| `CLOUDBASE_ENV_ID` | CloudBase 环境 ID，不配默认 `curved-barracuda-d3e5huo3346f130` | 可选（已配置） |
| `TCB_SECRET_ID` / `TCB_SECRET_KEY` | 腾讯云 API 密钥 SecretId / SecretKey，作为 API Key 的备选凭据 | 可选；配了也能部署（不配 API Key 时才用） |
| `TCB_ENV_ID` | 腾讯云密钥方式下的环境 ID，不配默认同上的环境 | 可选 |
| `ALERT_WEBHOOK_URL` | 巡检失败时的告警机器人地址（飞书 / 钉钉 / 企微群机器人 Webhook，发 text 消息） | 可选；不配则只让 Actions 任务变红 |

> 部署任务会先检查凭据：有 `CLOUDBASE_API_KEY` 就用 API Key 方式，否则退回 `TCB_SECRET_ID/KEY`，都没有则跳过部署并在 Actions 里给出提示。

- `ci.yml`：PR / push main 时跑校验、校验脚本自测、Playwright 冒烟、5 个守护单测；push main（或在 Actions 页面手动 Run workflow，分支选 main）且全部通过后执行部署 + 线上复核。
- `monitor.yml`：每 6 小时（UTC 17 分）跑 `ops/monitor.mjs`，也可在 Actions 页面手动触发并勾选 deep 深查哈希。
- 本机另有 Windows 任务计划兜底巡检：`powershell -ExecutionPolicy Bypass -File ops\register-task.ps1 -Action register`（每 6 小时跑一次 `ops/monitor.mjs`，结果写到 `ops/logs/`；`-Action status` 查看、`-Action unregister` 卸载）。
- 外部 Uptime 检测可选：在 UptimeRobot 之类的免费服务里监控首页地址，间隔 5 分钟，作为「站点完全打不开」时的兜底告警（这类服务需要自己注册账号，不在仓库里）。

### 回滚与备份

- **代码与清单**：Git 就是备份；每次发版脚本会打标签 `<tool>-v<版本>`（例如 `kezi-v1.4`），清单、`tools.json`、落地页、更新日志都在标签里。
- **先回滚止血，再查原因**：
  1. 优先在 CloudBase 控制台的静态托管历史里回退到上一个版本（以控制台实际提供的历史/回滚入口为准）；
  2. 或在本地用 Git 回到上一个正常提交/tag，重新部署：`git checkout <上一个-tag> -- 火花守护-官网` 后 `tcb hosting deploy 火花守护-官网 --env-id curved-barracuda-d3e5huo3346f130 --verify --concurrency 20`，再 `npm run validate:online` 复核。
- **安装包**：`download/*.zip` 体积大、不进 Git；发版脚本默认覆盖同名旧包，如需保留旧版请把旧 zip 另存一份（例如 `download/_archive/`，已在 `.gitignore` 中忽略），并确保旧清单从 tag 里可取回。

## 数据与隐私

- 所有工具的运行数据都在各自目录的 `data/` 下，**已被 `.gitignore` 排除**；不要把 `data/` 提交到仓库。
- 课资守护可能在本机保存你粘贴的学习通 Cookie，仅用于读取任务点列表，不上传。
- 火花守护通过模拟界面操作抖音电脑版，不是官方接口；有验证码/风控风险，请只对真实好友低频使用。
- 官网截图与演示数据都已脱敏，不含真实昵称、课程和作业内容。

## 说明

本项目为个人自用工具集合，与抖音、学习通、超星、学校等平台均无隶属关系。
下载页与落地页中提到的「已上线 / 内测中」仅表示本人自用状态，不构成任何服务承诺。
