# -*- coding: utf-8 -*-
"""暴露给前端的接口层。前端通过 window.pywebview.api.xxx() 调用。"""

import os
import platform
import sys
from pathlib import Path

from . import assistant, db, exporter, llm, logic, review, selfcheck

VERSION = "0.7.0"
STAGE = "R10"


def _safe(fn):
    """统一返回 {ok, data} 或 {ok:false, code, error}，避免前端拿到异常直接白屏。"""
    try:
        return {"ok": True, "data": fn()}
    except llm.LLMError as exc:
        return {"ok": False, "code": exc.code, "error": exc.message}
    except Exception as exc:  # noqa: BLE001
        return {"ok": False, "code": "ERR", "error": str(exc)}


def _review_of(project_id):
    """取最新一次体检结论，用于导出附录；取不到就当作没有。"""
    try:
        return logic.get_review(int(project_id))
    except Exception:  # noqa: BLE001
        return None


class Api:
    # ---------- 项目 ----------
    def list_projects(self, keyword=""):
        return _safe(lambda: logic.list_projects(keyword))

    def create_project(self, name, one_liner="", template_id=0):
        return _safe(lambda: logic.create_project(name, one_liner, template_id))

    def get_project(self, project_id):
        return _safe(lambda: logic.get_project(int(project_id)))

    def save_section(self, project_id, section_key, content):
        def _do():
            result = logic.save_section(int(project_id), section_key, content)
            if isinstance(result, dict) and result.get("ok") is False:
                raise ValueError(result.get("error") or "保存失败，请刷新后重试")
            return result

        return _safe(_do)

    def clear_section(self, project_id, section_key):
        return _safe(lambda: logic.clear_section(int(project_id), section_key))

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

    # ---------- 设计体检 ----------
    def review_run(self, project_id):
        return _safe(lambda: review.run(int(project_id)))

    def review_get(self, project_id):
        return _safe(lambda: logic.get_review(int(project_id)))

    def review_apply(self, project_id, item_id):
        return _safe(lambda: review.apply(int(project_id), int(item_id)))

    # ---------- 导出与自检 ----------
    def export_project(self, project_id, fmt):
        def _do():
            project = logic.get_project(int(project_id))
            settings = logic.get_settings()
            out_dir = (settings.get("export_dir") or "").strip()
            if not out_dir:
                out_dir = str(Path.home() / "Documents" / "蓝图导出")
            path = exporter.export(project, fmt, out_dir, _review_of(project_id))
            return {"path": path}
        return _safe(_do)

    def selfcheck_get(self, project_id):
        return _safe(lambda: selfcheck.get(int(project_id), logic.get_project(int(project_id))))

    def selfcheck_generate(self, project_id):
        def _do():
            return selfcheck.generate(
                int(project_id), logic.get_project(int(project_id)), logic.get_settings()
            )
        return _safe(_do)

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
        def _do():
            starts = db.startup_history(6)
            total = db.startup_total()
            return {
                "version": VERSION,
                "stage": STAGE,
                "python": platform.python_version(),
                "os": f"{platform.system()} {platform.release()}",
                "machine": platform.node() or "-",
                "user": os.getenv("USERNAME") or "-",
                "frozen": bool(getattr(sys, "frozen", False)),
                "data_dir": str(db.data_dir()),
                "db_path": str(db.DB_PATH),
                "tables": db.table_names(),
                "has_sample": logic.has_sample(),
                "starts": starts,
                "this_fresh": total <= 1,
                "total_launches": total,
            }
        return _safe(_do)

    def export_install_record(self):
        """把启动记录写成文本，便于贴进《安装验证记录表》或截图佐证。"""
        def _do():
            info = self.app_info()
            if not info.get("ok"):
                raise ValueError(info.get("error", "读取应用信息失败"))
            d = info["data"]
            lines = [
                "蓝图 · 大作业设计工作台 —— 安装验证记录",
                "=" * 44,
                f"程序版本：{d['version']}（{d['stage']}）",
                f"打包运行：{'是（exe）' if d['frozen'] else '否（源码）'}",
                f"操作系统：{d['os']}",
                f"Python：{d['python']}",
                f"计算机名：{d['machine']}",
                f"登录用户：{d['user']}",
                f"数据目录：{d['data_dir']}",
                f"数据库文件：{d['db_path']}",
                f"数据库表（{len(d['tables'])} 张）：{', '.join(d['tables'])}",
                f"本机累计启动：{d['total_launches']} 次",
                "",
                "启动记录（最新在前）：",
            ]
            for r in d["starts"]:
                mark = "首次启动" if r["fresh"] else "再次启动"
                lines.append(
                    f"  [{mark}] {r['created_at']}  {r['machine']}  {r['user_name']}  v{r['version']}"
                )
            lines += [
                "",
                "说明：把本文件在这台电脑上导出，即为「在本机安装并成功运行过」的证明；",
                "换一台电脑运行，会出现一条新的「首次启动」记录，可作为安装验证的依据。",
            ]
            out = db.data_dir() / "安装验证记录.txt"
            out.write_text("\n".join(lines), encoding="utf-8")
            os.startfile(str(out.parent))  # noqa: S606
            return {"path": str(out)}
        return _safe(_do)
