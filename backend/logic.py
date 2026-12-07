# -*- coding: utf-8 -*-
"""业务逻辑：项目、设计栏、迭代记录、追问记录、完成度。"""

from . import db


def _rows(cur):
    return [dict(r) for r in cur.fetchall()]


def list_projects(keyword: str = "") -> list:
    conn = db.connect()
    try:
        sql = "SELECT * FROM projects WHERE archived = 0"
        args = []
        if keyword.strip():
            sql += " AND (name LIKE ? OR one_liner LIKE ?)"
            kw = f"%{keyword.strip()}%"
            args += [kw, kw]
        sql += " ORDER BY is_sample DESC, updated_at DESC"
        items = _rows(conn.execute(sql, args))
        for it in items:
            it["done"], it["total"] = completeness(conn, it["id"])
        return items
    finally:
        conn.close()


def has_sample() -> bool:
    """示例项目是否还在（用户删掉就不再补）。"""
    conn = db.connect()
    try:
        row = conn.execute(
            "SELECT COUNT(*) AS c FROM projects WHERE is_sample = 1"
        ).fetchone()
        return row["c"] > 0
    finally:
        conn.close()


def completeness(conn, project_id: int):
    rows = conn.execute(
        "SELECT content FROM design_sections WHERE project_id = ?", (project_id,)
    ).fetchall()
    done = sum(1 for r in rows if (r["content"] or "").strip())
    return done, len(db.SECTIONS)


def create_project(name: str, one_liner: str = "", template_id: int = 0) -> dict:
    name = (name or "").strip()
    if not name:
        raise ValueError("项目名称不能为空")
    conn = db.connect()
    try:
        ts = db.now()
        src = {}
        if template_id:
            src = {
                r["section_key"]: r["content"]
                for r in conn.execute(
                    "SELECT section_key, content FROM design_sections WHERE project_id = ?",
                    (int(template_id),),
                ).fetchall()
            }
        cur = conn.execute(
            "INSERT INTO projects(name, one_liner, archived, is_sample, template_from, "
            "created_at, updated_at) VALUES(?,?,0,0,?,?,?)",
            (name, one_liner.strip(), int(template_id or 0), ts, ts),
        )
        pid = cur.lastrowid
        for key, _, _ in db.SECTIONS:
            conn.execute(
                "INSERT INTO design_sections(project_id, section_key, content, updated_at) "
                "VALUES(?,?,?,?)",
                (pid, key, src.get(key, ""), ts),
            )
        conn.commit()
        return get_project(pid)
    finally:
        conn.close()


def get_project(project_id: int) -> dict:
    conn = db.connect()
    try:
        row = conn.execute("SELECT * FROM projects WHERE id = ?", (project_id,)).fetchone()
        if not row:
            raise ValueError("项目不存在")
        proj = dict(row)
        secs = _rows(
            conn.execute(
                "SELECT section_key, content, ai_generated, updated_at "
                "FROM design_sections WHERE project_id = ?",
                (project_id,),
            )
        )
        by_key = {s["section_key"]: s for s in secs}
        proj["sections"] = [
            {
                "key": key,
                "no": no,
                "title": title,
                "content": by_key.get(key, {}).get("content", ""),
                "ai_generated": by_key.get(key, {}).get("ai_generated", 0),
            }
            for key, no, title in db.SECTIONS
        ]
        proj["done"], proj["total"] = completeness(conn, project_id)
        proj["iterations"] = _rows(
            conn.execute(
                "SELECT * FROM iterations WHERE project_id = ? ORDER BY round_no",
                (project_id,),
            )
        )
        return proj
    finally:
        conn.close()


def save_section(project_id: int, section_key: str, content: str) -> dict:
    conn = db.connect()
    try:
        ts = db.now()
        cur = conn.execute(
            "UPDATE design_sections SET content = ?, updated_at = ? "
            "WHERE project_id = ? AND section_key = ?",
            (content, ts, project_id, section_key),
        )
        if cur.rowcount == 0:  # 栏目已被删或 key 不对，不能假装保存成功
            return {"ok": False, "error": "未找到该栏目，请刷新后重试"}
        conn.execute("UPDATE projects SET updated_at = ? WHERE id = ?", (ts, project_id))
        conn.commit()
        done, total = completeness(conn, project_id)
        return {"saved_at": ts, "done": done, "total": total}
    finally:
        conn.close()


