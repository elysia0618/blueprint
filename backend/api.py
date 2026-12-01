# -*- coding: utf-8 -*-
"""暴露给前端的接口层。前端通过 window.pywebview.api.xxx() 调用。"""

from . import logic


def _safe(fn):
    """统一返回 {ok, data} 或 {ok:false, error}，避免前端拿到异常直接白屏。"""
    try:
        return {"ok": True, "data": fn()}
    except Exception as exc:  # noqa: BLE001
        return {"ok": False, "error": str(exc)}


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

    # ---------- 系统 ----------
    def app_info(self):
        return _safe(lambda: {"version": "0.1.0", "stage": "R1"})
