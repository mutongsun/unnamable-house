# 火花守护 · 抖音续火花本地工具（非官方）v1.2.1

> Windows 10/11 x64 · 抖音电脑版 8.8.x · 只在本机运行

每天到点自动操作抖音电脑版，给名单里的好友或群聊发送**「续火花」表情**（表情包面板里的火焰表情，点击即发送），
也可以切换为发送**文字消息**；另附私信列表扫描，帮你挑出可能还需要续火花的人。

> **重要**
> 抖音没有开放续火花或私信发送接口。本工具不是抖音官方产品，只通过 Windows 界面自动化模拟人工点击与键盘输入。
> 请只给真实的互关好友或群聊低频使用；仍可能遇到验证码、风控或账号受限，风险由使用者自行承担。
> **已经断掉的火花不能恢复，本工具只能维持还没断的。**

---

## 完成标准（口径）

火花颜色变亮 / 保持不变，需要**双方都发消息**。本工具只负责我方这一侧：

- 当天我方把「续火花」表情发出去，并**确认出现新气泡** → 记为 **我方已发**
- **不要求对方回复**，也**不会**因为火花颜色没亮、显示「重燃中」或对方没回而重复发送

界面上的「待发 / 我方已发 / 待核对」全部是**我方**发送状态：

| 状态 | 含义 | 会不会自动重发 |
|---|---|---|
| 待发 | 今天我方还没发 | 会 |
| 我方已发 | 已确认出现新气泡 | 不会 |
| 待核对 | 点了发送但没确认到新气泡，或发送动作本身失败 | **不会**，等人工看 |

同一天对同一目标最多自动尝试一次，这是硬规则（`app/state.py` 里的 `AUTO_SEND_STATUSES`）。

---

## 快速开始

```bat
:: 1. 装依赖（Python 3.10+）
pip install -r requirements.txt

:: 2. 以管理员身份运行（必须，原因见下）
run.bat
```

启动时如果没带管理员权限，程序会自己弹 UAC 提权。**不要用非管理员权限硬跑**：抖音电脑版以更高权限运行，
非管理员进程连窗口置前和截图都会被 Windows 的 UIPI 拦掉。

### 首次使用四步

1. **打开抖音电脑版并登录**，停在任意页面即可
2. 主界面 → **校准界面** → 抓图 → 逐项点一遍（见下节）
3. **名单**页添加好友/群聊名字，选「续火花表情」或「文字消息」
4. **调度与安全**页设好时间点 → 保存配置 → 可先点「演练（不发送）」验证链路

### 校准清单

`校准向导` 里每一项对应抖音界面上一个位置，点错就重抓重标：

| 锚点 | 点哪里 |
|---|---|
| 顶部「消息」入口 | 标题栏右侧的气泡图标（带未读数） |
| 聊天视图左上角「‹」 | 私信抽屉内、头像左边的返回箭头，用于回到会话列表 |
| 会话列表「搜索」框 | 列表顶部「🔍 搜索」输入框 |
| 搜索结果第一行 | 搜出来的第一个会话（一般不用，留着兜底） |
| 搜索结果「发消息」按钮 | 搜索结果行右侧的「发消息」按钮——**真正进入聊天靠它**，点行本身不会进 |
| 聊天输入框 | 底部「发送消息」文字处 |
| 输入栏「表情」按钮 | 输入框右侧的笑脸图标 |
| 输入栏「发送」按钮 | 笑脸右边的红色圆形上箭头 |
| 火焰表情（兜底坐标） | 表情面板里第一个「续火花」表情 |

模板（比坐标更关键，识别靠它）：`smiley`（表情按钮）、`flame`（续火花）、`placeholder`（发送消息占位文字）、
`send`（发送按钮）、`msg_nav`（消息图标）、`list_search`（会话搜索框）。

改版或换分辨率后，**重跑 `python tools/selfcheck.py`（管理员）**，它会打印每一环节是否还能识别，
结果写到 `data/logs/selfcheck.txt`。自检通过才代表界面没变。

---

## 工作原理

```
找窗口(win32) → 置前+最大化 → PrintWindow 截图
      ↓
模板匹配判定当前视图：会话列表 / 聊天 / 表情面板
      ↓
相对坐标点击（锚点固定在私信抽屉右侧，抽屉宽度不随窗口变化）
      ↓
发送后对比消息区像素差 → 判定是否出现新气泡
```

