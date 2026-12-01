# -*- coding: utf-8 -*-
"""模型调用层：超时、重试、错误分类。所有失败都抛 LLMError，由上层决定降级。"""

import time

import httpx

# 固定三问，由代码决定问什么、问几轮；模型只负责把问题说得更贴切
QUESTIONS = [
    ("who", "这个东西具体给谁用？"),
    ("pain", "在什么时刻最麻烦？现在是怎么凑合解决的？"),
    ("scope", "这次做什么，明确不做什么？"),
]

SYSTEM = (
    "你是帮大学生写课程大作业设计文档的助手。"
    "只输出正文，不要开场白、不要总结句、不要 Markdown 标题。"
    "要求：具体、可执行、分条陈述；不写空话套话；"
    "不出现“赋能”“闭环”“助力”“打造”这类词；"
    "每条不超过两句话。"
)


class LLMError(Exception):
    """code: NO_KEY / AUTH / BUSY / TIMEOUT / NETWORK / HTTP"""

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
    for attempt in range(retries + 1):
        try:
            resp = httpx.post(base + "/chat/completions", headers=headers,
                              json=payload, timeout=timeout)
            if resp.status_code == 200:
                data = resp.json()
                text = data["choices"][0]["message"]["content"].strip()
                if not text:
                    raise LLMError("HTTP", "模型返回了空内容")
                return text
            if resp.status_code in (401, 403):
                raise LLMError("AUTH", "API Key 无效或没有该模型权限")
            if resp.status_code == 429:
                last = ("BUSY", "模型访问量过大，稍后再试")
                if attempt < retries:
                    time.sleep(1.5)
                    continue
            elif resp.status_code >= 500:
                last = ("HTTP", f"服务端返回 {resp.status_code}")
                if attempt < retries:
                    time.sleep(1.0)
                    continue
            else:
                last = ("HTTP", f"接口返回 {resp.status_code}：{resp.text[:120]}")
        except httpx.TimeoutException:
            last = ("TIMEOUT", "请求超时")
        except httpx.HTTPError as exc:
            last = ("NETWORK", f"网络连接失败（{type(exc).__name__}）")
        if attempt < retries:
            time.sleep(0.8)
    raise LLMError(*last)


def phrase_question(settings: dict, one_liner: str, topic: str) -> str:
    """让模型把固定问题说得更贴题；失败就退回固定文案，不阻塞流程。"""
    try:
        return chat(
            settings,
            [
                {"role": "system", "content":
                 "你把一个问题改写得更贴合用户的项目，只输出这一句问句，不要解释，不超过 40 字。"},
                {"role": "user", "content":
                 f"用户想做：{one_liner or '一个课程大作业'}\n"
                 f"要问的核心是：{topic}\n改写后只输出一句问句："},
            ],
            max_tokens=80, temperature=0.5, timeout=15.0, retries=0,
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
