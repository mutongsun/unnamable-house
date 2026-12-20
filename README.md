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
| **官网** | 工具集主页、各工具落地页与下载页 | 纯静态站点 | [`火花守护-官网/`](火花守护-官网/) |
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

## 目录结构

```text
.
├─ 火花守护/            # 抖音续火花桌面程序（源码 + spec + README）
├─ 火花守护-web/        # 网页版面板（静态，接口不通时用内置示例数据）
├─ 课资守护/            # 课程资料归档 + 学习通任务点（app/ web/ tests/）
├─ 版本守护/            # 作业版本归组与对比（app/ web/ tests/）
├─ 视刷守护/            # 学习通视频任务点排队与连播（app/ web/ tests/）
├─ 火花守护-官网/       # 官网静态站点（index.html / tools.json / download/ / 各工具落地页）
├─ cloudfunctions/      # CloudBase 云函数示例
├─ docs/screenshots/    # README 截图
└─ .gitignore           # 排除构建产物、安装包与本机 data/
```

## 各项目运行方式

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

### 官网（静态站点）

```bat
cd 火花守护-官网
python -m http.server 8899
:: 打开 http://127.0.0.1:8899/
```

- 工具卡片来自 [`tools.json`](火花守护-官网/tools.json)，新增工具只需加一条 JSON
- 下载页版本号/大小/SHA-256 从 [`download/kezi.json`](火花守护-官网/download/kezi.json) 动态读取

### cloudfunctions（CloudBase 云函数）

`cloudfunctions/hello` 是一个 Node.js HTTP 云函数示例（通过 HTTP 网关访问，跨域头由网关按安全域名注入）。
用 CloudBase CLI 部署：

```bat
tcb fn deploy hello --dir cloudfunctions/hello --httpFn
:: 再补一条网关路由（不要用 --path 自动建路由，它会生成 SCF 类型路由，HTTP 访问报 400）
tcb gateway route add --path /hello --target function:hello
```

## 打包与发布

### 桌面程序（PyInstaller）

通用前提：`pip install pyinstaller`，在 Windows 上执行，产物在 `dist*/`（已加入 `.gitignore`）。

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

打包注意事项（都是踩过的坑）：

- **打包前先把 conda 的运行库目录加进 PATH**（Git Bash：`PATH="/d/anaconda3/Library/bin:$PATH" python -m PyInstaller ...`，cmd：`set PATH=D:\anaconda3\Library\bin;%PATH%`）。
  否则 PyInstaller 找不到 `Qt5Widgets_conda.dll`、`Qt5WebEngineWidgets_conda.dll`、`sqlite3.dll` 等依赖，打出来的 exe 在没装 conda 的机器上会直接弹 `ImportError: DLL load failed while importing QtWidgets` / `Unhandled exception in script`。
- 面板靠 QtWebEngine 显示，**必须**把 `web` 目录一起打进去（`--add-data "web;web"`），否则窗口是空白。
- 排除列表别删：PySide6 / PySide2 / PyQt6 / tkinter 和 PyQt5 同时存在会让 PyInstaller 直接中止。
- 版本守护目前没有图标文件，想加图标先放 `版本守护/assets/icon.ico` 再补 `--icon`。
- 装在中文目录时，打包版会自动创建英文目录联接重启一次（`main.py` 里的 `_relaunch_via_ascii_link`），
  数据仍写回真实安装目录（环境变量 `COURSEGUARD_HOME` / `VERSIONGUARD_HOME`）。
- 升级时**不要覆盖 `data/`**：里面是监控配置、索引库，可能还有你自己粘贴的学习通 Cookie。
- 课资守护打包完成后，把 `dist_kezi\课资守护` 里的**内容**（`_internal` 与 exe，不要多包一层目录）压缩成 zip 上传官网，别只发 exe；版本守护、视刷守护同理（`banben-1.0-win64.zip`、`shishua-1.0-win64.zip`）。
- 每次打包后先把 `data/` 删掉再压缩，别把本机配置和索引库发出去。

### 官网发布

1. 把新的 zip 放进 `火花守护-官网/download/`，删掉旧版本包；
2. 更新 `download/kezi.json`、`download/banben.json`、`download/shishua.json`、`download/version.json` 的 `version` / `size` / `sha256` / `released`（sha256 用 `Get-FileHash` 算）；落地页里写死的后备大小、哈希也一起改成新值；
3. 更新 `tools.json` 里的版本号与下载链接，页面链接加 `?v=新版本` 绕过静态托管缓存；
4. 整体上传到 CloudBase 静态托管（或任意静态服务器），确认下载页显示的哈希与实际文件一致。

## 数据与隐私

- 所有工具的运行数据都在各自目录的 `data/` 下，**已被 `.gitignore` 排除**；不要把 `data/` 提交到仓库。
- 课资守护可能在本机保存你粘贴的学习通 Cookie，仅用于读取任务点列表，不上传。
- 火花守护通过模拟界面操作抖音电脑版，不是官方接口；有验证码/风控风险，请只对真实好友低频使用。
- 官网截图与演示数据都已脱敏，不含真实昵称、课程和作业内容。

## 说明

本项目为个人自用工具集合，与抖音、学习通、超星、学校等平台均无隶属关系。
下载页与落地页中提到的「已上线 / 内测中」仅表示本人自用状态，不构成任何服务承诺。
