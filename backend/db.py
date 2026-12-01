# -*- coding: utf-8 -*-
"""数据库层：建表、连接、基础读写、首次启动记录与示例项目。"""

import os
import platform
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
    is_sample   INTEGER DEFAULT 0,
    template_from INTEGER DEFAULT 0,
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

CREATE TABLE IF NOT EXISTS reviews (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    project_id  INTEGER NOT NULL,
    scope       TEXT NOT NULL DEFAULT 'rule',
    verdict     TEXT DEFAULT '',
    created_at  TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS review_items (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    review_id   INTEGER NOT NULL,
    kind        TEXT NOT NULL,
    section_key TEXT DEFAULT '',
    title       TEXT DEFAULT '',
    detail      TEXT DEFAULT '',
    patch       TEXT DEFAULT '',
    applied     INTEGER DEFAULT 0
);

CREATE TABLE IF NOT EXISTS startup_log (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    machine     TEXT DEFAULT '',
    user_name   TEXT DEFAULT '',
    version     TEXT DEFAULT '',
    app_path    TEXT DEFAULT '',
    fresh       INTEGER DEFAULT 0,
    created_at  TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS self_checks (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    project_id  INTEGER NOT NULL,
    item_key    TEXT NOT NULL,
    done        INTEGER NOT NULL DEFAULT 0,
    updated_at  TEXT,
    UNIQUE(project_id, item_key)
);

CREATE TABLE IF NOT EXISTS settings (
    key   TEXT PRIMARY KEY,
    value TEXT
);
"""


# ---------- 示例项目（首次启动自带，可作为模板） ----------
SAMPLE_NAME = "示例 · 自习室座位预约"
SAMPLE_ONE_LINER = "帮图书馆自习室把「占座」变成看得见的预约：谁在哪个座位、到几点，一屏看清。"
SAMPLE_SECTIONS = {
    "demand": """给谁用
- 主要用户：每天去图书馆自习的本科生，尤其是习惯一个人占座、又怕走开座位就没了的同学。
- 次要用户：自习室管理员，负责处理长期占座和座位纠纷。
在什么场景
- 早上 8 点开门，十分钟内座位被书包和水杯占住，人中午才来。
- 想换座位的同学不知道哪个位子真的空着，只能一层层走一遍。
现在怎么凑合解决
- 靠纸条、靠水杯、靠同学之间口头约定，起冲突时没有任何依据。
- 管理员只能贴通知，没法核实谁占了多久。
麻烦在哪
- 冲突每周至少发生两三次，最后靠争吵解决。
- 空座率看不见，管理方没法判断要不要多开一个区域。""",
    "scope": """这次做什么
- 座位地图：按区域展示座位和当前状态。
- 预约：选时段占座，到点没签到自动释放。
- 签到：输入座位编号完成签到。
- 管理端：查看未签到预约、强制释放、导出使用率。
明确不做什么
- 不做支付和押金，涉及资金合规，课程作业不碰。
- 不做扫码或人脸硬件，手上没有设备。
- 不做跨校区同步，只做单馆单库。
为什么不做
- 这三项都会让工作量翻倍，而它们都不是「占座冲突」的必要条件。""",
    "structure": """一、座位模块
- 座位地图渲染，状态分空闲、已预约、使用中、维护四种。
- 按区域筛选。
二、预约模块
- 选时段、创建预约、取消预约、超时未签到自动释放。
- 同一座位同一时段只允许一条有效预约。
三、签到模块
- 输入座位编号签到，成功后状态转为使用中。
四、管理模块
- 强制释放、查看冲突记录、导出使用率。
五、AI 模块
- 组装冲突数据与周统计，调用模型生成说明文字。
- 超时或失败时降级为结构化数据展示，并给出重试入口。
模块之间怎么配合
- 预约模块写 reservations，座位模块只读状态，签到模块改状态，管理模块做统计，AI 模块只读不改数据。
- 所有状态变更走同一套校验函数，避免两个入口写出互相矛盾的数据。""",
    "ux": """界面一：座位地图（首页）
- 打开程序直接进入，默认选中一层。
- 空状态：该区域没有座位时显示「本区域还没有配置座位」，并给出去管理端的按钮。
界面二：预约面板
- 从地图点座位滑出，选时段后确认。
- 错误提示：时段冲突时在按钮下方红字写「该时段已被占用」，不弹窗打断。
界面三：签到
- 输入座位编号，回车即提交。
- 错误提示：编号不存在提示「没有这个座位号」；预约已超时提示「预约已释放，请重新预约」。
界面四：管理端
- 未签到预约列表加导出按钮。
- 空状态：没有记录时显示「当前没有未签到的预约」。
界面五：设置
- 数据库位置、导出目录、区域配置。
跳转关系
- 地图 → 预约面板 → 签到结果 → 回到地图并高亮该座位。""",
    "data": """表一 seats
- id、area（区域）、no（座位编号）、status、updated_at。
表二 reservations
- id、seat_id、user_name、start_at、end_at、status（booked / checked / cancelled / expired）、created_at。
表三 checkins
- id、reservation_id、checked_at。
表四 settings
- key、value。
表之间怎么关联
- reservations.seat_id 指向 seats.id；checkins.reservation_id 指向 reservations.id。
怎么读写
- 座位状态由 reservations 里的有效记录推导，不允许手改，避免两处数据打架。
- 每次状态变更都更新 reservations.status 并刷新 seats.updated_at。""",
    "ai_flow": """哪个环节用 AI
- 只在「预约冲突解释」和「一周使用率小结」两处调用模型。
输入输出
- 冲突解释：输入当前预约、冲突预约的时段和用户、座位编号，输出两三句中文说明。
- 使用率小结：输入一周预约数、签到数、超时释放数，输出一段可直接放进周报的话。
失败怎么处理
- 30 秒超时，超时后显示「解释生成失败，以下是原始数据」，仍然展示结构化数据，流程不断。
- 连续两次失败改为手动重试，不自动重试。
什么时候结束
- 单次交互只调一次模型，不做循环；用户关闭面板即结束。
为什么必须有 AI
- 冲突场景千变万化，规则文案穷举不完；使用率小结要按数据组织语言，模板会非常僵硬。""",
    "stack": """技术选型
- Python 3.11 + PyWebView：桌面窗口，界面用 HTML/CSS/JS 写，不用背 Electron 的体积。
- SQLite：单文件、零配置，满足「关掉再打开数据还在」。
- httpx：调模型接口，支持超时与重试。
- python-docx：导出设计文档。
- PyInstaller：打包成单个 exe。
为什么选它
- 桌面应用必须能双击运行、能读写本地文件，纯网页做不到。
备选方案
- Electron：熟悉但体积 100MB 起，课程作业不合适。
- Tkinter：体积小，但做不出座位地图这种界面。""",
    "plan": """R1 骨架
- 做：项目库、座位表、地图渲染、SQLite 建表。
- 怎么验证：新增座位后关掉程序再打开，座位还在。
R2 核心流程
- 做：预约、签到、超时释放、冲突校验。
- 怎么验证：同一座位同一时段下两次单，第二次被拦住并说明原因。
R3 AI 与交付
- 做：冲突解释、使用率小结、导出、打包、断网测试。
- 怎么验证：拔网线点解释，30 秒内给出失败提示且不影响其他操作；换一台电脑解压即用。""",
}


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


def table_names(conn=None) -> list:
    own = conn is None
    if own:
        conn = connect()
    try:
        return [
            r["name"]
            for r in conn.execute(
                "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'"
            ).fetchall()
        ]
    finally:
        if own:
            conn.close()


def _migrate(conn) -> None:
    """给老库补字段：SQLite 加列用 ALTER TABLE，加完不影响已有数据。"""
    cols = {r["name"] for r in conn.execute("PRAGMA table_info(projects)").fetchall()}
    if "is_sample" not in cols:
        conn.execute("ALTER TABLE projects ADD COLUMN is_sample INTEGER DEFAULT 0")
    if "template_from" not in cols:
        conn.execute("ALTER TABLE projects ADD COLUMN template_from INTEGER DEFAULT 0")


def _seed_sample(conn) -> None:
    """没有示例项目就建一个；用户删掉了也不再补，避免反复冒出来。"""
    row = conn.execute("SELECT COUNT(*) AS c FROM projects WHERE is_sample = 1").fetchone()
    if row["c"] > 0:
        return
    flag = conn.execute(
        "SELECT value FROM settings WHERE key = 'sample_seeded'"
    ).fetchone()
    if flag:
        return

    ts = now()
    cur = conn.execute(
        "INSERT INTO projects(name, one_liner, archived, is_sample, template_from, "
        "created_at, updated_at) VALUES(?,?,0,1,0,?,?)",
        (SAMPLE_NAME, SAMPLE_ONE_LINER, ts, ts),
    )
    pid = cur.lastrowid
    for key, _, _ in SECTIONS:
        conn.execute(
            "INSERT INTO design_sections(project_id, section_key, content, ai_generated, "
            "updated_at) VALUES(?,?,?,0,?)",
            (pid, key, SAMPLE_SECTIONS.get(key, ""), ts),
        )
    rounds = [
        (1, "骨架跑通", "项目库、座位表、地图渲染、SQLite 建表", "关掉程序再打开，座位还在", ""),
        (2, "核心流程可跑", "预约、签到、超时释放、冲突校验", "同一座位同一时段下两次单，第二次被拦住", ""),
        (3, "接 AI 并打包", "冲突解释、使用率小结、导出、打包、断网测试", "拔网线点解释，30 秒内给提示且不影响其他操作", ""),
    ]
    for rnd, goal, change, evidence, effect in rounds:
        conn.execute(
            "INSERT INTO iterations(project_id, round_no, goal, change, evidence, effect, "
            "created_at) VALUES(?,?,?,?,?,?,?)",
            (pid, rnd, goal, change, evidence, effect, ts),
        )
    conn.execute(
        "INSERT OR REPLACE INTO settings(key, value) VALUES('sample_seeded', '1')"
    )


def init_db() -> None:
    conn = connect()
    try:
        conn.executescript(SCHEMA)
        _migrate(conn)
        # 默认设置项，存在则不覆盖
        defaults = {
            "api_key": "",
            "model": "glm-4-flash",
            "base_url": "https://open.bigmodel.cn/api/paas/v4",
            "export_dir": str(Path.home() / "Documents"),
        }
        for k, v in defaults.items():
            conn.execute("INSERT OR IGNORE INTO settings(key, value) VALUES(?, ?)", (k, v))
        _seed_sample(conn)
        conn.commit()
    finally:
        conn.close()


def record_startup(version: str) -> dict:
    """每次启动记一条；第一次在这台机器上跑会被标成 fresh，用来证明安装过。"""
    conn = connect()
    try:
        prev = conn.execute("SELECT COUNT(*) AS c FROM startup_log").fetchone()["c"]
        fresh = prev == 0
        app_path = sys.executable if getattr(sys, "frozen", False) else str(
            Path(__file__).resolve().parent.parent / "app.py"
        )
        conn.execute(
            "INSERT INTO startup_log(machine, user_name, version, app_path, fresh, created_at) "
            "VALUES(?,?,?,?,?,?)",
            (
                platform.node() or "-",
                os.getenv("USERNAME") or os.getenv("USER") or "-",
                version,
                app_path,
                1 if fresh else 0,
                datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            ),
        )
        conn.commit()
        row = conn.execute(
            "SELECT * FROM startup_log ORDER BY id DESC LIMIT 1"
        ).fetchone()
        total = prev + 1
        return {"record": dict(row), "total_launches": total, "fresh": fresh}
    finally:
        conn.close()


def startup_history(limit: int = 8) -> list:
    conn = connect()
    try:
        return [
            dict(r)
            for r in conn.execute(
                "SELECT * FROM startup_log ORDER BY id DESC LIMIT ?", (limit,)
            ).fetchall()
        ]
    finally:
        conn.close()


def startup_total() -> int:
    conn = connect()
    try:
        return conn.execute("SELECT COUNT(*) AS c FROM startup_log").fetchone()["c"]
    finally:
        conn.close()
