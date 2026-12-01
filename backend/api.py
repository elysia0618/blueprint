# -*- coding: utf-8 -*-
"""暴露给前端的接口层。前端通过 window.pywebview.api.xxx() 调用。"""

import os
from pathlib import Path

from . import assistant, exporter, llm, logic, selfcheck


def _safe(fn):
    """统一返回 {ok, data} 或 {ok:false, code, error}，避免前端拿到异常直接白屏。"""
    try:
        return {"ok": True, "data": fn()}
    except llm.LLMError as exc:
        return {"ok": False, "code": exc.code, "error": exc.message}
    except Exception as exc:  # noqa: BLE001
        return {"ok": False, "code": "ERR", "error": str(exc)}


class Api:
    # ---------- 项目 ----------
    def list_projects(self, keyword=""):
        return _safe(lambda: logic.list_projects(keyword))

    def create_project(self, name, one_liner=""):
        return _safe(lambda: logic.create_project(name, one_liner))

    def get_project(self, project_id):
        return _safe(lambda: logic.get_project(int(project_id)))

    def save_section(self, project_id, section_key, content):
        return _safe(lambda: logic.save_section(int(project_id), section_key, content))

    def rename_project(self, project_id, name):
        return _safe(lambda: logic.rename_project(int(project_id), name))

    def delete_project(self, project_id):
        return _safe(lambda: logic.delete_project(int(project_id)))

    # ---------- 迭代 ----------
    def add_iteration(self, project_id, goal, change, evidence, effect=""):
        return _safe(
            lambda: logic.add_iteration(int(project_id), goal, change, evidence, effect)
        )

    def delete_iteration(self, iteration_id):
        return _safe(lambda: logic.delete_iteration(int(iteration_id)))

    # ---------- 设置 ----------
    def get_settings(self):
        return _safe(logic.get_settings)

    def set_setting(self, key, value):
        return _safe(lambda: logic.set_setting(key, value))

    # ---------- AI ----------
    def ai_status(self, project_id):
        return _safe(lambda: assistant.status(int(project_id)))

    def ai_question(self, project_id):
        return _safe(lambda: assistant.next_question(int(project_id)))

    def ai_answer(self, project_id, text):
        return _safe(lambda: assistant.answer(int(project_id), text))

    def ai_draft(self, project_id, section_key):
        return _safe(lambda: assistant.draft(int(project_id), section_key))

    def ai_reset(self, project_id):
        return _safe(lambda: assistant.reset(int(project_id)))

    # ---------- 导出与自检 ----------
    def export_project(self, project_id, fmt):
        def _do():
            project = logic.get_project(int(project_id))
            settings = logic.get_settings()
            out_dir = (settings.get("export_dir") or "").strip()
            if not out_dir:
                out_dir = str(Path.home() / "Documents" / "蓝图导出")
            path = exporter.export(project, fmt, out_dir)
            return {"path": path}
        return _safe(_do)

    def selfcheck_get(self, project_id):
        return _safe(lambda: selfcheck.get(int(project_id), logic.get_project(int(project_id))))

    def selfcheck_set(self, project_id, key, done):
        return _safe(lambda: selfcheck.set_item(int(project_id), key, bool(done)))

    def open_folder(self, path):
        def _do():
            target = Path(path)
            folder = target.parent if target.suffix else target
            if not folder.exists():
                raise ValueError("目录不存在")
            os.startfile(str(folder))  # noqa: S606
            return {"ok": True}
        return _safe(_do)

    # ---------- 系统 ----------
    def app_info(self):
        return _safe(lambda: {"version": "0.3.0", "stage": "R3"})