def clear_section(project_id: int, section_key: str) -> dict:
    """清空单栏。清空前的内容不再保留，所以前端必须二次确认。"""
    return save_section(project_id, section_key, "")


def rename_project(project_id: int, name: str) -> None:
    name = (name or "").strip()
    if not name:
        raise ValueError("项目名称不能为空")
    conn = db.connect()
    try:
        conn.execute(
            "UPDATE projects SET name = ?, updated_at = ? WHERE id = ?",
            (name, db.now(), project_id),
        )
        conn.commit()
    finally:
        conn.close()


def delete_project(project_id: int) -> None:
    conn = db.connect()
    try:
        conn.execute("DELETE FROM design_sections WHERE project_id = ?", (project_id,))
        conn.execute("DELETE FROM iterations WHERE project_id = ?", (project_id,))
        conn.execute("DELETE FROM ai_sessions WHERE project_id = ?", (project_id,))
        conn.execute("DELETE FROM review_items WHERE review_id IN "
                     "(SELECT id FROM reviews WHERE project_id = ?)", (project_id,))
        conn.execute("DELETE FROM reviews WHERE project_id = ?", (project_id,))
        conn.execute("DELETE FROM self_checks WHERE project_id = ?", (project_id,))
        conn.execute("DELETE FROM projects WHERE id = ?", (project_id,))
        conn.commit()
    finally:
        conn.close()


def add_iteration(project_id: int, goal: str, change: str, evidence: str, effect: str = "") -> dict:
    conn = db.connect()
    try:
        row = conn.execute(
            "SELECT COALESCE(MAX(round_no), 0) AS m FROM iterations WHERE project_id = ?",
            (project_id,),
        ).fetchone()
        rnd = row["m"] + 1
        conn.execute(
            "INSERT INTO iterations(project_id, round_no, goal, change, evidence, effect, created_at) "
            "VALUES(?,?,?,?,?,?,?)",
            (project_id, rnd, goal.strip(), change.strip(), evidence.strip(), effect.strip(), db.now()),
        )
        conn.execute("UPDATE projects SET updated_at = ? WHERE id = ?", (db.now(), project_id))
        conn.commit()
        return {"round_no": rnd}
    finally:
        conn.close()


def delete_iteration(iteration_id: int) -> None:
    conn = db.connect()
    try:
        conn.execute("DELETE FROM iterations WHERE id = ?", (iteration_id,))
        conn.commit()
    finally:
        conn.close()


def get_settings() -> dict:
    conn = db.connect()
    try:
        rows = conn.execute("SELECT key, value FROM settings").fetchall()
        return {r["key"]: r["value"] for r in rows}
    finally:
        conn.close()


# ---------- AI 追问记录 ----------
def get_answers(project_id: int) -> list:
    conn = db.connect()
    try:
        rows = conn.execute(
            "SELECT question_index, content FROM ai_sessions "
            "WHERE project_id = ? AND role = 'answer' ORDER BY question_index",
            (project_id,),
        ).fetchall()
        return [dict(r) for r in rows]
    finally:
        conn.close()


def save_answer(project_id: int, index: int, content: str) -> None:
    conn = db.connect()
    try:
        conn.execute(
            "DELETE FROM ai_sessions WHERE project_id = ? AND role = 'answer' "
            "AND question_index = ?",
            (project_id, index),
        )
        conn.execute(
            "INSERT INTO ai_sessions(project_id, section_key, question_index, role, content, "
            "created_at) VALUES(?,?,?,?,?,?)",
            (project_id, "", index, "answer", content.strip(), db.now()),
        )
        conn.commit()
    finally:
        conn.close()


def get_question(project_id: int, index: int) -> str:
    """取已生成的第 index 问，没有就返回空串。"""
    conn = db.connect()
    try:
        row = conn.execute(
            "SELECT content FROM ai_sessions WHERE project_id = ? AND role = 'question' "
            "AND question_index = ?",
            (project_id, index),
        ).fetchone()
        return row["content"] if row else ""
    finally:
        conn.close()


