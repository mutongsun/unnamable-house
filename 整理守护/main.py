#!/usr/bin/env python
"""整理守护 · 命令行入口（五个子命令对应五个小守护）。

用法：
  python main.py precheck  <提交目录> [--as 学号_姓名_实验X] [--require 规则] [--max-mb 50] [--max-pages 30] [--out 输出目录]
  python main.py slim      <项目目录> -o dist.zip [--keep-git] [--max-mb 上限] [--manifest 清单.md]
  python main.py materials <实验输出目录> --dest 报告素材 [--experiment 实验X] [--move] [--watch] [--interval 30]
  python main.py shots     <截图目录> --dest 复习归档 [--courses "高数,线代,数据结构"] [--move] [--no-pdf] [--watch]
  python main.py downloads <下载目录> --dest 归位根目录 [--courses "高数,线代"] [--min-age 600] [--watch]
"""

from __future__ import annotations

import argparse
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from app import downloads, materials, shots, slim  # noqa: E402
from app import precheck as precheck_mod  # noqa: E402
from app import utils, version  # noqa: E402


def _split_list(text: str):
    return [x.strip() for x in (text or "").replace("，", ",").split(",") if x.strip()]


def cmd_precheck(args) -> int:
    res = precheck_mod.precheck(
        args.dir, as_name=args.as_name, require=args.require, max_mb=args.max_mb,
        max_pages=args.max_pages, out_dir=args.out, make_zip=not args.no_zip,
    )
    mark = {"pass": "通过", "warn": "提示", "fail": "失败"}
    print("\n=== 提交包预检 · %s ===" % (res.get("target_name") or args.dir))
    for c in res.get("checks", []):
        print(" %s %s — %s" % (mark.get(c["level"], "-"), c["name"], c["detail"]))
    if res.get("zip_path"):
        print("规范 ZIP：%s" % res["zip_path"])
    elif res.get("zip_error"):
        print("未生成 ZIP：%s" % res["zip_error"])
    if res.get("report_path"):
        print("预检报告：%s" % res["report_path"])
    print("结论：%s" % ("通过" if res.get("ok") else "未通过"))
    return 0 if res.get("ok") else 1


def cmd_slim(args) -> int:
    manifest = args.manifest or os.path.join(os.path.dirname(os.path.abspath(args.out_zip)), "打包减重清单.md")
    res = slim.build_slim(args.dir, args.out_zip, keep_git=args.keep_git, max_mb=args.max_mb, manifest_path=manifest)
    if not res.get("ok"):
        print("打包减重失败：%s" % res.get("message"))
        return 1
    print("\n=== 打包减重完成 ===")
    print("输出 ZIP：%s（%s）" % (res["zip_path"], utils.human_size(res["zip_size"])))
    print("原始 %s → 保留 %s（%d 个文件），排除 %s（%d 项），省下 %.1f%%" % (
        utils.human_size(res["original_size"]), utils.human_size(res["kept_size"]), res["kept_files"],
        utils.human_size(res["excluded_size"]), len(res["excluded"]), res["saved_pct"]))
    for e in sorted(res["excluded"], key=lambda x: -x["size"])[:8]:
        print("  - 已排除 %s（%s）" % (e["path"], utils.human_size(e["size"])))
    print("体积清单：%s" % res["manifest_path"])
    return 0


def cmd_materials(args) -> int:
    def once():
        res = materials.archive_materials(args.src, args.dest, experiment=args.experiment, move=args.move)
        if not res.get("ok"):
            print("素材归档失败：%s" % res.get("message"))
            return 1
        by = "、".join("%s %d 个" % (k, v) for k, v in sorted(res["by_exp"].items())) or "无新增"
        print("[%s] 实验素材归档：新收 %d 个，跳过 %d 个（%s）｜清单：%s" % (
            time.strftime("%H:%M:%S"), res["archived"], res["skipped"], by, res["manifest"]))
        return 0
    return _loop(args, once)


def cmd_shots(args) -> int:
    def once():
        res = shots.archive_shots(args.src, args.dest, courses=_split_list(args.courses), move=args.move, want_pdf=not args.no_pdf)
        if not res.get("ok"):
            print("截图归档失败：%s" % res.get("message"))
            return 1
        by = "、".join("%s %d 张" % (k, v) for k, v in sorted(res["by_course"].items())) or "无新增"
        print("[%s] 截图归档：新归 %d 张，跳过 %d 张（%s）；复习 PDF %d 份%s" % (
            time.strftime("%H:%M:%S"), res["archived"], res["skipped"], by, len(res["pdfs"]),
            ("；" + res["pdf_error"]) if res.get("pdf_error") else ""))
        for p in res["pdfs"]:
            print("  PDF：%s（%d 页）" % (p["path"], p["pages"]))
        return 0
    return _loop(args, once)


