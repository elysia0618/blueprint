# -*- coding: utf-8 -*-
"""评审就绪检查：核对设计方案本身是否达到可评审、可交付的状态。
可自动判断的由代码算，其余由用户勾选。只检查方案内容，
不涉及任何交付流程与提交材料。"""

from . import db

ITEMS = [
    ("design", "八栏全部填写，没有空栏", "auto_design"),
    ("iter", "迭代记录不少于 3 轮，每轮写明改动、原因与效果", "auto_iter"),
    ("review", "设计体检发现的问题全部处理（矛盾与缺口逐条采纳）", "auto_review"),
    ("goal", "01 需求说明写清目标用户与核心使用场景", "manual"),
    ("scope", "02 范围界定写明做什么、不做什么，边界清楚", "manual"),
    ("mod", "03 功能结构划分不少于 3 个模块，职责互不重叠", "manual"),
    ("ui", "04 界面导航覆盖主要页面，空状态与错误提示有交代", "manual"),
    ("data", "05 数据设计给出主要数据表与关键字段，表不少于 3 张", "manual"),
    ("tech", "06 技术选型写明选择理由，不是名词堆砌", "manual"),
    ("risk", "07 风险与对策列出至少 1 条异常或失败场景及处理方式", "manual"),
    ("ai", "方案里涉及 AI 的环节，写明它负责哪一步、失败时怎么降级", "manual"),
    ("deploy", "08 迭代计划说明目标环境与部署方式，别人拿到能按说明跑起来", "manual"),
    ("accept", "验收标准可检验，能客观判断方案做没做成", "manual"),
    ("plan", "迭代计划分轮次，每轮有明确目标与产出", "manual"),
    ("terms", "全文术语与命名一致，没有前后矛盾的表述", "manual"),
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


def _review_state(pid) -> tuple:
    """最新一次语义层体检里，AI 报出的矛盾与缺口是否都已处理完。返回 (done, 备注)。"""
    if not pid:
        return False, "还没有跑过含语义层的设计体检"
    conn = db.connect()
    try:
        row = conn.execute(
            "SELECT id FROM reviews WHERE project_id = ? AND scope = 'ai' "
            "ORDER BY id DESC LIMIT 1",
            (pid,),
        ).fetchone()
        if not row:
            return False, "还没有跑过含语义层的设计体检"
        rows = conn.execute(
            "SELECT applied FROM review_items WHERE review_id = ? "
            "AND kind IN ('conflict','gap')",
            (row["id"],),
        ).fetchall()
    finally:
        conn.close()
    if not rows:
        return True, "本次体检未发现矛盾或缺口"
    left = sum(1 for r in rows if not r["applied"])
    if left:
        return False, f"还有 {left} 条矛盾或缺口没有处理"
    return True, ""


def _auto_values(project: dict) -> dict:
    filled = sum(1 for s in project.get("sections", []) if (s.get("content") or "").strip())
    rounds = len(project.get("iterations") or [])
    review_done, review_note = _review_state(project.get("id"))
    return {
        "design": (filled >= len(project.get("sections", [])), ""),
        "iter": (rounds >= 3, ""),
        "review": (review_done, review_note),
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
            done, note = auto.get(key, (False, ""))
            if note:  # 自动判断的结果把原因一并显示出来，避免只看到一个勾
                text = f"{text}（{note}）"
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
