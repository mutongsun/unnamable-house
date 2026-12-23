# 视刷守护 · VideoGuard

读取学习通课程的章节页，把未完成的视频/阅读任务点排成清单，一键「连播」：按顺序在系统浏览器打开章节页，定时复查完成状态，看完自动切下一节。**只做只读检查与排队打开，不伪造观看进度，不碰学习通里的数据。**

## 运行

```bat
cd 视刷守护
python main.py            :: 本地面板 http://127.0.0.1:8790/，窗口 + 系统托盘
python -m app.webapi      :: 只跑本地面板
run_web.bat
```

1. 在「设置与说明」粘贴一段学习通 Cookie（只存本机 `data/config.json`）
2. 在「课程与章节」添加课程「章节」页地址，点「刷新」读取任务点
3. 「任务点清单」按未完成筛选；「开始连播」按队列打开章节页

## 数据目录（`data/`，已被 `.gitignore` 排除）

- `config.json`
  - `cookie`：学习通登录态，明文只存本机
  - `courses`：`id` / `name` / `url` / `enabled` / `created`
  - `schedule`：`enabled` / `interval_min`
  - `behavior`：`auto_next` / `poll_sec`（连播复查间隔，10~600 秒）/ `notify_tray`
- `state.db`
  - `nodes`：任务点（`done` / `pend` / `missing` / `order_no` / `done_at`，按 `course_id + title` 唯一）
  - `events`：事件记录
  - `kv`：连播会话快照（重启后可恢复上次排队位置）
- `logs/`：轮转日志
- 配置未知字段会被忽略；损坏时另存 `.bad` 回退空配置；保存为原子写

## 本地面板接口（`/api/*`，同源校验）

- GET：`overview`、`nodes?filter=all|pending|done|missing&course=`、`courses`、`records`、`settings`、`scan/status`、`session`、`ping`
- POST：`scan`、`open`、`session/{start,next,stop}`、`courses/{add,remove,enable}`、`settings`

## 行为与边界

- **失效节点**：只有整页解析成功才做对账——本次没出现的任务点标为 `missing`，移出待看队列与课程计数，面板「已失效」筛选里可以查看；重新出现会自动恢复；抓取失败 / 登录过期不会误标
- **连播会话**：写入 `state.db`，重启可恢复；重复点「开始连播」是幂等的，不会重复开浏览器；当前章节从页面消失会自动跳过
- **失败退避**：同一门课连续抓取失败 3 次后冷却 300 秒再试；调度按连播 `poll_sec` / 空闲 `interval_min` / 无任务时低频醒来，而不是固定 5 秒空转
- **打开章节**：用系统默认浏览器打开 `http(s)` 地址，不注入 Cookie，需要浏览器本身已登录学习通；非 `http(s)` 地址会被拒绝
- **解析边界**：章节页解析基于学习通 mooc2 / 旧版页面结构，改版后可能失效；只判断「已完成 / 待完成 / 剩余任务点数」，不读取精确播放秒数
- `notify_tray` 字段保留，托盘通知始终开启

## 测试与打包

```bat
python -m pytest tests -q                               :: pytest
powershell -ExecutionPolicy Bypass -File ..\ops\build.ps1 -Tool shishua   :: 产出 dist_release\shishua-<版本>-win64.zip
```

打包脚本会自检 `_internal/web/index.html` 存在、移除产物内 `data/`；手动参数见根目录 [README](../README.md#视刷守护桌面程序)。
