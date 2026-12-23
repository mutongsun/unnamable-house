"""网页监控：教务公告页 + 学习通任务点。

只用标准库做只读请求：不登录、不提交、不碰验证码；学习通这类需要登录态的页面，
由用户自己把浏览器里的 Cookie 粘进来（只存本机），工具只按这份 Cookie 读列表。
"""

from __future__ import annotations

import os
import re
import time
import urllib.request
from html import unescape
from typing import Dict, List, Tuple
from urllib.parse import parse_qs, urljoin, urlsplit

from . import classify as cls
from .config import DATA_DIR, Config, Source

DEBUG_DIR = os.path.join(DATA_DIR, "debug")
DEBUG_KEEP = 60  # 只留最近 60 份，避免越攒越多

DEFAULT_KEYWORDS = ["考试", "通知", "调课", "补考", "重修", "作业", "提交", "截止", "安排", "成绩", "答辩"]
CHAOXING_KEYWORDS = ["任务点", "章节", "测验", "作业", "讨论", "阅读", "视频", "考试", "预习", "签到"]
UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) CourseGuard/1.0"

_A_RE = re.compile(r'<a\b[^>]*?href\s*=\s*["\']([^"\']+)["\'][^>]*>(.*?)</a>', re.S | re.I)
_TAG_RE = re.compile(r"<[^>]+>")
_WS_RE = re.compile(r"\s+")
_DATE_RE = re.compile(r"(20\d{2})[-/年.](\d{1,2})[-/月.](\d{1,2})")

# 超星课程目录里的节点名，常见写法都在这里
_ITEM_RE = re.compile(
    r'<[^>]+class="[^"]*(?:catalog_name|catalogName|chapter_title|chapterTitle|task_title|taskTitle)[^"]*"[^>]*>(.*?)</',
    re.S | re.I,
)
_LI_RE = re.compile(r"(<li\b[^>]*>.*?</li>)", re.S | re.I)

# 新版 mooc2-ans 目录：每个任务点是一个 <div class="chapter_item" id="cur123"> 块
_CUR_ITEM_RE = re.compile(
    r'<div[^>]*class="[^"]*chapter_item[^"]*"[^>]*\bid=["\']cur\d+["\']', re.S | re.I
)
_TITLE_ATTR_RE = re.compile(r'\btitle="([^"]*)"', re.I)
_SBAR_RE = re.compile(r'class="catalog_sbar"[^>]*>([^<]*)<', re.I)
_TIP_RE = re.compile(r'class="bntHoverTips"[^>]*>([^<]*)<', re.I)
_POINTS_RE = re.compile(r'class="catalog_points_yi"[^>]*>(\d+)<', re.I)
_PEND_RE = re.compile(r"(\d+)\s*个待完成")


def _clean(fragment: str) -> str:
    text = _TAG_RE.sub(" ", fragment or "")
    text = unescape(text)
    return _WS_RE.sub(" ", text).strip()


def _date_of(text: str) -> str:
    m = _DATE_RE.search(text or "")
    if not m:
        return ""
    return "%s-%02d-%02d" % (m.group(1), int(m.group(2)), int(m.group(3)))


def is_http_url(url: str) -> bool:
    """只允许 http/https 远程地址，挡掉 file:// 等本地协议。"""
    try:
        parts = urlsplit(url or "")
    except ValueError:
        return False
    return parts.scheme.lower() in ("http", "https") and bool(parts.netloc)


def http_get(url: str, timeout: int = 12, cookie: str = "") -> str:
    if not is_http_url(url):
        raise ValueError("只支持 http/https 地址：%s" % (url or "（空）"))
    headers = {"User-Agent": UA, "Accept-Language": "zh-CN,zh;q=0.9"}
    if cookie:
        headers["Cookie"] = cookie
    req = urllib.request.Request(url, headers=headers)
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        raw = resp.read()
        charset = resp.headers.get_content_charset() or "utf-8"
    try:
        return raw.decode(charset, "replace")
    except LookupError:
        return raw.decode("utf-8", "replace")


