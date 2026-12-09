#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""小豆邀请码「新码提醒」。

思路来自 FizzEat/xiaodou-invite-watch：
  - 只挑「最近 N 分钟内发现」且「上游认为可能可用」的码
  - 用本地状态文件跨重启去重，只把没提醒过的码报出来
  - 支持「单次查询」与「常驻轮询」两种模式

本脚本已改为读取主项目的 data.json（而不是某个远端固定 JSON），
因此新增渠道（B站 / 微博 / 知乎 / 贴吧 / 微信公众号 / 抖音 / 豆瓣 / Reddit / Quora）
的码同样会被监控到。

用法
----
    python watch.py --self-test              # 自检
    python watch.py                          # 单次查询，打印新码
    python watch.py --watch --interval 60    # 常驻轮询，每 60 秒检查一次
    python watch.py --watch --notify         # 常驻 + Windows 通知
    python watch.py --fresh-minutes 30       # 放宽时间窗口到 30 分钟
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

CST = timezone(timedelta(hours=8))
HERE = Path(__file__).resolve().parent
DATA = HERE / "data.json"
DEFAULT_STATE = HERE / "watch-seen.json"
CODE_RE = __import__("re").compile(r"^[A-Z][A-Z0-9]{5}$")
BAD = {"ABC123", "123ABC", "OPENAI", "STATUS", "NUMBER", "INVITE", "QWERTY"}


def now_cst() -> datetime:
    return datetime.now(CST)


def load_data() -> dict:
    with open(DATA, encoding="utf-8") as f:
        return json.load(f)


def select(data: dict, now: datetime, minutes: int) -> list[dict]:
    """筛选最近 minutes 分钟内发现、状态不是已使用/已过期的码。"""
    if not isinstance(data.get("codes"), list):
        raise ValueError("data.json 缺少 codes 数组")
    result: dict[str, tuple[datetime, dict]] = {}
    for row in data["codes"]:
        if not isinstance(row, dict):
            continue
        code = str(row.get("code", "")).strip().upper()
        if not CODE_RE.match(code) or code in BAD:
            continue
        # 邀请码是字母数字混合，纯字母或纯数字的都是噪音
        if not any(ch.isdigit() for ch in code):
            continue
        status = row.get("status", "unknown")
        if status in ("used", "expired"):
            continue
        found_at = row.get("foundAt")
        if not isinstance(found_at, (int, float)):
            continue
        stamp = datetime.fromtimestamp(found_at / 1000, CST)
        age = (now - stamp).total_seconds()
        if 0 <= age <= minutes * 60:
            if code not in result or stamp > result[code][0]:
                result[code] = (stamp, row)
    return [row for _, row in sorted(result.values(), key=lambda x: x[0], reverse=True)]


def test() -> int:
    now = datetime.fromisoformat("2026-01-01T01:00:00+08:00").replace(tzinfo=CST)
    base = dict(platform="B站", sourceName="B站", sourceUrl="https://bilibili.com/x",
                snippet="t", status="available", verified=True)
    rows = [
        dict(base, code="T9Q2B7", foundAt=now.timestamp() * 1000 - 60_000),
        dict(base, code="T9Q2B7", foundAt=now.timestamp() * 1000 - 120_000),
        dict(base, code="MYWORD", foundAt=now.timestamp() * 1000 - 60_000),
        dict(base, code="N9T8S7", foundAt=now.timestamp() * 1000 - 60_000, status="used"),
        dict(base, code="M8T7S6", foundAt=now.timestamp() * 1000 - 120 * 60_000),
    ]
    picked = [x["code"] for x in select({"codes": rows}, now, 15)]
    assert picked == ["T9Q2B7"], picked
    print("OK: 格式、时间窗口、状态与重复项过滤")
    return 0


def write_state(path: Path, seen: dict) -> None:
    tmp = path.with_suffix(".tmp")
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(seen, f, ensure_ascii=False)
    os.replace(tmp, path)


