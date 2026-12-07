# -*- coding: utf-8 -*-
"""蓝图 · 大作业设计工作台 —— 程序入口"""

import ctypes
import os
import sys
import traceback
from datetime import datetime
from pathlib import Path

import webview

from backend import db
from backend.api import VERSION, Api

BASE_DIR = Path(__file__).resolve().parent
# 打包成 exe 后，前端静态文件被解到 _MEIPASS 临时目录
RES_DIR = Path(getattr(sys, "_MEIPASS", BASE_DIR))
ENTRY = RES_DIR / "web" / "index.html"


def _report_startup_error(exc: BaseException) -> str:
    """打包后没有控制台，print 到 stderr 用户看不到，所以写日志并弹原生对话框。"""
    detail = "".join(
        traceback.format_exception(type(exc), exc, exc.__traceback__)
    )
    text = (
        f"时间：{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n"
        f"版本：{VERSION}\n"
        f"路径：{sys.executable}\n\n"
        f"{detail}"
    )
    log_path = None
    try:
        base = os.environ.get("APPDATA") or str(Path.home())
        log_dir = Path(base) / "蓝图"
        log_dir.mkdir(parents=True, exist_ok=True)
        log_path = log_dir / "startup_error.log"
        with log_path.open("a", encoding="utf-8") as fh:
            fh.write(text + "\n" + "=" * 60 + "\n")
    except OSError:
        log_path = None

    msg = f"启动失败：{exc}"
    if log_path:
        msg += f"\n\n详细信息已写入：\n{log_path}"
    return msg


def main() -> None:
    db.init_db()
    db.record_startup(VERSION)  # 记一条启动痕迹，用于「装到别的电脑上」的验证
    api = Api()
    webview.create_window(
        "蓝图 · 大作业设计工作台",
        url=str(ENTRY),
        js_api=api,
        width=1180,
        height=780,
        min_size=(1000, 640),
        text_select=True,
    )
    webview.start(http_server=True, debug=False)


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:  # noqa: BLE001
        print(f"启动失败：{exc}", file=sys.stderr)
        print(traceback.format_exc(), file=sys.stderr)
        message = _report_startup_error(exc)
        try:
            ctypes.windll.user32.MessageBoxW(None, message, "蓝图 启动失败", 0x10)
        except Exception:  # noqa: BLE001  非 Windows 或缺少 user32 时只能靠日志
            pass
        raise
