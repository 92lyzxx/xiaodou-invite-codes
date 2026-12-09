#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""一键启动：数据旧了就重新抓，然后生成页面并自动打开浏览器。

给不想敲命令的人用：双击「启动.bat」即可，剩下的都交给这个脚本。
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import time
import webbrowser
from pathlib import Path

HERE = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(HERE, "data.json")
PAGE = os.path.join(HERE, "index.html")

# 数据在这个时间内算「新鲜」，重复双击就不会重新抓（抓一次约 1 分钟）
FRESH_SEC = 10 * 60


def data_is_fresh() -> bool:
    if not os.path.exists(DATA):
        return False
    try:
        with open(DATA, encoding="utf-8") as f:
            state = json.load(f)
    except (json.JSONDecodeError, OSError):
        return False
    synced = state.get("syncedAt") or 0
    if not synced or not state.get("codes"):
        return False
    return 0 <= (time.time() * 1000 - synced) < FRESH_SEC * 1000


def run(script: str) -> bool:
    """跑一个脚本，失败时把错误打出来但不抛异常。"""
    try:
        result = subprocess.run([sys.executable, os.path.join(HERE, script)], cwd=HERE)
        return result.returncode == 0
    except OSError as exc:
        print(f"运行 {script} 失败：{exc}")
        return False


def main() -> int:
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:  # noqa: BLE001
        pass

    parser = argparse.ArgumentParser(description="小豆邀请码 · 一键启动")
    parser.add_argument("--no-open", action="store_true",
                        help="只生成页面，不打开浏览器（无桌面环境时用）")
    parser.add_argument("--force", action="store_true",
                        help="忽略数据新鲜度，强制重新抓取")
    args = parser.parse_args()

    print("=" * 44)
    print("  小豆邀请码 · 一键启动")
    print("=" * 44)

    if not args.force and data_is_fresh():
        print("\n数据是 10 分钟内抓的，直接用，不重复抓。")
        print("（想强制重新抓，直接运行 python collector.py）")
    else:
        print("\n正在抓取最新邀请码，大约需要 1 分钟，请稍候…")
        if not run("collector.py"):
            # 抓取失败也继续：页面会沿用上一份数据
            print("这次抓取不太顺利，先用上次的数据生成页面。")

    print("\n正在生成页面…")
    if not run("gen.py"):
        print("生成页面失败，请把上面的错误信息发出来看看。")
        return 1

    if args.no_open:
        print("\n完成，页面已生成：", PAGE)
        return 0

    print("\n完成，正在打开页面…")
    webbrowser.open(Path(PAGE).as_uri())
    return 0


if __name__ == "__main__":
    sys.exit(main())
