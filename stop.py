#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""停止本项目的后台任务：挂机监控、卡住的抓取、本地预览服务。

双击「停止.bat」即可。
"""

from __future__ import annotations

import subprocess
import sys

HERE_MARK = "xiaodou-invite-codes-main"

# 只关本项目目录下启动的 python 进程，不碰别的软件
PS_SCRIPT = r"""
$ErrorActionPreference = 'SilentlyContinue'
$dir = $env:XD_DIR
$procs = Get-CimInstance Win32_Process | Where-Object {
    ($_.Name -eq 'python.exe' -or $_.Name -eq 'pythonw.exe') -and
    (($_.CommandLine -like ('*' + $dir + '*')) -or ($_.CommandLine -like '*http.server*8765*'))
}
if (-not $procs) {
    Write-Output 'NONE'
} else {
    foreach ($p in $procs) {
        Stop-Process -Id $p.ProcessId -Force
        Write-Output ('KILLED ' + $p.ProcessId)
    }
}
"""


def main() -> int:
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:  # noqa: BLE001
        pass

    print("=" * 44)
    print("  小豆邀请码 · 停止")
    print("=" * 44)

    import os

    env = dict(os.environ, XD_DIR=os.path.dirname(os.path.abspath(__file__)))
    result = subprocess.run(
        ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", PS_SCRIPT],
        capture_output=True, text=True, env=env,
    )
    lines = [ln.strip() for ln in (result.stdout or "").splitlines() if ln.strip()]

    if not lines or lines == ["NONE"]:
        print("\n没有正在运行的后台任务，不需要停止。")
    else:
        print("\n已停止：")
        for ln in lines:
            if ln.startswith("KILLED "):
                print(f"  · 进程 {ln.split(' ', 1)[1]}")
    print("\n提示：「启动.bat」跑完会自己退出，不用停止。")
    print("这个文件关的是挂机监控、卡住的抓取任务和本地预览服务。")
    return 0


if __name__ == "__main__":
    sys.exit(main())