def _save_debug(cfg: Config, source: Source, html: str, log) -> None:
    """调试开关打开时把原始 HTML 存到 data/debug/，用来对着真实页面调解析规则。"""
    if not getattr(cfg, "debug_save_html", False):
        return
    try:
        os.makedirs(DEBUG_DIR, exist_ok=True)
        stamp = time.strftime("%Y%m%d-%H%M%S")
        kind = "chaoxing" if source.kind == "chaoxing" else "web"
        name = "%s_%s_%s.html" % (stamp, source.id or "src", kind)
        with open(os.path.join(DEBUG_DIR, name), "w", encoding="utf-8") as f:
            f.write(html or "")
        files = [
            os.path.join(DEBUG_DIR, f)
            for f in os.listdir(DEBUG_DIR) if f.endswith(".html")
        ]
        files.sort(key=os.path.getmtime)
        for old in files[:-DEBUG_KEEP]:
            os.remove(old)
        log.info("已保存原始页面：data/debug/%s" % name)
    except OSError as exc:
        log.warn("保存原始页面失败：%s" % exc)


def parse_links(html: str, base_url: str) -> List[Tuple[str, str]]:
    out: List[Tuple[str, str]] = []
    seen = set()
    for href, inner in _A_RE.findall(html or ""):
        href = (href or "").strip()
        if not href or href.startswith(("#", "javascript:", "mailto:", "tel:")):
            continue
        text = _clean(inner)
        if len(text) < 4:
            continue
        url = urljoin(base_url, href)
        if url in seen:
            continue
        seen.add(url)
        out.append((url, text))
    return out


# ---------------- 教务 / 公告页 ----------------


def fetch_source(cfg: Config, store, source: Source, log) -> int:
    if not source.url:
        return 0
    html = http_get(source.url, cookie=source.cookie)
    _save_debug(cfg, source, html, log)
    keywords = source.keywords or DEFAULT_KEYWORDS
    added = 0
    for url, text in parse_links(html, source.url):
        if not any(k in text for k in keywords):
            continue
        course = source.course or cfg.guess_course(text)
        published = _date_of(text)
        if store.add_notice(url, text, course, source.id, published):
            added += 1
            kind = "考试通知" if cls.is_notice(cls.classify(text)) else "通知"
            store.add_event(
                "新通知", name=text, course=course, kind=kind,
                note="来自 %s" % (source.label or source.url), source_id=source.id,
            )
    if added:
        log.info("公告页新增 %d 条：%s" % (added, source.label or source.url))
    return added


# ---------------- 学习通任务点 ----------------


def normalize_chaoxing_url(url: str) -> str:
    """把课程首页（mycourse/stu）换成章节列表页：只有 studentcourse 页面能直接读到任务点。

    用户从浏览器复制来的多半是课程首页地址，这里换成同一门课的章节页，
    省得每次手动找地址；已在章节页的就原样返回。
    """
    if "mycourse/stu" not in url:
        return url
    parts = urlsplit(url)
    query = parse_qs(parts.query)
    course = (query.get("courseid") or query.get("courseId") or [""])[0]
    clazz = (query.get("clazzid") or query.get("clazzId") or [""])[0]
    if not (course and clazz):
        return url
    fixed = "https://mooc2-ans.chaoxing.com/mooc2-ans/mycourse/studentcourse?courseid=%s&clazzid=%s" % (
        course, clazz,
    )
    cpi = (query.get("cpi") or [""])[0]
    if cpi:
        fixed += "&cpi=%s" % cpi
    return fixed