- **为什么不用 UIA**：抖音电脑版是 Chromium 内核，UIA 树里网页内容只有一个空的
  `Chrome_RenderWidgetHostHWND`，拿不到任何按钮（已实测）。所以只用 UIA 定位窗口，其余全靠图像识别。
- **为什么用 PrintWindow**：不受遮挡影响，抖音窗口被别的窗口盖住也能取到画面（实测表情面板也能抓到）。
- **为什么坐标相对右边缘**：左侧内容区随窗口宽度伸缩，右侧私信抽屉宽度固定，所以右/下偏移稳定。
- **防发错人**：进会话后会 OCR 一次聊天头部昵称，和名单里的名字做宽松比对；对不上就**中止发送**并记为「待核对」，宁可不发也不发错。（OCR 依赖 `rapidocr-onnxruntime`，没装则跳过此校验并照常发送）
- **扫描私信列表**也依赖同一个 OCR：`pip install rapidocr-onnxruntime`，装好后名单页点「扫描私信列表」会把人名读出来加进名单。

## 目录结构

```
火花守护/
├─ main.py                 入口（自动提权）
├─ run.bat                 双击启动桌面版
├─ run_web.bat             启动本地网页版（127.0.0.1:8787）
├─ app/
│  ├─ config.py            配置模型 + 默认锚点
│  ├─ winapi.py            窗口/截图/点击/输入
│  ├─ vision.py            模板匹配、区域差分、锚点换算
│  ├─ douyin.py            抖音驱动（视图切换、发送、扫描）
│  ├─ webapi.py            本地网页接口 + 静态资源服务
│  ├─ state.py             每日状态机 + 运行记录（SQLite）
│  ├─ runner.py            一轮执行、随机延迟、熔断、定时判断
│  ├─ logger.py            文件日志 + 界面日志
│  └─ ui/                  主界面 + 校准向导
├─ assets/templates/       识别模板（可被校准覆盖）
├─ data/                   config.json、state.db、logs/
├─ tools/selfcheck.py      界面自检（只识别不发送）
└─ tests/                  状态机与几何换算单元测试
```

## 本地网页（可选）

命令行之外，还带一套网页版管理界面（四个页面：守护总览 / 续火花名单 / 运行记录 / 设置与说明）。

```bat
:: 以管理员身份运行（要能在网页上点「立即续火花」，必须提权）
run_web.bat
:: 浏览器会自动打开 http://127.0.0.1:8787/
```

- 只监听 `127.0.0.1`，不对外网开放；没有登录鉴权，别把 `HOST` 改成 `0.0.0.0`。
- 前端文件在同级目录 `..\火花守护-web\`。**直接双击 `index.html` 也能看**，但那时读的是内置 mock 数据；
  只有通过 `http://127.0.0.1:8787/` 打开，才是真实名单/状态/记录。
- 网页里的「立即续火花」是真实发送，走的是同一套引擎与状态机，同样遵守「同一天不重复发」。

接口（JSON，均为 `GET` 读 / `POST` 写）：

| 方法 | 路径 | 作用 |
|---|---|---|
| GET | `/api/ping` | 探活 |
| GET | `/api/overview` | 总览：统计、前 6 条、定时计划、上次运行 |
| GET | `/api/targets` | 完整名单 + 今日状态 |
| GET | `/api/logs` | 运行记录（`run_log` 表） |
| GET | `/api/settings` | 发送设置 + 定时计划 |
| POST | `/api/plan` | 改定时（enabled / time / catchUp / idleWait） |
| POST | `/api/settings` | 改发送设置 |
| POST | `/api/targets/enable` | 启用/停用（`ids`, `enabled`） |
| POST | `/api/targets/remove` | 删除（`ids`） |
| POST | `/api/targets/add` | 新增（`name`, `kind`） |
| POST | `/api/targets/detect` | 扫描私信列表自动加人（需 OCR 与管理员） |
| POST | `/api/run` + GET `/api/run/status` | 启动一轮并轮询进度 |
| POST | `/api/quickcheck` | 检查权限与抖音窗口 |

## 打包成 exe（分发给别人用）

