"""学习通章节页读取与解析（只读）。

只用标准库发 GET：不登录、不提交表单、不碰验证码；登录态靠用户自己在
面板里粘贴一段 Cookie（只存本机 data/config.json）。解析结果只用来告诉
你「哪些任务点还没完成、对应章节页地址是什么」。
"""

from __future__ import annotations

import re
import urllib.request
from html import unescape
from typing import Any, Dict, List, Tuple
from urllib.parse import parse_qs, urljoin, urlsplit

UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) VideoGuard/1.0"

_TAG_RE = re.compile(r"<[^>]+>")
_WS_RE = re.compile(r"\s+")
_CUR_ITEM_RE = re.compile(
    r'<div[^>]*class="[^"]*chapter_item[^"]*"[^>]*\bid=["\']cur\d+["\']', re.S | re.I
)
_OPEN_TAG_RE = re.compile(r"<div[^>]*>", re.I)
_TITLE_ATTR_RE = re.compile(r'\btitle="([^"]*)"', re.I)
_ID_ATTR_RE = re.compile(r'\bid=["\']cur(\d+)["\']', re.I)
_ONCLICK_RE = re.compile(r"toOld\(\s*'([^']*)'\s*,\s*'([^']*)'\s*,\s*'([^']*)'")
_HREF_RE = re.compile(r'href=["\']([^"\']+)["\']', re.I)
_SBAR_RE = re.compile(r'class="catalog_sbar"[^>]*>([^<]*)<', re.I)
_TIP_RE = re.compile(r'class="bntHoverTips"[^>]*>([^<]*)<', re.I)
_POINTS_RE = re.compile(r'class="catalog_points_yi"[^>]*>(\d+)<', re.I)
_PEND_RE = re.compile(r"(\d+)\s*个待完成")
_ITEM_RE = re.compile(
    r'<[^>]+class="[^"]*(?:catalog_name|catalogName|chapter_title|chapterTitle|task_title|taskTitle)[^"]*"[^>]*>(.*?)</',
    re.S | re.I,
)
_LI_RE = re.compile(r"(<li\b[^>]*>.*?</li>)", re.S | re.I)

STUDY_URL = (
    "https://mooc1.chaoxing.com/mycourse/studentstudy"
    "?chapterId={chapter}&courseId={course}&clazzid={clazz}"
)


def _clean(fragment: str) -> str:
    text = _TAG_RE.sub(" ", fragment or "")
    text = unescape(text)
    return _WS_RE.sub(" ", text).strip()


def is_http_url(url: str) -> bool:
    """只允许 http/https 远程地址，挡掉 file:// 等本地协议。"""
    try:
        parts = urlsplit(url or "")
    except ValueError:
        return False
    return parts.scheme.lower() in ("http", "https") and bool(parts.netloc)


def http_get(url: str, timeout: int = 15, cookie: str = "") -> str:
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


def normalize_url(url: str) -> str:
    """把课程首页（mycourse/stu）换成章节页（studentcourse），已在章节页的原样返回。"""
    url = (url or "").strip().strip('"').strip("'")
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


def looks_like_login(html: str) -> bool:
    head = (html or "")[:3000]
    if "chapter_item" in head or "catalog_name" in head:
        return False
    return any(k in head for k in ("请登录", "用户登录", "passport2/", "login?refer", "扫码登录"))


def _query_ids(page_url: str) -> Tuple[str, str]:
    query = parse_qs(urlsplit(page_url).query)
    course = (query.get("courseid") or query.get("courseId") or [""])[0]
    clazz = (query.get("clazzid") or query.get("clazzId") or [""])[0]
    return course, clazz


def _chapter_link(seg: str, page_url: str, chapter_id: str,
                  course_id: str, clazz_id: str) -> str:
    """优先取页面里真实 href；没有就用 toOld / 地址栏里的 id 拼标准章节播放页。"""
    for href in _HREF_RE.findall(seg):
        href = href.strip()
        if not href or href.lower().startswith(("javascript", "#", "void")):
            continue
        if "studentstudy" in href or "knowledge/cards" in href or "chapterId" in href:
            return urljoin(page_url, href)
    if chapter_id and course_id and clazz_id:
        return STUDY_URL.format(chapter=chapter_id, course=course_id, clazz=clazz_id)
    return page_url


