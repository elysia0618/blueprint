# -*- coding: utf-8 -*-
"""蓝图 · 大作业设计工作台 —— 程序入口"""

import sys
from pathlib import Path

import webview

from backend import db
from backend.api import VERSION, Api

BASE_DIR = Path(__file__).resolve().parent
# 打包成 exe 后，前端静态文件被解到 _MEIPASS 临时目录
RES_DIR = Path(getattr(sys, "_MEIPASS", BASE_DIR))
ENTRY = RES_DIR / "web" / "index.html"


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
        raise
