# 课资守护 · CourseGuard

监控课程群文件、教务 / 公告页、学习通任务点与网盘同步目录，自动去重归档到课资库，并记录提醒与事件。**所有数据留在本机，不登录、不上传。**

## 运行

```bat
cd 课资守护
python main.py            :: 本地面板 http://127.0.0.1:8788/，窗口 + 系统托盘
python -m app.webapi      :: 只跑本地面板
run_web.bat               :: 同上（Windows 快捷方式）
```

首次启动会自动生成示例配置；在「课程名单」「监控源」里添加课程与来源后点「立即扫描」。

## 数据目录（`data/`，已被 `.gitignore` 排除）

- `config.json`
  - `library` 课资库根目录；`semester` 学期子目录
  - `courses`：`name` / `enabled` / `keywords` / `teacher`
  - `sources`：`id` / `kind`（`folder` | `web` | `chaoxing`）/ `course` / `label` / `path` / `url` / `enabled` / `keywords` / `cookie`（仅 chaoxing，明文只存本机）/ `watch_courses`（学习通白名单，空=全部）/ `created`
  - `schedule`：`enabled` / `interval_min` / `max_depth` / `check_web` / `skip_temp`
  - `behavior`：`copy_mode`（`copy` | `move`，默认 copy）/ `rename_with_date` / `notify_tray` / `quiet_hours`
  - `debug_save_html`：调试开关，为 true 时把抓到的原始页面存到 `data/debug/`
- `state.db`：`files`（已归档记录，`sha` 唯一）/ `seen_paths`（处理过的源路径，避免重复算哈希）/ `notices` / `events` / `tasks`（任务点，含剩余数 `pend`）
- `logs/`：轮转运行日志
- 配置保存为原子写；配置损坏会另存 `.bad` 并回退示例配置

## 本地面板接口（`/api/*`，同源校验）

- GET：`ping`、`overview`、`courses`、`sources`、`records`、`tasks`、`settings`、`scan/status`
- POST：`settings`、`courses/{add,remove,enable}`、`sources/{add,remove,enable}`、`notices/ack`、`scan`、`open`

## 行为与边界

- 默认只复制归档、不改动源文件（只有把 `copy_mode` 改成 `move` 才会移动）；同一个 `sha` 只归档一份，重复文件只记一次事件并记住路径
- 网页源 / 学习通只支持 `http://`、`https://`；任务点靠页面正则解析，学习通改版可能失效（可开 `debug_save_html` 抓原始页面适配）
- 已从页面上撤下的任务点暂不自动清理；`notify_tray` / `quiet_hours` 字段保留，托盘通知始终开启
- 面板只监听 `127.0.0.1:8788`，仅接受本面板同源请求，拒绝跨站 `POST`

## 测试与打包

```bat
python -m pytest tests -q                               :: pytest
powershell -ExecutionPolicy Bypass -File ..\ops\build.ps1 -Tool kezi   :: 产出 dist_release\kezi-<版本>-win64.zip
```

打包脚本会自检 `_internal/web/index.html` 存在、移除产物内的 `data/`；手动 PyInstaller 参数见根目录 [README](../README.md#课资守护桌面程序)。升级时不要覆盖 `data/`。
