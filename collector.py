#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""小豆邀请码采集器 —— 只抓「主项目没有的渠道」。

设计原则
--------
1. 主项目（xiaodou-invite-codes）已有的渠道（小红书 / Threads / 论坛）不在本文件重复实现，
   它们的数据仍然由主项目原有流程写入 data.json，本脚本只做「读取 + 保留 + 合并」。
2. 本脚本新增的渠道：
       B站（搜索页 / 视频简介 / 评论区）
       微博 / 知乎 / 贴吧 / 微信公众号 / 抖音（公开搜索页）
       豆瓣小组（讨论搜索 + 话题详情）
       Reddit（PullPush 归档 + 官方 JSON 双通道）
       官方校验（豆包官方邀请页接口，判断真伪与过期时间）
3. 所有渠道抓到的候选码，一律先过官方接口前置校验，只有真码才入库，
   避免页面里的脚本哈希、随机串污染结果。

用法
----
    python collector.py                 # 采集一次并写回 data.json
    python collector.py --no-verify     # 跳过官方校验（更快）
    python collector.py --verify-limit 60
    python collector.py --dry-run       # 只打印，不写文件
"""

from __future__ import annotations

import argparse
import html
import json
import os
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone

CST = timezone(timedelta(hours=8))
HERE = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(HERE, "data.json")

UA = (
    "Mozilla/5.0 (Windows NT 6.1; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
)

# 6 位大写字母+数字混合，或官方分享链接里的 M-XXXXXX
CODE_RE = re.compile(r"(?<![A-Z0-9])([A-Z][A-Z0-9]{5})(?![A-Z0-9])")
OFFICIAL_CODE_RE = re.compile(r"(?<![A-Z0-9])(M-[A-Z0-9]{6})(?![A-Z0-9])")

NOISE = {
    "ABC123", "123ABC", "OPENAI", "STATUS", "NUMBER", "ANDROID", "SPOTIFY",
    "YOUTUBE", "TENCENT", "BILIBILI", "DOUBLE", "SECOND", "LONDON", "BEIJING",
    "SHANGHAI", "CHINA1", "PLAYER", "MASTER", "SPRING", "WINTER", "SUMMER",
    "AUTUMN", "MONDAY", "FRIDAY", "SUNDAY", "COFFEE", "MUSIC1", "MOVIE1",
    "QWERTY", "ASDFGH", "ZXCVBN", "ADMIN1", "LOGIN1", "INVITE",
}

RELEVANT_HINTS = (
    "小豆", "豆包", "邀请码", "邀请", "invite", "doubao", "xiaodou",
    "字节", "AI 助理", "AI个人助理", "个人助理", "激活码",
)

AD_WORDS = (
    "广告", "推广", "赞助", "恰饭", "商单", "广子", "下单", "购买", "优惠券",
    "返现", "返利", "淘口令", "拼多多", "加微信", "扫码加", "代刷", "刷单",
    "进群领", "点击链接", "福利领取",
)

# 主项目原有渠道（这些渠道的数据原样保留，本脚本不重复抓）
LEGACY_PLATFORMS = {"小红书", "Threads", "论坛", "X", "Twitter"}

# 来源在页面上统一用「内容类型」描述，不出现具体平台名
SOURCE_LABELS = {
    "bilibili_search": "视频标题",
    "bilibili_desc": "视频简介",
    "bilibili_comment": "视频评论",
    "weibo": "热门动态",
    "zhihu": "问答",
    "tieba": "兴趣帖",
    "wechat": "公众号",
    "douyin": "短视频",
    "douban": "小组话题",
    "douban_comment": "小组话题",
    "reddit": "海外帖子",
    "reddit_comment": "海外评论",
    "quora": "海外问答",
}

PLATFORM_OF = {
    "bilibili_search": "B站",
    "bilibili_desc": "B站",
    "bilibili_comment": "B站",
    "weibo": "微博",
    "zhihu": "知乎",
    "tieba": "贴吧",
    "wechat": "微信公众号",
    "douyin": "抖音",
    "douban": "豆瓣",
    "douban_comment": "豆瓣",
    "reddit": "Reddit",
    "reddit_comment": "Reddit",
    "quora": "Quora",
}

COMMUNITY_SEARCHES = [
    ("weibo", "微博", "https://s.weibo.com/weibo?q={q}", "https://s.weibo.com/"),
    ("zhihu", "知乎", "https://www.zhihu.com/search?type=content&q={q}", "https://www.zhihu.com/"),
    ("tieba", "贴吧", "https://tieba.baidu.com/f/search/res?isnew=1&kw={q}", "https://tieba.baidu.com/"),
    ("wechat", "微信公众号", "https://weixin.sogou.com/weixin?type=2&query={q}", "https://weixin.sogou.com/"),
    ("douyin", "抖音", "https://www.douyin.com/search/{q}", "https://www.douyin.com/"),
    ("douban", "豆瓣", "https://www.douban.com/group/search?cat=1013&q={q}", "https://www.douban.com/group/"),
]

BILI_KEYWORDS = ["小豆邀请码", "小豆 邀请码", "豆包 小豆 邀请码", "小豆 邀请码 分享", "豆包小豆"]
REDDIT_KEYWORDS = ["xiaodou invite code", "doubao xiaodou invite", "小豆邀请码", "doubao invite code"]
QUORA_KEYWORDS = ["xiaodou invite code", "doubao xiaodou invite code", "小豆邀请码"]
DOUBAN_KEYWORDS = ["小豆 邀请码", "豆包 小豆 邀请码"]


# --------------------------------------------------------------------------- #
# 可选 Cookie 配置：cookies.json
# --------------------------------------------------------------------------- #
# 社区平台（B站评论 / 微博 / 知乎 / 抖音）匿名访问常被登录墙拦截。
# 想提升命中率，可在项目根目录新建 cookies.json，按域名填入自己浏览器的 Cookie：
#   {
#     "bilibili.com": "SESSDATA=xxx; bili_jct=yyy;",
#     "weibo.com": "SUB=xxx;",
#     "zhihu.com": "z_c0=xxx;",
#     "douyin.com": "sessionid=xxx;"
#   }
# 该文件只在本机使用，不要提交到仓库。
COOKIES: dict[str, str] = {}


def load_cookies() -> None:
    path = os.path.join(HERE, "cookies.json")
    if not os.path.exists(path):
        return
    try:
        with open(path, encoding="utf-8") as f:
            raw = json.load(f)
        if isinstance(raw, dict):
            COOKIES.update({str(k): str(v) for k, v in raw.items() if v})
    except (json.JSONDecodeError, OSError):
        pass


def cookie_for(url: str) -> str:
    low = (url or "").lower()
    for domain, value in COOKIES.items():
        if domain and domain.lower() in low:
            return value
    return ""


# --------------------------------------------------------------------------- #
# HTTP
# --------------------------------------------------------------------------- #
def http_get(url: str, referer: str | None = None, timeout: int = 20) -> str:
    headers = {
        "User-Agent": UA,
        "Accept-Language": "zh-CN,zh;q=0.9",
        "Accept": "text/html,application/json;q=0.9,*/*;q=0.8",
    }
    if referer:
        headers["Referer"] = referer
    cookie = cookie_for(url)
    if cookie:
        headers["Cookie"] = cookie
    try:
        req = urllib.request.Request(url, headers=headers)
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            raw = resp.read()
            if resp.headers.get("Content-Encoding") == "gzip":
                import gzip

                raw = gzip.decompress(raw)
            return raw.decode("utf-8", "replace")
    except (urllib.error.URLError, urllib.error.HTTPError, TimeoutError, OSError):
        return ""


def http_json(url: str, referer: str | None = None, timeout: int = 15):
    raw = http_get(url, referer=referer, timeout=timeout)
    if not raw:
        return None
    try:
        return json.loads(raw)
    except (json.JSONDecodeError, TypeError):
        return None


# --------------------------------------------------------------------------- #
# 工具
# --------------------------------------------------------------------------- #
def now_ms() -> int:
    return int(time.time() * 1000)


def now_cst() -> datetime:
    """当前北京时间。"""
    return datetime.now(CST)


def is_ad(text: str) -> bool:
    return any(w in text for w in AD_WORDS)


def is_relevant(text: str) -> bool:
    low = (text or "").lower()
    return any(h.lower() in low for h in RELEVANT_HINTS)


def extract_codes(text: str) -> list[str]:
    """抽取候选码：先官方 M- 形式，再纯 6 位（必须字母数字混合）。"""
    found: list[str] = []
    for m in OFFICIAL_CODE_RE.finditer(text or ""):
        found.append(m.group(1)[2:])
    stripped = OFFICIAL_CODE_RE.sub(" ", text or "")
    for m in CODE_RE.finditer(stripped):
        c = m.group(1)
        if c in NOISE:
            continue
        if not any(ch.isdigit() for ch in c):
            continue
        if not any(ch.isalpha() for ch in c):
            continue
        found.append(c)
    out: list[str] = []
    for c in found:
        if c not in out:
            out.append(c)
    return out


def clean_html(raw: str) -> str:
    text = re.sub(r"<(script|style)[^>]*>.*?</\1>", " ", raw, flags=re.I | re.S)
    text = re.sub(r"<[^>]+>", " ", text)
    return html.unescape(text).strip()


BOILERPLATE = (
    "邀请你认识一下小豆：你的主动个人助理，记住你的喜好，照顾你的日常。",
    "邀请你认识一下小豆",
    "你的主动个人助理，记住你的喜好，照顾你的日常。",
)
SHARE_URL_RE = re.compile(r"https?://activity\.doubao\.com/\S+", re.I)
EXPIRE_RE = re.compile(
    r"有效期至\s*[：:]?\s*([0-9]{4}-[0-9]{2}-[0-9]{2}(?:\s+[0-9]{2}:[0-9]{2})?)"
)


def clean_snippet(text: str, code: str = "") -> str:
    """去掉分享文案里的固定话术、分享链接和其它邀请码，只留对用户有用的信息。"""
    if not text:
        return ""
    out = SHARE_URL_RE.sub(" ", text)
    for phrase in BOILERPLATE:
        out = out.replace(phrase, " ")
    # 一条评论里贴了好几个码时，只保留当前卡片这一个，避免看着混乱
    for other in set(CODE_RE.findall(out)):
        if other != (code or "").upper():
            out = re.sub(r"邀请码\s*[：:]\s*" + other, " ", out, flags=re.I)
            out = re.sub(r"(?<![A-Za-z0-9])" + other + "(?![A-Za-z0-9])", " ", out)
    out = re.sub(r"\s+", " ", out).strip(" ，,。")
    return out[:160]


def extract_expire_text(text: str) -> str:
    """从分享文案里取出分享者写的有效期，如「有效期至：2026-12-07 16:40」。"""
    if not text:
        return ""
    m = EXPIRE_RE.search(text)
    if not m:
        return ""
    return m.group(1).strip()


def parse_expire_text(value: str) -> datetime | None:
    """把分享者写的有效期解析成时间，缺年份时按今年算。"""
    if not value:
        return None
    text = value.strip()
    if not re.match(r"\d{4}", text):
        text = f"{now_cst().year}-{text}"
    text = text.replace("年", "-").replace("月", "-").replace("日", " ").strip()
    for fmt in ("%Y-%m-%d %H:%M", "%Y-%m-%d %H:%M:%S", "%Y-%m-%d"):
        try:
            return datetime.strptime(text, fmt).replace(tzinfo=CST)
        except ValueError:
            continue
    return None


def make_record(code: str, source: str, url: str, title: str = "",
                snippet: str = "", author: str = "", posted_at: str = "") -> dict:
    raw = snippet or title
    clean = clean_snippet(raw, code) or f"来自{SOURCE_LABELS.get(source, '社区')}的分享"
    name = SOURCE_LABELS.get(source, source)
    if author and source.startswith("bilibili"):
        name = f"{name} · {author}"
    return {
        "code": code.upper(),
        "platform": PLATFORM_OF.get(source, "社区"),
        "sourceName": name,
        "sourceUrl": url,
        "snippet": clean,
        "foundAt": now_ms(),
        "status": "unknown",
        "statusNote": "",
        "expireAt": 0,
        "expireText": extract_expire_text(raw),
        "verified": False,
        "hits": [],
    }


# --------------------------------------------------------------------------- #
# 官方校验（豆包官方邀请页接口）
# --------------------------------------------------------------------------- #
OFFICIAL_INFO_API = "https://activity.doubao.com/alice/ug/campaign/onboarding/invite_code/info/"
_VERIFY_CACHE: dict[str, tuple[float, dict]] = {}
_VERIFY_TTL = 600


def official_verify(code: str) -> dict:
    now = time.time()
    cached = _VERIFY_CACHE.get(code)
    if cached and now - cached[0] < _VERIFY_TTL:
        return cached[1]
    result = _official_verify_once(code)
    _VERIFY_CACHE[code] = (now, result)
    return result


def _official_verify_once(code: str) -> dict:
    share_id = code if code.startswith("M-") else f"M-{code}"
    payload = json.dumps({"share_id": share_id}).encode()
    req = urllib.request.Request(
        OFFICIAL_INFO_API,
        data=payload,
        method="POST",
        headers={
            "User-Agent": UA,
            "Content-Type": "application/json",
            "Referer": f"https://activity.doubao.com/ug/invite-share/{share_id}",
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=15) as resp:
            data = json.loads(resp.read().decode("utf-8", "replace"))
    except (urllib.error.URLError, urllib.error.HTTPError, TimeoutError,
            OSError, json.JSONDecodeError):
        return {"verified": False, "reason": "请求失败"}
    if isinstance(data, dict) and data.get("code") == 0 and isinstance(data.get("data"), dict):
        info = data["data"]
        expire_at = int(info.get("expire_at") or 0)
        return {
            "verified": True,
            "expire_at": expire_at,
            "expired": bool(expire_at) and expire_at < int(time.time()),
            "reason": "",
        }
    return {"verified": False, "reason": str((data or {}).get("msg") or "未知")}


def verify_batch(codes: list[str], workers: int = 6) -> dict[str, dict]:
    out: dict[str, dict] = {}
    uniq = [c for c in dict.fromkeys(codes) if c]
    if not uniq:
        return out
    with ThreadPoolExecutor(max_workers=workers) as pool:
        for c, res in zip(uniq, pool.map(official_verify, uniq)):
            out[c] = res
    return out


# --------------------------------------------------------------------------- #
# 源 1：B站
# --------------------------------------------------------------------------- #
def bili_search(keyword: str, page: int = 1) -> tuple[list[dict], dict[str, str]]:
    url = "https://search.bilibili.com/all?keyword=" + urllib.parse.quote(keyword) + f"&page={page}"
    raw = http_get(url, referer="https://search.bilibili.com/", timeout=20)
    if not raw:
        return [], {}
    records, pool = [], {}
    pat = re.compile(
        r'href="//www\.bilibili\.com/video/(BV[0-9A-Za-z]+)/?"[^>]*>\s*'
        r'<h3[^>]*title="((?:[^"\\]|\\.)*)"'
    )
    for bvid, raw_title in pat.findall(raw):
        title = html.unescape(re.sub(r"</?em[^>]*>", "", raw_title)).strip()
        if not is_relevant(title) or is_ad(title):
            continue
        pool.setdefault(bvid, title)
        for code in extract_codes(title):
            records.append(make_record(
                code, "bilibili_search", f"https://www.bilibili.com/video/{bvid}/",
                title=title, author="B站UP主",
            ))
    return records, pool


def bili_detail(bvid: str) -> tuple[list[dict], int]:
    data = http_json(f"https://api.bilibili.com/x/web-interface/view?bvid={bvid}",
                     referer=f"https://www.bilibili.com/video/{bvid}/")
    if not isinstance(data, dict) or data.get("code") != 0:
        return [], 0
    info = data.get("data") or {}
    aid = int(info.get("aid") or 0)
    title = str(info.get("title") or "").strip()
    desc = str(info.get("desc") or "").strip()
    text = " ".join(p for p in (title, desc) if p)
    if not text or is_ad(text):
        return [], aid
    out = []
    for code in extract_codes(text):
        out.append(make_record(
            code, "bilibili_desc", f"https://www.bilibili.com/video/{bvid}/",
            title=title or desc[:120], snippet=desc[:160], author="B站UP主",
        ))
    return out, aid


def bili_comments(bvid: str, oid) -> list[dict]:
    """B站评论：先试新接口，被风控时回退旧接口。"""
    referer = f"https://www.bilibili.com/video/{bvid}/"
    data = None
    for url in (
        f"https://api.bilibili.com/x/v2/reply/main?type=1&oid={oid or bvid}&mode=3&next=0&ps=20",
        f"https://api.bilibili.com/x/v2/reply?type=1&oid={oid or bvid}&sort=2&ps=20&pn=1",
    ):
        candidate = http_json(url, referer=referer)
        if isinstance(candidate, dict) and candidate.get("code") == 0:
            data = candidate
            break
    if not isinstance(data, dict) or data.get("code") != 0:
        return []
    replies = (data.get("data") or {}).get("replies") or []
    out = []
    for r in replies:
        if not isinstance(r, dict):
            continue
        msg = (r.get("content") or {}).get("message", "") or ""
        if not msg or is_ad(msg):
            continue
        author = (r.get("member") or {}).get("uname", "") or ""
        rpid = r.get("rpid")
        for code in extract_codes(msg):
            rec = make_record(
                code, "bilibili_comment", f"https://www.bilibili.com/video/{bvid}/?replyId={rpid}",
                title=msg[:120], snippet=msg[:160], author=author,
            )
            rec["hits"] = [{"source": "bilibili_comment", "label": "B站评论",
                            "url": rec["sourceUrl"], "author": author,
                            "text": msg[:200]}]
            out.append(rec)
    return out


def collect_bilibili(max_videos: int = 24) -> list[dict]:
    records: list[dict] = []
    pool: dict[str, str] = {}
    for kw in BILI_KEYWORDS:
        for page in (1, 2):
            recs, vids = bili_search(kw, page)
            records.extend(recs)
            pool.update(vids)
    ranked = sorted(pool.items(), key=lambda kv: (-sum(h in kv[1] for h in ("小豆", "豆包", "邀请码")), kv[0]))[:max_videos]

    def job(item):
        bvid = item[0]
        out = []
        recs, aid = bili_detail(bvid)
        out.extend(recs)
        out.extend(bili_comments(bvid, aid or bvid))
        return out

    with ThreadPoolExecutor(max_workers=8) as ex:
        for chunk in ex.map(job, ranked):
            records.extend(chunk)
    return records


# --------------------------------------------------------------------------- #
# 源 2：社区公开搜索页（微博 / 知乎 / 贴吧 / 微信公众号 / 抖音）
# --------------------------------------------------------------------------- #
def collect_community_pages() -> list[dict]:
    q = urllib.parse.quote("小豆邀请码")

    def job(item):
        source, _label, template, referer = item
        url = template.format(q=q)
        raw = http_get(url, referer=referer, timeout=15)
        if not raw or "小豆" not in raw:
            return []
        text = clean_html(raw)
        codes: list[str] = []
        for m in re.finditer(r"(小豆|邀请码|豆包)", text):
            win = text[max(0, m.start() - 120): m.start() + 200]
            for c in extract_codes(win):
                if c not in codes:
                    codes.append(c)
        if not codes:
            return []
        verified = verify_batch(codes[:20])
        out = []
        for code, res in verified.items():
            if not res.get("verified"):
                continue
            rec = make_record(code, source, url, title=f"来自{_label}公开搜索结果",
                              snippet="公开搜索页命中，官方接口校验通过")
            out.append(rec)
        return out

    records: list[dict] = []
    with ThreadPoolExecutor(max_workers=6) as ex:
        for chunk in ex.map(job, COMMUNITY_SEARCHES):
            records.extend(chunk)
    return records


# --------------------------------------------------------------------------- #
# 源 3：豆瓣小组
# --------------------------------------------------------------------------- #
def douban_search(keyword: str) -> list[tuple[str, str]]:
    url = "https://www.douban.com/group/search?cat=1013&q=" + urllib.parse.quote(keyword)
    raw = http_get(url, referer="https://www.douban.com/group/", timeout=18)
    if not raw or "登录跳转" in raw or "有异常请求" in raw:
        return []
    out, seen = [], set()
    for tid, title in re.findall(
        r'href="https?://www\.douban\.com/group/topic/(\d+)/?[^"]*"[^>]*>(.*?)</a>', raw, re.S
    ):
        title = html.unescape(re.sub(r"<[^>]+>", "", title)).strip()
        if tid and tid not in seen:
            seen.add(tid)
            out.append((tid, title))
    return out[:8]


def douban_topic(tid: str, title: str) -> list[dict]:
    url = f"https://www.douban.com/group/topic/{tid}/"
    raw = http_get(url, referer="https://www.douban.com/group/", timeout=18)
    if not raw:
        return []
    body_m = re.search(r'<div[^>]*id="link-report"[^>]*>(.*?)</div>\s*</div>', raw, re.S)
    body = clean_html(body_m.group(1)) if body_m else ""
    texts = [body] if body else []
    for m in re.finditer(r'class="[^"]*(?:reply-content|comment-content)[^"]*"[^>]*>(.*?)</(?:div|span|p)>', raw, re.S):
        t = clean_html(m.group(1))
        if t:
            texts.append(t)
    if not (is_relevant(" ".join(texts)) or is_relevant(title)):
        return []
    out = []
    for t in texts:
        for code in extract_codes(t):
            out.append(make_record(code, "douban", url, title=title or t[:100], snippet=t[:160]))
    return out


def collect_douban() -> list[dict]:
    records: list[dict] = []
    for kw in DOUBAN_KEYWORDS:
        for tid, title in douban_search(kw):
            records.extend(douban_topic(tid, title))
            time.sleep(0.8)
    return records


# --------------------------------------------------------------------------- #
# 源 4：Reddit
# --------------------------------------------------------------------------- #
def reddit_posts(keyword: str, limit: int = 20) -> list[dict]:
    posts = []
    data = http_json("https://api.pullpush.io/reddit/search/submission/?q="
                     + urllib.parse.quote(keyword) + f"&size={limit}&sort=desc", timeout=18)
    if isinstance(data, dict):
        for it in data.get("data") or []:
            if isinstance(it, dict):
                posts.append(it)
    if not posts:
        data = http_json("https://www.reddit.com/search.json?q=" + urllib.parse.quote(keyword)
                         + f"&limit={limit}&sort=new&type=link",
                         referer="https://www.reddit.com/", timeout=12)
        if isinstance(data, dict):
            for ch in ((data.get("data") or {}).get("children") or []):
                if isinstance(ch, dict) and ch.get("kind") == "t3":
                    posts.append(ch.get("data") or {})
    return posts[:limit]


def reddit_comments(post_id: str, permalink: str, limit: int = 15) -> list[dict]:
    out = []
    data = http_json("https://api.pullpush.io/reddit/search/comment/?link_id="
                     + urllib.parse.quote(post_id) + f"&size={limit}&sort=desc", timeout=18)
    if isinstance(data, dict):
        for it in data.get("data") or []:
            if isinstance(it, dict):
                out.append({"text": str(it.get("body") or ""),
                            "author": str(it.get("author") or "")})
    return out


def collect_reddit() -> list[dict]:
    records: list[dict] = []
    for kw in REDDIT_KEYWORDS:
        for post in reddit_posts(kw, 15):
            title = str(post.get("title") or "")
            selftext = str(post.get("selftext") or "")
            perma = str(post.get("permalink") or "")
            url = "https://www.reddit.com" + perma if perma.startswith("/") else perma
            texts = [(title + " " + selftext, url, "reddit")]
            if str(post.get("id") or ""):
                for cm in reddit_comments(str(post.get("id")), perma):
                    texts.append((cm["text"], url, "reddit_comment"))
            for text, u, src in texts:
                if not text or not is_relevant(text) or is_ad(text):
                    continue
                for code in extract_codes(text):
                    records.append(make_record(code, src, u, title=title[:120], snippet=text[:160]))
    return records


# --------------------------------------------------------------------------- #
# 源 5：Quora
# --------------------------------------------------------------------------- #
def collect_quora() -> list[dict]:
    contexts: dict[str, str] = {}
    for kw in QUORA_KEYWORDS:
        q = urllib.parse.quote(kw)
        for raw in (http_get("https://www.quora.com/search?q=" + q, referer="https://www.quora.com/", timeout=15),
                    http_get("https://www.bing.com/search?format=rss&q=site%3Aquora.com+" + q, timeout=15)):
            if not raw:
                continue
            text = clean_html(raw)
            for m in re.finditer(r"(xiaodou|doubao|小豆|invite)", text, flags=re.I):
                win = text[max(0, m.start() - 100): m.start() + 200]
                for code in extract_codes(win):
                    contexts.setdefault(code, f"https://www.quora.com/search?q={q}")
    if not contexts:
        return []
    verified = verify_batch(list(contexts)[:20])
    out = []
    for code, res in verified.items():
        if not res.get("verified"):
            continue
        out.append(make_record(code, "quora", contexts[code], title="来自 Quora 的公开回答",
                               snippet="搜索引擎/站点命中，官方接口校验通过"))
    return out


# --------------------------------------------------------------------------- #
# 合并
# --------------------------------------------------------------------------- #
def normalize_platform(p: str) -> str:
    p = (p or "").strip()
    return p or "社区"


# 把早期版本留下的平台名换成中性说法，页面上不出现具体平台名
SOURCE_NAME_FIX = (
    ("B站评论", "视频评论"),
    ("B站视频简介", "视频简介"),
    ("B站搜索", "视频标题"),
    ("B站", "视频"),
    ("Reddit评论", "海外评论"),
    ("Reddit", "海外帖子"),
    ("Quora", "海外问答"),
    ("豆瓣评论", "小组话题"),
    ("豆瓣", "小组话题"),
    ("微信公众号", "公众号"),
    ("小红书", "图文笔记"),
    ("微博", "热门动态"),
    ("知乎", "问答"),
    ("贴吧", "兴趣帖"),
    ("抖音", "短视频"),
    ("Threads", "海外动态"),
    ("LINUX DO", "技术帖"),
    ("论坛", "技术帖"),
)


def normalize_source_name(name: str) -> str:
    """把来源名里残留的平台名换成中性的内容类型描述。"""
    out = (name or "").strip()
    for old, new in SOURCE_NAME_FIX:
        if out.startswith(old):
            return new + out[len(old):]
    return out


def run(verify_limit: int = 40, do_verify: bool = True, legacy_limit: int = 20) -> dict:
    started = time.time()
    errors: list[str] = []
    load_cookies()

    def safe(name, fn):
        try:
            return fn(), 0
        except Exception as exc:  # noqa: BLE001
            errors.append(f"{name}: {exc}")
            return [], 0

    with ThreadPoolExecutor(max_workers=5) as ex:
        futs = {
            "B站": ex.submit(safe, "bilibili", collect_bilibili),
            "社区页": ex.submit(safe, "community_pages", collect_community_pages),
            "豆瓣": ex.submit(safe, "douban", collect_douban),
            "Reddit": ex.submit(safe, "reddit", collect_reddit),
            "Quora": ex.submit(safe, "quora", collect_quora),
        }
        channel_stat: dict[str, int] = {}
        groups: list[list[dict]] = []
        for name, fut in futs.items():
            recs, _ = fut.result()
            channel_stat[name] = len(recs)
            groups.append(recs)

    # 候选去重 + 单个页面最多收录 3 个码（防止刷屏帖把整页占满）
    per_url: dict[str, int] = {}
    candidates: dict[str, dict] = {}
    for group in groups:
        for rec in group:
            code = rec["code"]
            url = rec.get("sourceUrl") or ""
            if per_url.get(url, 0) >= 3:
                continue
            exist = candidates.get(code)
            if exist is None:
                per_url[url] = per_url.get(url, 0) + 1
                candidates[code] = rec
            else:
                exist["hits"].append({
                    "source": rec["platform"], "label": rec["sourceName"],
                    "url": url, "text": rec["snippet"],
                })

    # 官方校验：新渠道的候选必须校验通过才入库
    verify_codes = list(candidates)
    verified_ok = 0
    if do_verify and verify_codes:
        try:
            results = verify_batch(verify_codes[:verify_limit])
            for code, res in results.items():
                rec = candidates.get(code)
                if not rec:
                    continue
                if res.get("verified"):
                    verified_ok += 1
                    rec["verified"] = True
                    rec["expireAt"] = int(res.get("expire_at") or 0)
                    if res.get("expired"):
                        rec["status"] = "expired"
                        rec["statusNote"] = "官方接口显示已过期"
                    else:
                        rec["status"] = "available"
                        rec["statusNote"] = "官方校验有效"
                else:
                    rec["statusNote"] = "官方接口未确认"
        except Exception as exc:  # noqa: BLE001
            errors.append(f"verify: {exc}")

    # 官方接口对很多码只返回一个固定的占位时间，分享者自己写的时间反而更准。
    # 所以再用分享者写的有效期兜底：只要已经过去，就判定为失效。
    now = now_cst()
    for rec in candidates.values():
        expire_at = parse_expire_text(rec.get("expireText") or "")
        if expire_at and expire_at < now:
            rec["status"] = "expired"
            rec["statusNote"] = "分享者标注的有效期已过"

    if do_verify:
        # 未通过官方校验的新渠道候选一律丢弃（多为脚本哈希 / 随机串）
        candidates = {k: v for k, v in candidates.items() if v.get("verified")}

    # 读取主项目已有数据并合并
    existing: list[dict] = []
    if os.path.exists(DATA):
        try:
            with open(DATA, encoding="utf-8") as f:
                existing = (json.load(f) or {}).get("codes") or []
        except (json.JSONDecodeError, OSError) as exc:
            errors.append(f"read data.json: {exc}")

    existing_codes = {str(c.get("code", "")).upper(): c for c in existing}
    for c in existing:
        c["platform"] = normalize_platform(c.get("platform"))
        c.setdefault("verified", False)
        c["status"] = c.get("status") or "unknown"
        c.setdefault("statusNote", "")
        # 旧数据里的有效期写在正文里，这里提取出来单独展示
        if not c.get("expireText"):
            c["expireText"] = extract_expire_text(c.get("snippet") or "")
        c["sourceName"] = normalize_source_name(c.get("sourceName") or "")

    # 主项目原有渠道的码也补一次官方校验（不改来源，只补状态）
    legacy_verified = 0
    if do_verify:
        pending = [c["code"] for c in existing if not c.get("verified")][:legacy_limit]
        if pending:
            try:
                for code, res in verify_batch(pending).items():
                    old = existing_codes.get(code)
                    if not old:
                        continue
                    if res.get("verified"):
                        legacy_verified += 1
                        old["verified"] = True
                        old["expireAt"] = int(res.get("expire_at") or 0)
                        if res.get("expired"):
                            old["status"] = "expired"
                            old["statusNote"] = "官方接口显示已过期"
                        else:
                            old["status"] = "available"
                            old["statusNote"] = "官方校验有效"
                    else:
                        old["statusNote"] = "官方接口未确认"
            except Exception as exc:  # noqa: BLE001
                errors.append(f"verify legacy: {exc}")

    # 分享者写的有效期已过的，同样判定为失效
    now = now_cst()
    for c in existing:
        expire_at = parse_expire_text(c.get("expireText") or "")
        if expire_at and expire_at < now:
            c["status"] = "expired"
            c["statusNote"] = "分享者标注的有效期已过"

    # 新码分配 id：接在已有最大 id 之后
    max_id = 0
    for c in existing:
        try:
            max_id = max(max_id, int(c.get("id") or 0))
        except (TypeError, ValueError):
            pass

    merged: list[dict] = list(existing)
    added = 0
    for code, rec in candidates.items():
        old = existing_codes.get(code)
        if old is not None:
            # 主项目已有的码：只补充校验结果，不改来源
            if rec.get("verified") and not old.get("verified"):
                old["verified"] = True
                old["status"] = rec["status"]
                old["statusNote"] = rec["statusNote"]
                old["expireAt"] = rec["expireAt"]
            continue
        max_id += 1
        rec["id"] = max_id
        merged.append(rec)
        added += 1

    # 按发现时间倒序
    merged.sort(key=lambda c: (c.get("foundAt") or 0, c.get("id") or 0), reverse=True)

    counts: dict[str, int] = {}
    for c in merged:
        counts[c["platform"]] = counts.get(c["platform"], 0) + 1

    payload = {
        "codes": merged,
        "syncedAt": now_ms(),
        "sources": {
            "channels": counts,
            "crawled": channel_stat,
            "verifiedOk": verified_ok,
            "legacyVerified": legacy_verified,
            "newThisRun": added,
            "elapsedSec": round(time.time() - started, 1),
            "errors": errors,
        },
    }
    return payload


def main() -> int:
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:  # noqa: BLE001
        pass
    ap = argparse.ArgumentParser(description="小豆邀请码采集器（只抓主项目没有的渠道）")
    ap.add_argument("--no-verify", action="store_true", help="跳过官方接口校验")
    ap.add_argument("--verify-limit", type=int, default=40, help="本轮最多校验多少个新渠道候选码")
    ap.add_argument("--legacy-verify-limit", type=int, default=20,
                    help="最多给多少条主项目原有码补官方校验")
    ap.add_argument("--dry-run", action="store_true", help="只打印结果，不写 data.json")
    a = ap.parse_args()

    payload = run(verify_limit=a.verify_limit, do_verify=not a.no_verify,
                  legacy_limit=a.legacy_verify_limit)
    if a.dry_run:
        for c in payload["codes"][:20]:
            print(f"{c['code']:8} {c['platform']:8} {c.get('status','unknown'):9} {c['sourceName']}")
        print("总数:", len(payload["codes"]))
        return 0
    tmp = DATA + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False, indent=2)
    os.replace(tmp, DATA)
    src = payload["sources"]
    print(f"完成：共 {len(payload['codes'])} 条，本轮新增 {src['newThisRun']} 条，"
          f"耗时 {src['elapsedSec']}s")
    print(f"各渠道抓到候选：{src['crawled']}")
    print(f"官方校验通过：{src['verifiedOk']} 条（旧码补校验 {src['legacyVerified']} 条），"
          f"入库分布：{src['channels']}")
    if src["errors"]:
        print("部分渠道失败：", src["errors"])
    return 0


if __name__ == "__main__":
    sys.exit(main())