```powershell
cd e:\火火\火花守护
python -m PyInstaller --noconfirm --clean --windowed --name "火花守护" `
  --add-data "assets;assets" --add-data "..\火花守护-web;web" `
  --exclude-module rapidocr_onnxruntime --exclude-module onnxruntime --exclude-module pytest `
  --exclude-module matplotlib --exclude-module pandas --exclude-module scipy --exclude-module uiautomation main.py
:: 或者直接用 spec（已包含 assets 与 ../火花守护-web → web）
python -m PyInstaller --noconfirm --clean 火花守护.spec
```

产物在 `dist\火花守护\`（onedir，约 351 MB；zip 后约 132 MB）。要点：

- **不要把 `_internal\cv2\opencv_videoio_ffmpeg*.dll` 删掉**：OpenCV 5 的 `cv2.pyd` 在 import 时会加载它们，删了程序会静默退出、只留两行日志。
- 带 OCR 的版本：把 `--exclude-module rapidocr_onnxruntime --exclude-module onnxruntime` 换成
  `--collect-data rapidocr_onnxruntime --collect-binaries onnxruntime --copy-metadata rapidocr_onnxruntime --copy-metadata onnxruntime`，
  体积约 413 MB（zip 165 MB），`_internal` 里会有 3 个 `.onnx` 模型。
- **不要用 `--collect-all onnxruntime`**：它会把 PySide6 也拖进来，PyInstaller 遇到 PyQt5 + PySide6 两套 Qt 绑定会直接中止；
  另外 collect-all 的依赖扫描极慢（实测 7 分钟还没出 TOC）。用上面按需 collect 的方式，约 45 秒完成。
- 打包版的 `data/` 写在 exe 同级目录（`sys.frozen` 判断在 `app/config.py`），所以升级时别覆盖 `data/`。
- 打包版**内含网页版**：`..\火花守护-web` 通过 `--add-data "..\火花守护-web;web"` 打进 `_internal\web`，主程序启动时优先用网页版窗口，网页版不可用时自动回退到桌面版窗口。
- 改过 `火花守护-web` 后要重新打包才会进包；`火花守护.spec` 的 `datas` 已包含 `WEB_SRC → web`，用 spec 打包与命令行效果一致。

## 安全建议

- 每天 1 次足够，**不要**把目标间延迟调到 1 秒以内（默认 2.5~7 秒随机）
- 名单只放真实互关好友 / 群聊，别群发陌生人
- 出现验证码、滑块、异常提示时立刻停用；工具的熔断会在**连续失败 3 次**时自动中止本轮
- 「只发当前会话」模式最稳（不依赖会话搜索），适合名单只有一两个人的情况

## 故障排查

| 现象 | 原因 | 处理 |
|---|---|---|
| 报「抖音窗口抢不到前台」 | 有别的窗口抢焦点，或未提权 | 关掉遮挡窗口 / 以管理员运行 |
| 报「打不开私信会话列表」 | 未登录，或抽屉改版 | 手动点开一次私信，再跑自检 |
| 报「表情面板里没有找到火焰表情」 | 表情面板顺序变了 / 模板失效 | 校准里重新截 `flame` 模板 |
| 一直「待核对」 | 消息区有视频在播导致差分噪声大 | 调大「新气泡判定阈值」或换安静会话测试 |
| 校准里点了没反应 | 缩略图有留白 | 点在图上目标的正中心 |
| 抓图全黑 | 权限不足 | 以管理员运行 |

### 踩过的坑（留给二次开发）

1. 抖音进程权限高于普通进程：`SetWindowPos`/`PrintWindow`/UIA 全部返回「拒绝访问」，**必须提权**。
2. `cv2.imwrite` 在中文路径下会静默失败（返回 False 但不抛异常），模板要用 PIL 或 `imencode().tofile()` 写。
3. 自己从截图裁的模板去同一张图里匹配会得到 1.000（自己匹配自己），**不能用它验证模板是否正确**；
   要用连通域分析量出图标真实包围盒再裁。
4. 抖音最小化到托盘后 `PrintWindow` 只会拿到 237×39 的空白图，必须先 `SC_RESTORE` + 最大化。

## 二次开发

- 所有界面位置在 `data/config.json` 的 `anchors` 里，格式为「距右边缘 x / 距上或下边缘 y」
- 识别模板在 `assets/templates/*.png`，阈值在 `app/vision.py` 与驱动里
- 状态机规则集中在 `app/state.py`，改口径只动这里
- 新增发送方式：实现 `DouyinDriver.send()` 里的分支即可
