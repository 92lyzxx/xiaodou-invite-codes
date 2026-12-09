#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""把 data.json 渲染成单文件 index.html（可直接部署到 GitHub Pages）。

页面内嵌当前数据用于首屏渲染，之后每 20 秒轮询 data.json，
数据变化时自动重绘。页面结构见 template.html。
"""

from __future__ import annotations

import json
import os
import sys
from datetime import datetime, timedelta, timezone

HERE = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(HERE, "data.json")
TEMPLATE = os.path.join(HERE, "template.html")
OUT = os.path.join(HERE, "index.html")

CST = timezone(timedelta(hours=8))
MAX_ROWS = 200  # 内嵌进页面的最大条数（避免单文件过大）


def fmt_ms(ms: int) -> str:
    return datetime.fromtimestamp(ms / 1000, tz=CST).strftime("%Y-%m-%d %H:%M")


def main() -> int:
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:  # noqa: BLE001
        pass

    with open(DATA, encoding="utf-8") as f:
        state = json.load(f)

    codes = state.get("codes") or []
    if not codes:
        print("data.json 里没有邀请码，仍会生成空页面")
    shown = codes[:MAX_ROWS]

    synced_ms = state.get("syncedAt") or int(datetime.now(CST).timestamp() * 1000)
    sync_s = fmt_ms(synced_ms)

    # 字段瘦身：只保留页面需要的字段，减小内嵌 JSON 体积
    slim = []
    for c in shown:
        slim.append({
            "code": c.get("code", ""),
            "platform": c.get("platform", ""),
            "sourceName": c.get("sourceName", ""),
            "sourceUrl": c.get("sourceUrl", ""),
            "snippet": (c.get("snippet") or "")[:160],
            "foundAt": c.get("foundAt") or 0,
            "status": c.get("status") or "unknown",
            "statusNote": c.get("statusNote") or "",
            "expireAt": c.get("expireAt") or 0,
            "expireText": c.get("expireText") or "",
        })

    with open(TEMPLATE, encoding="utf-8") as f:
        page = f.read()

    payload = json.dumps(slim, ensure_ascii=False).replace("</", "<\\/")
    page = (
        page.replace("__CODES_JSON__", payload)
        .replace("__SYNCED_MS__", str(synced_ms))
        .replace("__SYNC_TIME__", sync_s)
    )

    with open(OUT, "w", encoding="utf-8") as f:
        f.write(page)

    print(f"wrote {OUT}  rows={len(shown)}/{len(codes)}  synced={sync_s}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