def cmd_downloads(args) -> int:
    def once():
        res = downloads.tidy_downloads(args.src, args.dest, courses=_split_list(args.courses), min_age_sec=args.min_age)
        if not res.get("ok"):
            print("下载归位失败：%s" % res.get("message"))
            return 1
        by = "、".join("%s %d 个" % (k, v) for k, v in sorted(res["by_cat"].items())) or "无新增"
        print("[%s] 下载归位：新复制 %d 个，已存在跳过 %d 个，未处理 %d 个（%s）｜今日清单：%s" % (
            time.strftime("%H:%M:%S"), res["copied"], res["skipped"], res["ignored"], by, res["today_list"]))
        return 0
    return _loop(args, once)


def _loop(args, once) -> int:
    if not getattr(args, "watch", False):
        return once()
    print("监听中：每 %d 秒检查一次，Ctrl+C 退出。" % max(2, args.interval))
    code = 0
    try:
        while True:
            code = once()
            time.sleep(max(2, args.interval))
    except KeyboardInterrupt:
        print("已停止监听。")
    return code


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="整理守护", description="提交预检 / 打包减重 / 素材归档 / 截图归档 / 下载归位，一个命令行的五个小守护")
    p.add_argument("--version", action="version", version="%s %s" % (version.APP_NAME, version.VERSION))
    sub = p.add_subparsers(dest="cmd", required=True)

    sp = sub.add_parser("precheck", help="提交包预检守护：查命名/必含文件/大小/页数，生成报告并打规范 ZIP")
    sp.add_argument("dir", help="要提交的作业文件夹")
    sp.add_argument("--as", dest="as_name", default="", help="规范名：学号_姓名_实验X（目录名不规范时用它指定）")
    sp.add_argument("--require", default=precheck_mod.DEFAULT_REQUIRE, help="必含文件规则，例如 \"报告=*报告*.docx|*报告*.pdf;源码=*.py\"，空串=不检查")
    sp.add_argument("--max-mb", type=float, default=50.0, help="体积上限 MB，默认 50；0=不限")
    sp.add_argument("--max-pages", type=int, default=30, help="文档页数上限，默认 30；0=不限")
    sp.add_argument("--out", default="", help="报告和 ZIP 的输出目录，默认在作业文件夹旁边建「预检输出」")
    sp.add_argument("--no-zip", action="store_true", help="只出报告，不打 ZIP")
    sp.set_defaults(func=cmd_precheck)

    ss = sub.add_parser("slim", help="打包减重守护：排除 node_modules/.venv/build 等缓存再打包，输出目录树与体积清单")
    ss.add_argument("dir", help="项目目录")
    ss.add_argument("-o", "--out-zip", required=True, help="输出 ZIP 路径")
    ss.add_argument("--keep-git", action="store_true", help="保留 .git 目录（默认排除）")
    ss.add_argument("--max-mb", type=float, default=0, help="减重后体积上限 MB，0=不限")
    ss.add_argument("--manifest", default="", help="体积清单保存路径，默认在 ZIP 旁边")
    ss.set_defaults(func=cmd_slim)

    sm = sub.add_parser("materials", help="实验报告素材归档守护：按实验名/日期收进报告素材并生成清单")
    sm.add_argument("src", help="实验输出目录（桌面、导出目录等）")
    sm.add_argument("--dest", required=True, help="报告素材库目录")
    sm.add_argument("--experiment", default="", help="强制指定实验名（默认从文件名识别 实验X / LabX）")
    sm.add_argument("--move", action="store_true", help="归档后移动源文件（默认只复制）")
    sm.add_argument("--watch", action="store_true", help="持续监听，有新输出就归档")
    sm.add_argument("--interval", type=int, default=30, help="监听间隔秒数，默认 30")
    sm.set_defaults(func=cmd_materials)

    sh = sub.add_parser("shots", help="截图/板书归档守护：按日期+课程重命名归档，并生成每门课的复习 PDF")
    sh.add_argument("src", help="截图/相册目录")
    sh.add_argument("--dest", required=True, help="归档根目录")
    sh.add_argument("--courses", default="", help="课程关键词，用逗号分隔，例如 高等数学,线性代数,数据结构")
    sh.add_argument("--move", action="store_true", help="归档后移动源文件（默认只复制）")
    sh.add_argument("--no-pdf", action="store_true", help="只归档，不合成复习 PDF")
    sh.add_argument("--watch", action="store_true", help="持续监听截图目录")
    sh.add_argument("--interval", type=int, default=30, help="监听间隔秒数，默认 30")
    sh.set_defaults(func=cmd_shots)

    sd = sub.add_parser("downloads", help="下载目录自动归位守护：按课程关键词和扩展名复制到课资库/项目目录，不改原文件")
    sd.add_argument("src", help="下载目录")
    sd.add_argument("--dest", required=True, help="归位根目录（里面会分出 课资库/<课程> / 课程资料 / 项目源码 / 安装包 / 图片素材）")
    sd.add_argument("--courses", default="", help="课程关键词，用逗号分隔；文件名含关键词的文档会进 课资库/<课程>/")
    sd.add_argument("--min-age", type=float, default=0, help="只处理修改时间早于 N 秒的文件（避免抓正在下载的），默认 0")
    sd.add_argument("--watch", action="store_true", help="持续监听下载目录")
    sd.add_argument("--interval", type=int, default=30, help="监听间隔秒数，默认 30")
    sd.set_defaults(func=cmd_downloads)
    return p


def main(argv=None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
