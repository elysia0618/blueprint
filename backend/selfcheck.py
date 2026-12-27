# -*- coding: utf-8 -*-
"""定稿检查：前三项程序自动判断；其余检查项由模型照这个项目的主题现生成。
不同主题的项目会得到不同的检查项，模型不可用时退回一套通用检查项。"""

import json

from . import db, llm

AUTO_ITEMS = [
    ("design", "八个部分都写完了，没有空栏"),
    ("iter", "每轮修改都记了改动、原因和效果"),
    ("review", "设计体检挑出的问题都处理完了"),
]

# 没配 API Key 或模型失败时的保底：只提方案内容，不带任何数字门槛
FALLBACK_ITEMS = [
    "01 需求说明：写清了给谁用、在什么场景下用",
    "02 范围界定：哪些做、哪些不做，边界讲明白了",
    "03 功能结构：分成几块、每块管什么，看得懂",
    "04 界面导航：页面怎么走，空着和出错时显示什么有交代",
    "05 数据设计：方案要记的信息都有地方放",
    "06 AI 流程：用到 AI 的地方说清它帮哪一步、失败怎么兜底",
    "07 技术选型：每样选型都有理由",
    "08 迭代计划：往后怎么推进写成了具体步骤，照着能开始做",
]

CHECK_SYSTEM = (
    "你在帮用户在他把一份方案定稿拿去用之前，出一份只针对这个方案的检查单。"
    "要求：每条都必须结合方案里的具体事物来说（像器材、预约、登记这类方案里真实出现的东西），"
    "换个方案就不适用；只检查方案内容本身，"
    "不涉及课程、作业、评分、交付、安装这些事；"
    "不带「不少于」「几个模块」这种数字门槛，也不说教；"
    "每条一句话不超过 30 字，问「什么写清楚没有、交代没有」。"
    "示例（是别的方案的，仅示范口吻）：「预约了没去签到，座位怎么释放写清楚了吗」。"
    "只输出 JSON 字符串数组，不要解释。"
)

CHECK_TEMPLATE = """项目名称：{name}
一句话想法：{one_liner}

{sections}

请照这个方案本身出 6 到 8 条定稿检查项："""


def _ensure() -> None:
    conn = db.connect()
    try:
        conn.execute(
            "CREATE TABLE IF NOT EXISTS checklists ("
            "project_id INTEGER PRIMARY KEY,"
            "items_json TEXT NOT NULL,"
            "created_at TEXT)"
        )
        conn.commit()
    finally:
        conn.close()


def _load(project_id: int):
    _ensure()
    conn = db.connect()
    try:
        row = conn.execute(
            "SELECT items_json FROM checklists WHERE project_id = ?", (project_id,)
        ).fetchone()
    finally:
        conn.close()
    if not row:
        return None
    try:
        data = json.loads(row["items_json"])
        if isinstance(data, list) and data and all(
            isinstance(x, dict) and (x.get("text") or "").strip() for x in data
        ):
            return data
    except ValueError:
        pass
    return None


def _save(project_id: int, items: list) -> None:
    _ensure()
    conn = db.connect()
    try:
        conn.execute(
            "INSERT INTO checklists(project_id, items_json, created_at) VALUES(?,?,?) "
            "ON CONFLICT(project_id) DO UPDATE SET items_json=excluded.items_json, "
            "created_at=excluded.created_at",
            (project_id, json.dumps(items, ensure_ascii=False), db.now()),
        )
        conn.commit()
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
    iter_note = "" if rounds >= 3 else f"现在记了 {rounds} 轮，一般改满三轮才算打磨到位"
    return {
        "design": (filled >= len(project.get("sections", [])), ""),
        "iter": (rounds >= 3, iter_note),
        "review": (review_done, review_note),
    }


def generate(project_id: int, project: dict, settings: dict) -> dict:
    """照项目主题生成检查项；重新生成会清掉之前打的勾。失败抛 LLMError。"""
    blocks = []
    for s in project.get("sections", []):
        body = (s.get("content") or "").strip() or "（还没写）"
        blocks.append(f"【{s['no']} {s['title']}】\n{body[:400]}")
    prompt = CHECK_TEMPLATE.format(
        name=project.get("name", ""),
        one_liner=project.get("one_liner", "") or "（未填写）",
        sections="\n\n".join(blocks),
    )
    text = llm.chat(
        settings,
        [{"role": "system", "content": CHECK_SYSTEM},
         {"role": "user", "content": prompt}],
        max_tokens=600, temperature=0.4, timeout=30.0, retries=1,
    )
    raw = llm._extract_array(text)
    items = []
    for x in raw:
        if isinstance(x, str) and x.strip():
            items.append({"text": x.strip()[:40], "done": False})
    if len(items) < 4:
        raise llm.LLMError("HTTP", "模型给出的检查项太少，已保留原来的检查项")
    _save(project_id, items[:9])
    return get(project_id, project)


def get(project_id: int, project: dict) -> dict:
    stored = _load(project_id)
    if stored is None:
        manual = [{"text": t, "done": False} for t in FALLBACK_ITEMS]
        source = "fallback"
    else:
        manual = stored
        source = "ai"
    auto = _auto_values(project)
    items = []
    for key, text in AUTO_ITEMS:
        done, note = auto.get(key, (False, ""))
        if note:  # 自动判断的结果把原因一并显示出来，避免只看到一个勾
            text = f"{text}（{note}）"
        items.append({"key": key, "text": text, "done": done, "auto": True})
    for i, it in enumerate(manual):
        items.append({"key": f"g{i}", "text": it["text"], "done": bool(it["done"]), "auto": False})
    passed = sum(1 for i in items if i["done"])
    return {"items": items, "passed": passed, "total": len(items),
            "generated": source == "ai", "source": source}


def set_item(project_id: int, key: str, done: bool) -> dict:
    if key in {k for k, _ in AUTO_ITEMS}:
        raise ValueError("这条是程序自动判断的，不能手动修改")
    if not (key.startswith("g") and key[1:].isdigit()):
        raise ValueError("没有这条检查项")
    stored = _load(project_id)
    if stored is None:
        stored = [{"text": t, "done": False} for t in FALLBACK_ITEMS]
    idx = int(key[1:])
    if idx >= len(stored):
        raise ValueError("没有这条检查项")
    stored[idx]["done"] = bool(done)
    _save(project_id, stored)
    return {"ok": True}