def notify(title: str, message: str) -> None:
    """Windows 通知：优先用系统自有的 Toast，失败则忽略。"""
    if sys.platform != "win32":
        return
    ps = (
        "[Windows.UI.Notifications.ToastNotificationManager, Windows.UI.Notifications, "
        "ContentType = WindowsRuntime] > $null;"
        "$t = [Windows.UI.Notifications.ToastNotificationManager]::GetTemplateContent("
        "[Windows.UI.Notifications.ToastTemplateType]::ToastText02);"
        "$x = $t.GetElementsByTagName('text');"
        "$x[0].AppendChild($t.CreateTextNode('" + title.replace("'", "''") + "')) > $null;"
        "$x[1].AppendChild($t.CreateTextNode('" + message.replace("'", "''") + "')) > $null;"
        "[Windows.UI.Notifications.ToastNotificationManager]::CreateToastNotifier('小豆邀请码')"
        ".Show($t)"
    )
    try:
        subprocess.run(["powershell", "-NoProfile", "-WindowStyle", "Hidden", "-Command", ps],
                       check=False, timeout=15)
    except (OSError, subprocess.SubprocessError):
        pass


def main() -> int:
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:  # noqa: BLE001
        pass

    ap = argparse.ArgumentParser(description="小豆邀请码新码提醒")
    ap.add_argument("--watch", action="store_true", help="常驻轮询")
    ap.add_argument("--notify", action="store_true", help="有新码时弹出系统通知")
    ap.add_argument("--interval", type=int, default=60, help="轮询间隔（秒，>=30）")
    ap.add_argument("--fresh-minutes", type=int, default=15, help="只看最近多少分钟内发现的码")
    ap.add_argument("--state", type=Path, default=DEFAULT_STATE, help="已提醒状态文件")
    ap.add_argument("--self-test", action="store_true")
    a = ap.parse_args()

    if a.self_test:
        return test()
    if a.interval < 30 or not 1 <= a.fresh_minutes <= 1440:
        ap.error("轮询间隔至少 30 秒；时间窗口 1-1440 分钟")

    if not a.watch:
        data = load_data()
        events = select(data, now_cst(), a.fresh_minutes)
        print(json.dumps({
            "数据更新时间": datetime.fromtimestamp(data.get("syncedAt", 0) / 1000, CST)
            .strftime("%Y-%m-%d %H:%M"),
            "总条数": len(data.get("codes") or []),
            "最近 %d 分钟新码" % a.fresh_minutes: [
                {"code": e["code"], "platform": e.get("platform"),
                 "status": e.get("status"), "sourceName": e.get("sourceName"),
                 "sourceUrl": e.get("sourceUrl")}
                for e in events
            ],
        }, ensure_ascii=False, indent=2))
        return 0

    seen: dict[str, float] = {}
    if a.state.exists():
        try:
            seen = json.loads(a.state.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, OSError):
            seen = {}
    delay = a.interval
    while True:
        try:
            data = load_data()
            now = now_cst()
            # 只保留 48 小时内的已提醒记录
            seen = {k: v for k, v in seen.items()
                    if now.timestamp() - v < 172800}
            events = [x for x in select(data, now, a.fresh_minutes)
                      if x["code"] not in seen]
            for e in events:
                print(json.dumps({
                    "code": e["code"],
                    "platform": e.get("platform"),
                    "status": e.get("status"),
                    "published_at": datetime.fromtimestamp(e["foundAt"] / 1000, CST)
                    .isoformat(),
                    "source": e.get("sourceUrl"),
                    "availability": e.get("statusNote") or "未核实",
                }, ensure_ascii=False), flush=True)
                seen[e["code"]] = now.timestamp()
            write_state(a.state, seen)
            if events and a.notify:
                notify("小豆邀请码提醒",
                       f"发现 {len(events)} 个新候选，可用性未核实，请到页面查看。")
            delay = a.interval
        except (OSError, ValueError) as exc:
            print(f"监控读取失败：{exc}", file=sys.stderr, flush=True)
            delay = min(max(a.interval, 900), delay * 2)
        time.sleep(delay)


if __name__ == "__main__":
    try:
        sys.exit(main())
    except KeyboardInterrupt:
        sys.exit(130)
