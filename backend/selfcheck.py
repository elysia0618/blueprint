# -*- coding: utf-8 -*-
"""提交前自检。可自动判断的由代码算，其余由用户勾选。"""

from . import db

ITEMS = [
    ("run", "安装包能在别人的电脑上装好，1 分钟内进入主流程", "manual"),
    ("fail", "断网或接口失败时有明确提示，不崩溃，不丢已输入内容", "manual"),
    ("mod", "功能模块不少于 3 个，每个模块有独立入口", "manual"),
    ("ui", "有多个界面，列表页有空状态，调用失败有错误提示", "manual"),
    ("db", "本地数据库不少于 3 张表，关掉再打开数据还在", "auto_db"),
    ("ai", "核心流程用到了 AI，拿掉 AI 这一环流程不成立", "manual"),
    ("review", "设计体检跑过语义层，AI 给出的矛盾已逐条处理", "auto_review"),
    ("form", "不用网页/小程序/H5 交付，不是游戏，不是聊天套壳", "manual"),
    ("design", "八项设计齐全，设计稿与成品对得上", "auto_design"),
    ("scope", "计划内功能全部做完，没有假按钮，完成度对照表如实填写", "manual"),
    ("up", "和阶段作业相比，范围、设计深度、完成度有明显提升", "manual"),
    ("git", "GitHub 提交记录完整，能看到三轮以上迭代", "auto_git"),
    ("video", "演示视频 3 分钟以内，本人出声，含一次失败与恢复", "manual"),
    ("aiuse", "AI 使用说明写清 AI 做了什么、自己做了什么", "manual"),
    ("doc", "作品说明文档十个板块齐全", "manual"),
    ("explain", "能独立解释每个核心功能是怎么实现的", "manual"),
]


def _ensure() -> None:
    conn = db.connect()
    try:
        conn.execute(
            "CREATE TABLE IF NOT EXISTS self_checks ("
            "id INTEGER PRIMARY KEY AUTOINCREMENT,"
            "project_id INTEGER NOT NULL,"
            "item_key TEXT NOT NULL,"
            "done INTEGER NOT NULL DEFAULT 0,"
            "updated_at TEXT,"
            "UNIQUE(project_id, item_key))"
        )
        conn.commit()
    finally:
        conn.close()


def _manual_map(project_id: int) -> dict:
    _ensure()
    conn = db.connect()
    try:
        rows = conn.execute(
            "SELECT item_key, done FROM self_checks WHERE project_id = ?", (project_id,)
        ).fetchall()
        return {r["item_key"]: bool(r["done"]) for r in rows}
    finally:
        conn.close()


def _auto_values(project: dict) -> dict:
    table_count = len(db.table_names())
    filled = sum(1 for s in project.get("sections", []) if (s.get("content") or "").strip())
    rounds = len(project.get("iterations") or [])
    pid = project.get("id")
    reviewed = False
    if pid:
        conn = db.connect()
        try:
            row = conn.execute(
                "SELECT scope FROM reviews WHERE project_id = ? ORDER BY id DESC LIMIT 1",
                (pid,),
            ).fetchone()
            reviewed = bool(row) and row["scope"] == "ai"
        finally:
            conn.close()
    return {
        "db": table_count >= 3,
        "review": reviewed,
        "design": filled >= len(project.get("sections", [])),
        "git": rounds >= 3,
    }


def get(project_id: int, project: dict) -> dict:
    manual = _manual_map(project_id)
    auto = _auto_values(project)
    items = []
    for key, text, kind in ITEMS:
        if kind == "manual":
            done = manual.get(key, False)
            items.append({"key": key, "text": text, "done": done, "auto": False})
        else:
            done = auto.get(key, False)
            items.append({"key": key, "text": text, "done": done, "auto": True})
    passed = sum(1 for i in items if i["done"])
    return {"items": items, "passed": passed, "total": len(items)}


def set_item(project_id: int, key: str, done: bool) -> dict:
    if key not in {k for k, _, kind in ITEMS if kind == "manual"}:
        raise ValueError("该条目是自动判断的，不能手动修改")
    _ensure()
    conn = db.connect()
    try:
        conn.execute(
            "INSERT INTO self_checks(project_id, item_key, done, updated_at) VALUES(?,?,?,?) "
            "ON CONFLICT(project_id, item_key) DO UPDATE SET done=excluded.done, "
            "updated_at=excluded.updated_at",
            (project_id, key, 1 if done else 0, db.now()),
        )
        conn.commit()
    finally:
        conn.close()
    return {"ok": True}
