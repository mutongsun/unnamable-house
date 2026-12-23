# 版本守护 · VersionGuard

只读索引监控文件夹，把同一份作业的多个版本自动归组、排 v1/v2/v3、对比差异、找回旧版（复制副本，不覆盖原文件）并提示重复副本。**不删除、不移动任何原始文件。**

## 运行

```bat
cd 版本守护
python main.py            :: 本地面板 http://127.0.0.1:8789/，窗口 + 系统托盘
python -m app.webapi      :: 只跑本地面板
run_web.bat
```

在「监控文件夹」填一个作业目录，首次扫描只登记；之后在「作业分组」里对比、恢复旧版或重命名分组。

## 数据目录（`data/`，已被 `.gitignore` 排除）

- `config.json`
  - `folders`：`id` / `path` / `label` / `enabled` / `created`
  - `group`：`name_sim`（默认 0.82）/ `text_sim`（0.55）/ `time_window_h`（72）/ `max_depth`（3）/ `max_text_mb`（8）
  - `schedule`：`enabled` / `interval_min`
  - `behavior`：`notify_tray` / `restore_tag`（恢复副本文件名标记，默认 `_恢复`）
- `state.db`：`groups` / `files`（路径唯一，记录 sha、SimHash、版本号、`dup_of`）/ `events`
- `logs/`：轮转日志
- 配置未知字段会被忽略；损坏时另存 `.bad` 回退示例配置；保存为原子写

## 本地面板接口（`/api/*`，同源校验）

- GET：`overview`、`groups?filter=all|today|dup`、`folders`、`records`、`settings`、`scan/status`、`diff?a=&b=`、`ping`
- POST：`scan`、`scan/folder`、`folders/{add,remove,enable,open}`、`open`、`restore`、`group/rename`、`settings`

## 归组与对比边界

- 三层归组：名字归一化相似 + SimHash 正文相似 + 修改时间窗口；版本词（最终/备份/final 等）会被削掉，但 **`实验1` / `实验2` 的编号保留**，不会混组
- 支持抽取正文：`.docx`（`w:t`）、`.pptx`（`a:t`）、纯文本/代码；PDF、老 `.doc/.ppt` 等暂时只能靠文件名与时间归组，diff 会明确提示抽不出正文
- 文件从文件夹删除或改名后，索引会在下一轮扫描清理（单轮被 `MAX_FILES` 截断时跳过清理，避免误删）；空分组一起解散
- 分组列表一次性聚合查询；`diff` 单边最多比对 4000 行，超出会标 `truncated`，避免超大文本卡住请求
- 恢复版本只生成带 `_恢复` 标记的副本，并把副本按最新时间排为新版本

## 测试与打包

```bat
python -m pytest tests -q                               :: pytest
powershell -ExecutionPolicy Bypass -File ..\ops\build.ps1 -Tool banben   :: 产出 dist_release\banben-<版本>-win64.zip
```

打包脚本会自检 `_internal/web/index.html` 存在、移除产物内 `data/`；手动参数见根目录 [README](../README.md#版本守护桌面程序)。