def _chaoxing_items_mooc2(html: str) -> List[Tuple[str, bool, int]]:
    """新版超星目录：按 chapter_item 块切分，读标题、完成状态和剩余任务点数。

    完成状态有两种写法：
      1. 已完成：catalog_state icon_yiwanc + 提示「已完成」（没有 catalog_points_yi）；
      2. 未完成：catalog_jindu catalog_tishi120 + catalog_points_yi 计数 + 提示「N个待完成任务点」。
    没有任何状态标记的块（章节容器、未开放的节点）不计入任务点。
    返回 (标题, 是否已完成, 还剩几个待完成任务点)；页面没给数字时按 0 记。
    """
    starts = [m.start() for m in _CUR_ITEM_RE.finditer(html)]
    out: List[Tuple[str, bool, int]] = []
    for i, start in enumerate(starts):
        end = starts[i + 1] if i + 1 < len(starts) else len(html)
        seg = html[start:end]
        head = seg[:1200]
        tip_match = _TIP_RE.search(seg)
        tip = _clean(tip_match.group(1)) if tip_match else ""
        name_match = _TITLE_ATTR_RE.search(head)
        name = _clean(name_match.group(1)) if name_match else ""
        if len(name) < 2:
            link = re.search(r'class="clicktitle"[^>]*>(.*?)</a>', seg, re.S | re.I)
            name = _SBAR_RE.sub(" ", _clean(link.group(1))) if link else ""
        if len(name) < 2:
            continue
        sbar = _SBAR_RE.search(seg)
        num = _clean(sbar.group(1)) if sbar else ""
        title = ("%s %s" % (num, name)).strip() if num and not name.startswith(num) else name

        pend_match = _PEND_RE.search(tip)
        pend = int(pend_match.group(1)) if pend_match else 0
        if "已完成" in tip or "icon_yiwanc" in head:
            done = True
        elif "待完成" in tip or _POINTS_RE.search(seg):
            done = False
        else:
            continue  # 没有状态信息的节点不是任务点
        out.append((title, done, 0 if done else pend))
    return out


def parse_chaoxing(html: str, base_url: str) -> List[Dict[str, object]]:
    """解析学习通课程目录 / 任务点列表。

    四层兜底：
      1. 新版 mooc2-ans 目录：chapter_item 块 + catalog_sbar 编号 + 完成状态提示；
      2. 旧版按 <li> 块切分，块里带 catalog_name / chapter_title 的就是任务点，
         同一个块里写着「已完成」且没有「未完成」的算完成；
      3. 没有 <li> 结构时，按节点前后一小段文字判断完成状态；
      4. 再不行就退回页面链接，按任务点关键词过滤。
    """
    html = html or ""
    items: List[Dict[str, object]] = []
    seen = set()

    def add(title: str, done: bool, pend: int = 0, url: str = base_url) -> None:
        title = (title or "").strip()
        if len(title) < 2 or title in seen:
            return
        seen.add(title)
        items.append({"title": title, "url": url, "done": done, "pend": pend})

    # 1) 新版目录
    for title, done, pend in _chaoxing_items_mooc2(html):
        add(title, done, pend)

    # 2) <li> 块（旧版页面 / 单元测验样例）
    if not items:
        for block in _LI_RE.findall(html):
            m = _ITEM_RE.search(block)
            if not m:
                continue
            done = ("已完成" in block) and ("未完成" not in block)
            add(_clean(m.group(1)), done)

    # 3) 无 li 结构：看节点附近
    if not items:
        for m in _ITEM_RE.finditer(html):
            ctx = html[max(0, m.start() - 100): m.end() + 160]
            done = ("已完成" in ctx) and ("未完成" not in ctx)
            add(_clean(m.group(1)), done)

    # 4) 链接兜底
    if not items:
        for url, text in parse_links(html, base_url):
            if any(k in text for k in CHAOXING_KEYWORDS):
                add(text, ("已完成" in text) and ("未完成" not in text), url=url)

    return items