def save_question(project_id: int, index: int, text: str) -> None:
    conn = db.connect()
    try:
        conn.execute(
            "DELETE FROM ai_sessions WHERE project_id = ? AND role = 'question' "
            "AND question_index = ?",
            (project_id, index),
        )
        conn.execute(
            "INSERT INTO ai_sessions(project_id, section_key, question_index, role, content, "
            "created_at) VALUES(?,?,?,?,?,?)",
            (project_id, "", index, "question", text.strip(), db.now()),
        )
        conn.commit()
    finally:
        conn.close()


def reset_answers(project_id: int) -> None:
    conn = db.connect()
    try:
        conn.execute(
            "DELETE FROM ai_sessions WHERE project_id = ? AND role IN ('answer','question')",
            (project_id,),
        )
        conn.commit()
    finally:
        conn.close()


def save_section_ai(project_id: int, section_key: str, content: str) -> None:
    conn = db.connect()
    try:
        ts = db.now()
        conn.execute(
            "UPDATE design_sections SET content = ?, ai_generated = 1, updated_at = ? "
            "WHERE project_id = ? AND section_key = ?",
            (content, ts, project_id, section_key),
        )
        conn.execute("UPDATE projects SET updated_at = ? WHERE id = ?", (ts, project_id))
        conn.commit()
    finally:
        conn.close()


def set_setting(key: str, value: str) -> None:
    conn = db.connect()
    try:
        conn.execute(
            "INSERT INTO settings(key, value) VALUES(?, ?) "
            "ON CONFLICT(key) DO UPDATE SET value = excluded.value",
            (key, value),
        )
        conn.commit()
    finally:
        conn.close()


# ---------- 设计体检记录 ----------
def save_review(project_id: int, scope: str, verdict: str, items: list) -> int:
    conn = db.connect()
    try:
        ts = db.now()
        # 重体检会删掉旧条目，先把「已采纳」按 (栏目, 标题) 记下来，新条目命中就沿用
        applied_map = {}
        for r in conn.execute(
            "SELECT i.section_key, i.title, i.applied FROM review_items i "
            "JOIN reviews v ON v.id = i.review_id WHERE v.project_id = ?",
            (project_id,),
        ).fetchall():
            if r["applied"]:
                applied_map[(r["section_key"], r["title"])] = 1
        conn.execute("DELETE FROM review_items WHERE review_id IN "
                     "(SELECT id FROM reviews WHERE project_id = ?)", (project_id,))
        conn.execute("DELETE FROM reviews WHERE project_id = ?", (project_id,))
        cur = conn.execute(
            "INSERT INTO reviews(project_id, scope, verdict, created_at) VALUES(?,?,?,?)",
            (project_id, scope, verdict, ts),
        )
        rid = cur.lastrowid
        for it in items:
            section_key = it.get("section_key", "")
            title = it.get("title", "")
            conn.execute(
                "INSERT INTO review_items(review_id, kind, section_key, title, detail, patch, "
                "applied) VALUES(?,?,?,?,?,?,?)",
                (
                    rid,
                    it.get("kind", "advice"),
                    section_key,
                    title,
                    it.get("detail", ""),
                    it.get("patch", ""),
                    applied_map.get((section_key, title), 0),
                ),
            )
        conn.commit()
        return rid
    finally:
        conn.close()


def get_review(project_id: int) -> dict:
    conn = db.connect()
    try:
        row = conn.execute(
            "SELECT * FROM reviews WHERE project_id = ? ORDER BY id DESC LIMIT 1",
            (project_id,),
        ).fetchone()
        if not row:
            return {"exists": False, "items": []}
        items = _rows(
            conn.execute(
                "SELECT * FROM review_items WHERE review_id = ? ORDER BY id", (row["id"],)
            )
        )
        return {
            "exists": True,
            "scope": row["scope"],
            "verdict": row["verdict"],
            "created_at": row["created_at"],
            "items": items,
            "open_items": sum(1 for i in items if not i["applied"]),
        }
    finally:
        conn.close()


def get_review_item(item_id: int) -> dict:
    conn = db.connect()
    try:
        row = conn.execute("SELECT * FROM review_items WHERE id = ?", (item_id,)).fetchone()
        if not row:
            raise ValueError("这条建议已不存在，请重新体检")
        return dict(row)
    finally:
        conn.close()


def mark_review_applied(item_id: int) -> None:
    conn = db.connect()
    try:
        conn.execute("UPDATE review_items SET applied = 1 WHERE id = ?", (item_id,))
        conn.commit()
    finally:
        conn.close()
