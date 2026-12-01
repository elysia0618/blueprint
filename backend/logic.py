# -*- coding: utf-8 -*-
"""业务逻辑：项目、设计栏、迭代记录、完成度。"""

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
        sql += " ORDER BY updated_at DESC"
        items = _rows(conn.execute(sql, args))
        for it in items:
            it["done"], it["total"] = completeness(conn, it["id"])
        return items
    finally:
        conn.close()


def completeness(conn, project_id: int):
    rows = conn.execute(
        "SELECT content FROM design_sections WHERE project_id = ?", (project_id,)
    ).fetchall()
    done = sum(1 for r in rows if (r["content"] or "").strip())
    return done, len(db.SECTIONS)


def create_project(name: str, one_liner: str = "") -> dict:
    name = (name or "").strip()
    if not name:
        raise ValueError("项目名称不能为空")
    conn = db.connect()
    try:
        ts = db.now()
        cur = conn.execute(
            "INSERT INTO projects(name, one_liner, created_at, updated_at) VALUES(?,?,?,?)",
            (name, one_liner.strip(), ts, ts),
        )
        pid = cur.lastrowid
        for key, _, _ in db.SECTIONS:
            conn.execute(
                "INSERT INTO design_sections(project_id, section_key, content, updated_at) "
                "VALUES(?,?,?,?)",
                (pid, key, "", ts),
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
        conn.execute(
            "UPDATE design_sections SET content = ?, updated_at = ? "
            "WHERE project_id = ? AND section_key = ?",
            (content, ts, project_id, section_key),
        )
        conn.execute("UPDATE projects SET updated_at = ? WHERE id = ?", (ts, project_id))
        conn.commit()
        done, total = completeness(conn, project_id)
        return {"saved_at": ts, "done": done, "total": total}
    finally:
        conn.close()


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


def reset_answers(project_id: int) -> None:
    conn = db.connect()
    try:
        conn.execute(
            "DELETE FROM ai_sessions WHERE project_id = ? AND role = 'answer'", (project_id,)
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