def _mooc2_items(html: str, page_url: str) -> List[Dict[str, Any]]:
    """新版 mooc2-ans 章节页：按 chapter_item 块切分，读标题、完成状态和章节链接。"""
    starts = [m.start() for m in _CUR_ITEM_RE.finditer(html)]
    page_course, page_clazz = _query_ids(page_url)
    out: List[Dict[str, Any]] = []
    for i, start in enumerate(starts):
        end = starts[i + 1] if i + 1 < len(starts) else len(html)
        seg = html[start:end]
        open_tag = _OPEN_TAG_RE.match(seg)
        attrs = open_tag.group(0) if open_tag else seg[:1200]

        title_m = _TITLE_ATTR_RE.search(attrs)
        name = _clean(title_m.group(1)) if title_m else ""
        if len(name) < 2:
            link = re.search(r'class="clicktitle"[^>]*>(.*?)</a>', seg, re.S | re.I)
            name = _SBAR_RE.sub(" ", _clean(link.group(1))) if link else ""
        if len(name) < 2:
            continue

        sbar = _SBAR_RE.search(seg)
        num = _clean(sbar.group(1)) if sbar else ""
        title = ("%s %s" % (num, name)).strip() if num and not name.startswith(num) else name

        tip_m = _TIP_RE.search(seg)
        tip = _clean(tip_m.group(1)) if tip_m else ""
        pend_m = _PEND_RE.search(tip)
        pend = int(pend_m.group(1)) if pend_m else 0
        if "已完成" in tip or "icon_yiwanc" in seg[:1200]:
            done = True
        elif "待完成" in tip or _POINTS_RE.search(seg):
            done = False
        else:
            continue  # 没有状态标记的节点（章节容器、未开放节点）不算任务点

        id_m = _ID_ATTR_RE.search(attrs)
        chapter_id = id_m.group(1) if id_m else ""
        course_id, clazz_id = page_course, page_clazz
        on_m = _ONCLICK_RE.search(attrs) or _ONCLICK_RE.search(seg[:1200])
        if on_m:
            course_id = course_id or on_m.group(1)
            chapter_id = chapter_id or on_m.group(2)
            clazz_id = clazz_id or on_m.group(3)

        url = _chapter_link(seg, page_url, chapter_id, course_id, clazz_id)
        out.append({
            "title": title, "done": done, "pend": 0 if done else pend,
            "url": url, "chapterId": chapter_id,
        })
    return out


def _legacy_items(html: str, page_url: str) -> List[Dict[str, Any]]:
    """旧版目录 / 未开放节点的兜底：<li> 块里带 catalog_name 的算任务点，链接退回章节页本身。"""
    out: List[Dict[str, Any]] = []
    for block in _LI_RE.findall(html or ""):
        m = _ITEM_RE.search(block)
        if not m:
            continue
        done = ("已完成" in block) and ("未完成" not in block)
        out.append({"title": _clean(m.group(1)), "done": done, "pend": 0,
                    "url": page_url, "chapterId": ""})
    return out


def parse_chapters(html: str, page_url: str) -> List[Dict[str, Any]]:
    """解析学习通章节页，返回任务点列表：标题、是否完成、待完成数、章节页地址。"""
    html = html or ""
    items = _mooc2_items(html, page_url)
    source = items or _legacy_items(html, page_url)

    # 去重（同一标题只留第一条）
    seen = set()
    out: List[Dict[str, Any]] = []
    for it in source:
        title = (it.get("title") or "").strip()
        if len(title) < 2 or title in seen:
            continue
        seen.add(title)
        it["title"] = title
        out.append(it)
    return out


def fetch_chapters(course, cookie: str = "", timeout: int = 15) -> Dict[str, Any]:
    """读取一门课的章节页并解析；返回 {ok, items, error}。"""
    url = normalize_url(getattr(course, "url", ""))
    if not url:
        return {"ok": False, "items": [], "error": "还没有填课程章节页地址"}
    try:
        html = http_get(url, timeout=timeout, cookie=cookie)
    except Exception as exc:  # noqa: BLE001 网络错误统一转成可读提示
        return {"ok": False, "items": [], "error": "打不开页面：%s" % exc}
    if looks_like_login(html):
        if not cookie:
            return {"ok": False, "items": [], "error": "页面像是登录页：先在「设置与说明」里粘贴学习通 Cookie"}
        return {"ok": False, "items": [], "error": "Cookie 可能过期了：重新从浏览器复制一段再粘一次"}
    if "无效的参数" in html[:4000] or "无效参数" in html[:4000]:
        return {"ok": False, "items": [], "error": "地址不对：要课程「章节」页地址（…/mycourse/studentcourse?courseid=…&clazzid=…）"}
    items = parse_chapters(html, url)
    if not items:
        return {"ok": False, "items": [], "error": "页面里没读到任务点，可能不是章节页或页面改版了"}
    return {"ok": True, "items": items, "error": ""}
