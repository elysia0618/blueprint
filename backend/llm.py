# -*- coding: utf-8 -*-
"""模型调用层：超时、重试、错误分类。所有失败都抛 LLMError，由上层决定降级。"""

import json
import re
import time

import httpx

# 固定三问作为保底，由代码决定前三个问题问什么；第 4、5 问交给模型按缺失信息追问
QUESTIONS = [
    ("who", "这个东西具体给谁用？"),
    ("pain", "在什么时刻最麻烦？现在是怎么凑合解决的？"),
    ("scope", "这次做什么，明确不做什么？"),
]
EXTRA_QUESTIONS = 2  # 最多再追问两轮，总共不超过 5 问

SYSTEM = (
    "你是帮大学生写课程大作业设计文档的助手。"
    "只输出正文，不要开场白、不要总结句、不要 Markdown 标题。"
    "要求：具体、可执行、分条陈述；不写空话套话；"
    "不出现“赋能”“闭环”“助力”“打造”这类词；"
    "每条不超过两句话。"
)


class LLMError(Exception):
    """code: NO_KEY / AUTH / BUSY / TIMEOUT / NETWORK / FORMAT / HTTP"""

    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code
        self.message = message


def chat(settings: dict, messages: list, max_tokens: int = 700,
         temperature: float = 0.6, timeout: float = 30.0, retries: int = 1) -> str:
    key = (settings.get("api_key") or "").strip()
    if not key:
        raise LLMError("NO_KEY", "还没有配置 API Key，AI 功能暂不可用")

    base = (settings.get("base_url") or "").rstrip("/")
    model = (settings.get("model") or "glm-4-flash").strip()
    if not base:
        raise LLMError("NO_KEY", "接口地址为空，请到设置里填写")

    payload = {
        "model": model,
        "messages": messages,
        "max_tokens": max_tokens,
        "temperature": temperature,
    }
    headers = {"Authorization": "Bearer " + key, "Content-Type": "application/json"}

    last = ("HTTP", "接口返回异常")
    # httpx 的 timeout 只是单阶段超时，叠加重试会远超预期；这里给整体一个总预算
    deadline = time.monotonic() + timeout * 1.3
    for attempt in range(retries + 1):
        left = deadline - time.monotonic()
        if left <= 0.5:
            last = ("TIMEOUT", "请求超时")
            break
        try:
            resp = httpx.post(base + "/chat/completions", headers=headers,
                              json=payload, timeout=min(timeout, left))
            if resp.status_code == 200:
                try:
                    data = resp.json()
                    text = data["choices"][0]["message"]["content"].strip()
                except (ValueError, KeyError, IndexError, TypeError, AttributeError) as exc:
                    raise LLMError("FORMAT", "响应格式异常，请稍后重试") from exc
                if not text:
                    raise LLMError("HTTP", "模型返回了空内容")
                return text
            if resp.status_code in (401, 403):
                raise LLMError("AUTH", "API Key 无效或没有该模型权限")
            if resp.status_code == 429:
                last = ("BUSY", "模型访问量过大，稍后再试")
                if attempt < retries:
                    time.sleep(max(0.0, min(1.5, deadline - time.monotonic())))
                    continue
            elif resp.status_code >= 500:
                last = ("HTTP", f"服务端返回 {resp.status_code}")
                if attempt < retries:
                    time.sleep(max(0.0, min(1.0, deadline - time.monotonic())))
                    continue
            else:
                last = ("HTTP", f"接口返回 {resp.status_code}：{resp.text[:120]}")
        except httpx.TimeoutException:
            last = ("TIMEOUT", "请求超时")
        except httpx.HTTPError as exc:
            last = ("NETWORK", f"网络连接失败（{type(exc).__name__}）")
        if attempt < retries:
            time.sleep(max(0.0, min(0.8, deadline - time.monotonic())))
    raise LLMError(*last)


def _extract_array(text: str) -> list:
    """模型偶尔会带说明文字或尾逗号，这里做容错解析。"""
    start = text.find("[")
    end = text.rfind("]")
    if start == -1 or end <= start:
        raise LLMError("HTTP", "模型没有按要求返回结果列表")
    raw = text[start:end + 1]
    try:
        data = json.loads(raw)
    except json.JSONDecodeError:
        data = json.loads(re.sub(r",\s*([\]}])", r"\1", raw))
    if not isinstance(data, list):
        raise LLMError("HTTP", "模型返回格式不对")
    return data


