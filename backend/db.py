# -*- coding: utf-8 -*-
"""数据库层：建表、连接、基础读写。"""

import os
import sqlite3
import sys
from datetime import datetime
from pathlib import Path

# 八项设计，key 一旦定下不再改动，导出的顺序也按这个来
SECTIONS = [
    ("demand", "01", "需求说明"),
    ("scope", "02", "范围界定"),
    ("structure", "03", "功能结构"),
    ("ux", "04", "界面导航"),
    ("data", "05", "数据设计"),
    ("ai_flow", "06", "AI 流程"),
    ("stack", "07", "技术选型"),
    ("plan", "08", "迭代计划"),
]

SCHEMA = """
CREATE TABLE IF NOT EXISTS projects (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    name        TEXT NOT NULL,
    one_liner   TEXT DEFAULT '',
    archived    INTEGER DEFAULT 0,
    created_at  TEXT NOT NULL,
    updated_at  TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS design_sections (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    project_id  INTEGER NOT NULL,
    section_key TEXT NOT NULL,
    content     TEXT DEFAULT '',
    ai_generated INTEGER DEFAULT 0,
    updated_at  TEXT NOT NULL,
    UNIQUE(project_id, section_key),
    FOREIGN KEY(project_id) REFERENCES projects(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS ai_sessions (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    project_id  INTEGER NOT NULL,
    section_key TEXT DEFAULT '',
    question_index INTEGER DEFAULT 0,
    role        TEXT NOT NULL,
    content     TEXT NOT NULL,
    created_at  TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS iterations (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    project_id  INTEGER NOT NULL,
    round_no    INTEGER NOT NULL,
    goal        TEXT DEFAULT '',
    change      TEXT DEFAULT '',
    evidence    TEXT DEFAULT '',
    effect      TEXT DEFAULT '',
    created_at  TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS settings (
    key   TEXT PRIMARY KEY,
    value TEXT
);
"""


def data_dir() -> Path:
    """数据放在程序同级的 data 目录；打包后放到用户的 AppData。"""
    if getattr(sys, "frozen", False):
        base = Path(os.getenv("APPDATA") or Path.home()) / "蓝图"
    else:
        base = Path(__file__).resolve().parent.parent / "data"
    base.mkdir(parents=True, exist_ok=True)
    return base


DB_PATH = data_dir() / "blueprint.db"


def now() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M")


def connect() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def init_db() -> None:
    conn = connect()
    try:
        conn.executescript(SCHEMA)
        # 默认设置项，存在则不覆盖
        defaults = {
            "api_key": "",
            "model": "glm-4-flash",
            "base_url": "https://open.bigmodel.cn/api/paas/v4",
            "export_dir": str(Path.home() / "Documents"),
        }
        for k, v in defaults.items():
            conn.execute("INSERT OR IGNORE INTO settings(key, value) VALUES(?, ?)", (k, v))
        conn.commit()
    finally:
        conn.close()