def fetch_chaoxing(cfg: Config, store, source: Source, log) -> Dict[str, int]:
    """检查学习通任务点，只对「变化」做提醒。

    返回 {"notices", "new", "done", "reopen", "progress", "total"}：
      new      新出现的任务点（第一次接入时静默入库，不打扰）
      done     未完成 → 已完成
      reopen   已完成 → 未完成（补交、重开）
      progress 还没做完，但剩下的任务点变少了（部分完成）
    """
    result = {"notices": 0, "new": 0, "done": 0, "reopen": 0, "progress": 0, "total": 0, "filtered": 0}
    if not source.url:
        return result

    url = normalize_chaoxing_url(source.url)
    html = http_get(url, cookie=source.cookie)
    _save_debug(cfg, source, html, log)
    head = html[:4000]
    if ("无效的参数" in head) or ("无效参数" in head):
        log.warn("学习通地址不对：要课程「章节」页的地址（…/mycourse/studentcourse?courseid=…&clazzid=…），课程首页请点左侧「章节」再复制")
    elif ("catalog_name" not in html) and ("任务点" not in html) and (
        "请登录" in head or "用户登录" in head or "登录" in head[:1200]
    ):
        log.warn("学习通页面像是登录页，去「监控源」里给它补一段 Cookie 再试")

    items = parse_chaoxing(html, url)
    if not items:
        return result

    first_time = not store.has_tasks(source.id)
    watch = [c.strip() for c in (source.watch_courses or []) if c and c.strip()]

    for item in items:
        title = str(item["title"])
        url = str(item["url"])
        done = bool(item["done"])
        pend = int(item.get("pend") or 0)
        course = source.course or cfg.guess_course(title)

        # 白名单：只关心名单里的课程，其它直接跳过（不入库也不提醒）
        if watch and course not in watch:
            result["filtered"] += 1
            continue

        change = store.upsert_task(source.id, course, title, url, done, pend)
        result["total"] += 1

        if change == "new":
            result["new"] += 1
            # 第一次接入先安静入库；新出现但已经完成的也不打扰
            if first_time or done:
                continue
            if store.add_notice("%s#%s" % (url, title), title, course, source.id, ""):
                result["notices"] += 1
                store.add_event(
                    "新任务点", name=title, course=course, kind="任务点",
                    note="来自 %s，还没完成" % (source.label or "学习通"), source_id=source.id,
                )
        elif change == "done":
            result["done"] += 1
            store.add_event(
                "任务点已完成", name=title, course=course, kind="任务点",
                note="来自 %s" % (source.label or "学习通"), source_id=source.id,
            )
        elif change == "reopen":
            result["reopen"] += 1
            if store.add_notice("%s#%s" % (url, title), title, course, source.id, ""):
                result["notices"] += 1
            store.add_event(
                "任务点重新打开", name=title, course=course, kind="任务点",
                note="之前是已完成，现在又变成未完成（可能要补交）", source_id=source.id,
            )
        elif change == "progress":
            result["progress"] += 1
            note = ("还剩 %d 个待完成任务点" % pend) if pend else "已接近完成"
            store.add_event(
                "任务点有进展", name=title, course=course, kind="任务点",
                note=note, source_id=source.id,
            )

    if first_time:
        note = "首次记录 %d 个任务点，之后只提醒新增、完成、部分完成和重开" % result["total"]
        if watch:
            note += "（白名单：%s）" % "、".join(watch)
        store.add_event("学习通接入", note=note, source_id=source.id)
        log.info("学习通首次接入：记录 %d 个任务点（%s）" % (result["total"], source.label or source.url))
    elif result["new"] or result["done"] or result["reopen"] or result["progress"]:
        log.info(
            "学习通变化：新增 %d、完成 %d、有进展 %d、重开 %d（%s）"
            % (result["new"], result["done"], result["progress"], result["reopen"],
               source.label or source.url)
        )
    elif result["filtered"]:
        log.info("学习通：%d 个任务点在白名单外，已跳过（%s）" % (result["filtered"], source.label or source.url))
    return result
