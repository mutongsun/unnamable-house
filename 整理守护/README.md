# 整理守护 · TidyGuard

命令行五合一的小工具，面向交作业与复习资料整理，**默认只复制不删原文件**（只有显式 `--move` 才移动）：

| 子命令 | 作用 |
|---|---|
| `precheck` | 提交包预检（命名 / 必含文件 / 体积 / 页数 / 缓存目录）+ 预检报告 + 规范 ZIP |
| `slim` | 打包减重：排除依赖缓存 / 构建产物 / 日志再打 ZIP，输出体积清单与目录树 |
| `materials` | 实验素材归档：按「实验名 / 日期」收进报告素材库并生成素材清单 |
| `shots` | 截图 / 板书归档：按日期与课程重命名归档，给每门课合成复习 PDF |
| `downloads` | 下载目录归位：按课程关键词 / 扩展名复制到课资库并生成今日清单 |

## 用法

```bat
cd 整理守护
python main.py --help
python main.py precheck D:\作业\20231234_张三_实验1 --max-mb 50 --max-pages 30
python main.py slim D:\项目\课程设计 -o D:\课程设计_交.zip --keep-git
python main.py materials D:\桌面\实验输出 --dest D:\报告素材 --watch
python main.py shots D:\截图 --dest D:\复习归档 --courses "高等数学,线性代数"
python main.py downloads C:\Users\你\Downloads --dest D:\课资库 --courses "高等数学"
```

## 依赖

- 生成复习 PDF 依赖 **Pillow**；打包版已内置，源码运行需 `pip install pillow`
- 预检 PDF 页数优先用 **pypdf**（可选，`pip install pypdf`）；缺失或解析失败时用内置扫描（会解压 FlateDecode 对象流再数 `/Type /Page`）
- 其余仅依赖 Python 标准库，Python 3.12

## 行为与状态文件

- 状态文件都写在 `--dest` 根目录，带 `schema` 版本号、原子写（tmp + 替换），不会留下半个 JSON：
  - `.shots_state.json`：已归档截图 key（上限 2 万条）+ 每门课复习 PDF 的图片签名
  - `.materials_state.json`：已归档素材 key（`name|size|mtime|实验|日期`，上限 2 万条）
  - `.tidy_state.json`：当天已归位的清单（跨日自动重置）
- **页面 / 体积**：`precheck` 对 `.pdf/.docx/.pptx` 统计页数；算不出的文件会显式写「无法校验页数」，设了 `--max-pages` 时按未通过处理（`warn` 标记），不会悄悄当成 0 页；`.doc/.ppt` 不统计
- **shots**：只对图片集合有变化的课程重渲 PDF（按名称/大小/修改时间签名判断），未变化的自动复用；中文标题以 UTF-16BE 写入 PDF；PDF 逐页编码逐页写盘
- **materials**：重复素材按状态跳过；`--move` 遇到目标同名同大小但状态里没记录时会改名放入（`(2)`），不会把源文件留在原地；复制模式同名同大小按已归档跳过并在返回值 `skip_reasons` 中说明原因
- **downloads**：只处理下载目录**顶层文件**（不递归子目录）；课程匹配为子串匹配、区分大小写；`.download/.part/.crdownload/.tmp` 与 `~$` 临时文件会跳过
- **watch 模式**：`--watch` 每 `--interval` 秒（最小 2 秒）重新跑一轮，无去抖/文件系统事件

## 测试与打包

```bat
python -m pytest tests -q                               :: pytest（无 Pillow 时跳过截图/PDF 相关用例）
powershell -ExecutionPolicy Bypass -File ..\ops\build.ps1 -Tool zhengli   :: 产出 dist_release\zhengli-<版本>-win64.zip
```

打包为控制台程序（不依赖 Qt）；脚本会移除产物内 `data/` 并做体积 / 产物自检；手动参数见根目录 [README](../README.md#整理守护命令行)。
