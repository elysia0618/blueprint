# -*- coding: utf-8 -*-
"""设计体检：规则层扫结构问题，语义层交给模型找矛盾。

规则层能查出「空栏、太短、缺要素、跨栏对不上」这类可枚举的问题；
但「需求说要做的，和范围里明确不做的撞在一起」这种语义矛盾，
写不出通用规则，只能靠模型通读八栏。这也是 AI 在本应用里不可替代的地方。
"""

from . import llm, logic

MIN_LEN = 40

KIND_LABEL = {"conflict": "矛盾", "gap": "缺口", "advice": "建议"}
KIND_ORDER = {"conflict": 0, "gap": 1, "advice": 2}


def _item(kind, key, title, detail, patch=""):
    return {"kind": kind, "section_key": key, "title": title,
            "detail": detail, "patch": patch}


# 每一栏必须出现的关键要素：缺了就给出可直接补进去的补充文字
REQUIRED = {
    "demand": (("现在", "目前", "平时"), "没写现在是怎么凑合解决的",
               "现在的做法：\n- 目前靠口头约定和纸面记录，出问题时没有可查的依据。"),
    "scope": (("不做", "不做"), "没写明确的「不做」边界",
              "明确不做什么：\n- 不做多端同步，本期只覆盖单机单库。\n- 不做账号体系，用本机用户名区分。"),
    "structure": (("模块",), "没有按模块划分",
                  "模块划分：\n- 入口模块：负责导航与加载。\n- 业务模块：负责核心流程。\n- 记录模块：负责历史与统计。"),
    "ux": (("空", "空状态"), "没写空状态怎么显示",
           "空状态：\n- 列表为空时显示引导文字和一个新建按钮。\n- 搜索无结果时提示换关键词并给清空搜索的入口。"),
    "data": (("表",), "没写清楚有哪几张表",
             "表结构：\n- 主表：id、名称、状态、创建时间、更新时间。\n- 明细表：id、主表 id、内容、时间。\n- 设置表：key、value。"),
    "ai_flow": (("失败", "超时", "异常"), "没写 AI 失败时怎么办",
                "失败处理：\n- 30 秒超时后给出明确提示，不弹窗打断。\n- 失败时保留用户已输入的内容，可重试或改为手动填写。"),
    "stack": (("为什么", "不用", "备选"), "没写为什么选这套技术",
              "为什么选它：\n- 需要在本地读写文件并双击运行，纯网页做不到，所以用桌面方案。\n- 备选方案体积过大，课程作业不划算。"),
    "plan": (("验证", "检查", "证明"), "没写每一轮怎么验证做成了",
             "怎么验证：\n- 关掉程序再打开，数据仍在。\n- 故意断网执行一次 AI 操作，确认有提示且不丢内容。"),
}

# 判定「内容太短」时不看这几栏，它们本身就短
SHORT_SKIP = {"stack"}


def rule_scan(project: dict) -> list:
    items = []
    secs = {s["key"]: s for s in project.get("sections", [])}

    for s in project.get("sections", []):
        txt = (s.get("content") or "").strip()
        if not txt:
            items.append(_item(
                "gap", s["key"], f"「{s['title']}」还是空的",
                "这一栏没有任何内容，导出后是一页空白，评阅时会被直接看到。",
                REQUIRED.get(s["key"], ("", "", ""))[2] if s["key"] in REQUIRED else "",
            ))
            continue
        if s["key"] not in SHORT_SKIP and len(txt) < MIN_LEN:
            items.append(_item(
                "gap", s["key"], f"「{s['title']}」只有 {len(txt)} 个字",
                "字数太少，说明还没想清楚，后面实现时容易卡住。",
                "",
            ))
        elif txt.count("\n") < 2:
            items.append(_item(
                "advice", s["key"], f"「{s['title']}」没有分条",
                "整段文字读起来吃力，建议按「一、二、三」或「-」拆成条目。",
                "",
            ))

    for key, (words, title, patch) in REQUIRED.items():
        sec = secs.get(key)
        txt = (sec.get("content") or "").strip() if sec else ""
        if not txt:
            continue  # 空栏已经在上面报过，不重复
        if not any(w in txt for w in words):
            items.append(_item("gap", key, title, f"「{sec['title']}」缺这一块，补上才算完整。", patch))

    # 跨栏一致性：AI 流程里用到了 AI，功能结构里却看不到对应模块
    ai_txt = (secs.get("ai_flow", {}).get("content") or "")
    st_txt = (secs.get("structure", {}).get("content") or "")
    if ai_txt.strip() and not any(w in st_txt for w in ("AI", "模型", "智能")):
        items.append(_item(
            "conflict", "structure", "功能结构里没有 AI 模块",
            "AI 流程写了要用模型，但功能结构没把它算成一个模块，两块对不上。",
            "AI 模块：\n- 负责组装输入、调用模型、处理超时与失败。\n- 失败时降级为纯手动流程，不阻塞主流程。",
        ))

    # 迭代记录为空：设计写得再好，没有迭代痕迹也对不上「三轮以上」的要求
    if not (project.get("iterations") or []):
        items.append(_item(
            "advice", "plan", "还没有任何迭代记录",
            "迭代计划里写了三轮，但「迭代记录」一条都没有，提交前补上真实的三轮。",
            "",
        ))
    return items