def generate_question(settings: dict, project_name: str, one_liner: str, topic: str) -> str:
    """把项目主题放进上下文，让模型结合主题思考出下一个追问；失败退回固定问句。"""
    theme = "；".join(x for x in [project_name, one_liner] if (x or "").strip())
    if not theme:
        return topic  # 连项目名都没有时无上下文可思考，直接用固定问句
    try:
        return chat(
            settings,
            [
                {"role": "system", "content":
                 "你是设计访谈的提问者。根据用户的项目主题思考：要弄清这个项目的设计要素"
                 "「" + topic + "」，此刻最值得问用户的一个问题是什么？"
                 "要求：问题必须针对这个项目本身，具体、不空泛，可以带上项目里的具体事物；"
                 "禁止出现「课程大作业」「作业」「这门课」「待设计的项目」这类说法；"
                 "只输出这一句问句，不要解释，不超过 40 字。"},
                {"role": "user", "content":
                 f"项目主题：{theme}\n要考察的要素：{topic}\n请给出这一问："},
            ],
            max_tokens=100, temperature=0.6, timeout=15.0, retries=0,
        )
    except LLMError:
        return topic


def draft_section(settings: dict, project: dict, section_title: str,
                  section_hint: str, answers: list, others: str) -> str:
    parts = [f"项目名称：{project.get('name', '')}"]
    if project.get("one_liner"):
        parts.append(f"一句话想法：{project['one_liner']}")
    if answers:
        parts.append("已追问得到的回答：\n" + "\n".join(answers))
    if others.strip():
        parts.append("其他已填栏目（供参考，不要重复）：\n" + others[:1200])
    parts.append(f"现在要写的是「{section_title}」这一栏。要求：{section_hint}")

    return chat(
        settings,
        [{"role": "system", "content": SYSTEM},
         {"role": "user", "content": "\n\n".join(parts)}],
        max_tokens=700, temperature=0.65, timeout=30.0, retries=1,
    )


def next_followup(settings: dict, one_liner: str, qa_pairs: list) -> dict:
    """第 3 问之后，让模型判断是否还缺关键信息。失败一律按「不用再问」处理。"""
    history = "\n".join(f"问：{q}\n答：{a}" for q, a in qa_pairs)
    try:
        text = chat(
            settings,
            [
                {"role": "system", "content":
                 "你在帮学生把他提出的一个项目想法问清楚，追问必须针对这个项目本身"
                 "（可以带项目名），不要问关于课程或作业本身的问题。"
                 "判断下面的问答里是否还缺关键信息"
                 "（谁在用、什么时候用、和现有做法比强在哪、边界在哪）。"
                 "如果还缺，第一行只写 ASK，第二行写一句不超过 40 字的追问；"
                 "如果信息已经够写设计文档，只输出一行 DONE。不要输出其他内容。"},
                {"role": "user", "content":
                 f"项目想法：{one_liner or '（用户没写一句话简介，请只根据下面的问答判断，不要引用这句话）'}\n\n{history}\n\n请判断："},
            ],
            max_tokens=120, temperature=0.3, timeout=20.0, retries=0,
        )
    except LLMError:
        return {"done": True, "text": "", "degraded": True}

    lines = [ln.strip() for ln in text.strip().splitlines() if ln.strip()]
    if not lines or lines[0].upper().startswith("DONE"):
        return {"done": True, "text": "", "degraded": False}
    if lines[0].upper().startswith("ASK"):
        q = lines[1] if len(lines) > 1 else ""
        q = re.sub(r"^(追问|问题)[:：]\s*", "", q).strip()
        if not q:
            return {"done": True, "text": "", "degraded": False}
        return {"done": False, "text": q[:80], "degraded": False}
    # 模型没按格式输出，就当它给了一句追问
    return {"done": False, "text": text.strip()[:80], "degraded": False}


REVIEW_SYSTEM = (
    "你是严格但专业的产品设计评审。你会收到一份八栏设计稿。"
    "你只做三件事：找出两栏之间互相矛盾的地方（conflict）、"
    "找出某栏缺了关键要素导致后面做不下去的地方（gap）、"
    "给出可以直接粘进对应栏目的补充文字（advice）。"
    "宁少勿多：写得清楚的栏就不要提。"
    "只输出 JSON 数组，不要任何解释文字。"
)

