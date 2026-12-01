# -*- coding: utf-8 -*-
"""AI 编排：控制流在代码里，模型只负责措辞与起草。"""

from . import llm, logic

# 每一栏写什么，代码固定，不由模型决定
SECTION_BRIEF = {
    "demand": "给谁用、在什么场景、解决什么麻烦、现在是怎么凑合解决的。分条写。",
    "scope": "这次做什么、明确不做什么、为什么不做。分条写。",
    "structure": "分成哪几个模块，每个模块有哪些功能，模块之间怎么配合。分条写。",
    "ux": "有哪些界面、怎么跳转、空状态和错误提示放在哪里。分条写。",
    "data": "有哪几张表、主要字段是什么、表之间怎么关联、数据怎么读写。分条写。",
    "ai_flow": "哪个环节用 AI、输入输出是什么、失败怎么处理、什么时候结束。分条写。",
    "stack": "用什么技术栈、为什么选它、备选方案是什么。分条写。",
    "plan": "三轮迭代各自的目标，以及每一轮怎么验证做成了。分条写。",
}


def status(project_id: int) -> dict:
    settings = logic.get_settings()
    answers = logic.get_answers(project_id)
    total = len(llm.QUESTIONS)
    return {
        "configured": bool((settings.get("api_key") or "").strip()),
        "model": settings.get("model", ""),
        "answers": answers,
        "answered": len(answers),
        "total": total,
        "done": len(answers) >= total,
    }


def next_question(project_id: int) -> dict:
    settings = logic.get_settings()
    project = logic.get_project(project_id)
    idx = len(logic.get_answers(project_id))
    if idx >= len(llm.QUESTIONS):
        return {"done": True}
    topic = llm.QUESTIONS[idx][1]
    text = llm.phrase_question(settings, project.get("one_liner", ""), topic)
    return {"done": False, "index": idx, "text": text}


def answer(project_id: int, text: str) -> dict:
    idx = len(logic.get_answers(project_id))
    if idx >= len(llm.QUESTIONS):
        return {"done": True}
    if not (text or "").strip():
        raise ValueError("回答不能为空")
    logic.save_answer(project_id, idx, text)
    return next_question(project_id)


def draft(project_id: int, section_key: str) -> dict:
    settings = logic.get_settings()
    if not (settings.get("api_key") or "").strip():
        raise llm.LLMError("NO_KEY", "还没有配置 API Key，可以手动填写这一栏")

    project = logic.get_project(project_id)
    section = next((s for s in project["sections"] if s["key"] == section_key), None)
    if section is None:
        raise ValueError("栏目不存在")

    answers = [
        f"问{a['question_index'] + 1}：{a['content']}"
        for a in logic.get_answers(project_id)
    ]
    others = "\n".join(
        f"【{s['title']}】{s['content'].strip()}"
        for s in project["sections"]
        if s["key"] != section_key and (s["content"] or "").strip()
    )

    text = llm.draft_section(
        settings, project, section["title"],
        SECTION_BRIEF.get(section_key, "分条写清楚，不要空话。"),
        answers, others,
    )
    logic.save_section_ai(project_id, section_key, text)
    return {"content": text}


def reset(project_id: int) -> dict:
    logic.reset_answers(project_id)
    return {"ok": True}