def _verdict(rule_items: list, ai_items: list, err) -> str:
    total = len(rule_items) + len(ai_items)
    if not total:
        if err:
            return "规则层没有发现问题；语义层这次没跑成，跨栏矛盾可能漏检，配好 Key 再体检一次。"
        return "规则层和语义层都没有发现问题，可以导出了。"
    conflicts = sum(1 for i in rule_items + ai_items if i["kind"] == "conflict")
    parts = [f"共发现 {total} 处问题，其中矛盾 {conflicts} 处。"]
    if conflicts:
        parts.append("先改矛盾，矛盾不改，后面补什么都白补。")
    if err:
        parts.append("语义层这次没跑成，矛盾可能漏检，建议配好 Key 再体检一次。")
    return "".join(parts)


def _dedupe(ai_items: list, rule_items: list) -> list:
    """规则层已经报过的栏目，语义层重复报一遍没有意义，直接丢掉。"""
    taken = {(i["kind"], i["section_key"]) for i in rule_items}
    taken_keys = {i["section_key"] for i in rule_items if i["kind"] == "gap"}
    out = []
    for it in ai_items:
        sig = (it["kind"], it["section_key"])
        if sig in taken:
            continue
        if it["kind"] == "gap" and it["section_key"] in taken_keys:
            continue
        taken.add(sig)
        out.append(it)
    return out


def run(project_id: int) -> dict:
    project = logic.get_project(project_id)
    answers = logic.get_answers(project_id)
    settings = logic.get_settings()

    rule_items = rule_scan(project)
    ai_items = []
    err = None
    semantic_ok = False

    if not (settings.get("api_key") or "").strip():
        err = {"code": "NO_KEY",
               "message": "没有配置 API Key，这次只跑了规则层。八栏之间的语义矛盾需要 AI 判断。"}
    else:
        try:
            ai_items = _dedupe(llm.review_design(settings, project, answers), rule_items)
            semantic_ok = True
        except llm.LLMError as exc:
            err = {"code": exc.code, "message": exc.message}

    items = sorted(rule_items + ai_items, key=lambda i: KIND_ORDER.get(i["kind"], 3))
    scope = "ai" if semantic_ok else "rule"
    logic.save_review(project_id, scope, _verdict(rule_items, ai_items, err), items)

    data = logic.get_review(project_id)
    data["rule_count"] = len(rule_items)
    data["ai_count"] = len(ai_items)
    data["error"] = err
    return data


def apply(project_id: int, item_id: int) -> dict:
    item = logic.get_review_item(int(item_id))
    if item["applied"]:
        raise ValueError("这条建议已经采纳过了")
    if not (item["patch"] or "").strip():
        raise ValueError("这条建议没有可直接写入的正文，请手动改这一栏")
    key = item["section_key"]
    if not key:
        raise ValueError("这条建议不属于某一栏，请手动处理")

    project = logic.get_project(project_id)
    sec = next((s for s in project["sections"] if s["key"] == key), None)
    if sec is None:
        raise ValueError("这条建议指向的栏目不存在")

    cur = (sec["content"] or "").rstrip()
    new = (cur + "\n" if cur else "") + item["patch"].strip()
    saved = logic.save_section(project_id, key, new)
    logic.mark_review_applied(int(item_id))
    return {"section_key": key, "section_title": sec["title"],
            "content": new, "saved_at": saved["saved_at"],
            "done": saved["done"], "total": saved["total"]}