REVIEW_TEMPLATE = """项目名称：{name}
一句话想法：{one_liner}

{sections}

{answers}

评判标准（非常重要）：
1. 只报真正会导致「实现不下去」或「两栏互相矛盾」的问题。哪一栏已经写清楚了，就不要提它。
2. 如果整体确实没有硬问题，输出空数组 []。乱提比不提更糟。
3. detail 必须指名道姓：要么指出「A 栏的某一句话说 X，B 栏却说不做 X」，要么指出「缺了哪一项要素」，不允许用「不够详细」「可以更具体」这种空话。
4. conflict 的定义很窄：A 栏明确写了要做某个功能，B 栏明确写了不做它，才算矛盾。「A 栏没提到 B 栏的东西」不算矛盾。
   反例（不要这样输出）：「范围界定说不做支付，但需求说明没提支付」——这是正常取舍，不是矛盾。
   正例：「界面导航写了一键导出报表，但范围界面的「不做」里明确写了不做报表」。
   报 conflict 时必须给 patch，给不出 patch 说明这不是真矛盾，直接不要报。
5. patch 必须是可以直接粘进该栏目的中文正文，分条写 2 到 4 条。报 conflict 和 gap 必须给 patch。
6. 空栏目已经被别人处理过，不要再报它。
7. 最多 6 条，按严重程度排序。

重点检查这几组对应关系：
- 需求说明 说要解决的麻烦，范围界定 里有没有被「不做」掉。
- 功能结构 的模块，界面导航 里有没有对应的入口；界面导航 多出来的界面，功能结构 里有没有支撑。
- AI 流程 说要调模型，功能结构 和 技术选型 里有没有对应的东西。
- 数据设计 里的表，够不够支撑 功能结构 描述的模块。
- 迭代计划 的三轮，能不能真的做出 功能结构 里的全部模块。

输出 JSON 数组，每条对象包含字段：
kind: conflict / gap / advice 三选一
section_key: 问题所属栏目，只能是 {keys} 之一
title: 一句话说清问题，不超过 24 字
detail: 具体指出是哪一句和哪一句冲突，或缺了哪个要素，不超过 80 字
patch: 可以直接补进该栏目的中文正文，2 到 4 条；advice 类可以为空串

只输出数组本身。"""


def review_design(settings: dict, project: dict, answers: list) -> list:
    """语义层体检：规则判断不了的矛盾与缺口交给模型。"""
    from .assistant import SECTION_BRIEF  # 避免循环导入

    blocks = []
    for s in project.get("sections", []):
        body = (s.get("content") or "").strip() or "（这一栏还是空的）"
        blocks.append(f"【{s['no']} {s['title']}】(section_key={s['key']})\n{body}")
    ans = "\n".join(f"问{i + 1}：{a['content']}" for i, a in enumerate(answers)) or "（无）"

    prompt = REVIEW_TEMPLATE.format(
        name=project.get("name", ""),
        one_liner=project.get("one_liner", "") or "（未填写）",
        sections="\n\n".join(blocks),
        answers="用户对追问的回答：\n" + ans,
        keys="、".join(s["key"] for s in project.get("sections", [])),
    )
    # 让模型知道每一栏本应写什么，判断「缺口」才有依据
    brief = "\n".join(f"{k}：{v}" for k, v in SECTION_BRIEF.items())
    prompt += "\n\n各栏目本应包含的要素（判断 gap 的依据）：\n" + brief

    text = chat(
        settings,
        [{"role": "system", "content": REVIEW_SYSTEM},
         {"role": "user", "content": prompt}],
        max_tokens=1600, temperature=0.25, timeout=45.0, retries=1,
    )
    raw = _extract_array(text)

    valid_keys = {s["key"] for s in project.get("sections", [])}
    titles = {s["key"]: s["title"] for s in project.get("sections", [])}
    out = []
    for item in raw[:6]:
        if not isinstance(item, dict):
            continue
        kind = str(item.get("kind", "advice")).strip().lower()
        if kind not in ("conflict", "gap", "advice"):
            kind = "advice"
        key = str(item.get("section_key", "")).strip()
        if key not in valid_keys:
            key = ""
        title = str(item.get("title", "")).strip()[:40]
        detail = str(item.get("detail", "")).strip()[:160]
        patch = str(item.get("patch", "")).strip()[:800]
        if not title and not detail:
            continue
        # 说不清怎么改的「矛盾」基本都是模型的猜测，直接丢掉，避免误导
        if kind == "conflict" and not patch:
            continue
        out.append({
            "kind": kind,
            "section_key": key,
            "section_title": titles.get(key, "整体"),
            "title": title or "需要补充",
            "detail": detail,
            "patch": patch,
        })
    return out
