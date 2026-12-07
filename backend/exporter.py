# -*- coding: utf-8 -*-
"""导出：把项目导出成 docx 或 markdown。"""

import re
from datetime import datetime
from pathlib import Path

from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml.ns import qn
from docx.shared import Cm, Pt, RGBColor

CN = "微软雅黑"
RESERVED = {"CON", "PRN", "AUX", "NUL"} | {f"COM{i}" for i in range(1, 10)} | {
    f"LPT{i}" for i in range(1, 10)}


def _safe_name(name: str) -> str:
    """清洗成 Windows 能接受的文件名：非法字符、保留名、结尾的点和空格、超长都要处理。"""
    s = re.sub(r'[\\/:*?"<>|\r\n\t]', "_", name or "")
    s = re.sub(r"\s+", " ", s).strip().rstrip(". ").strip()
    if len(s) > 80:
        s = s[:80].rstrip(". ").strip()
    s = s or "未命名项目"
    # 设备名不分大小写，也不允许带扩展名出现（如 CON.txt），这里统一加下划线绕开
    if s.split(".")[0].strip().upper() in RESERVED:
        s = "_" + s
    return s


def _norm(text: str) -> str:
    """统一换行，避免 Word 里出现多余空行。"""
    return (text or "").replace("\r\n", "\n").replace("\r", "\n")


def _review_md(review) -> list:
    """把设计体检结论写成 markdown 附录。没有体检记录就返回空。"""
    if not review or not review.get("exists"):
        return []
    scope = "含语义层" if review.get("scope") == "ai" else "仅规则层"
    out = ["## 附录：设计体检结论", ""]
    out.append(f"- 结论：{review.get('verdict') or '—'}")
    out.append(f"- 范围：{scope}")
    out.append(f"- 时间：{review.get('created_at') or '—'}")
    out.append("")
    for it in review.get("items") or []:
        mark = "已处理" if it.get("applied") else "未处理"
        out.append(
            f"- [{it.get('kind')}] {it.get('section_key')} {it.get('title')}"
            f"（{mark}）：{it.get('detail') or ''}"
        )
    out.append("")
    return out


def _review_docx(doc, review) -> None:
    """把设计体检结论写成 Word 附录。没有体检记录就不写。"""
    if not review or not review.get("exists"):
        return
    scope = "含语义层" if review.get("scope") == "ai" else "仅规则层"
    h = doc.add_paragraph()
    h.paragraph_format.space_before = Pt(18)
    rr = h.add_run("附录：设计体检结论")
    rr.font.size = Pt(13)
    rr.bold = True
    rr.font.color.rgb = RGBColor(0x1E, 0x4E, 0x79)
    rr._element.get_or_add_rPr().get_or_add_rFonts().set(qn("w:eastAsia"), CN)

    meta = doc.add_paragraph()
    mr = meta.add_run(
        f"结论：{review.get('verdict') or '—'}　"
        f"范围：{scope}　时间：{review.get('created_at') or '—'}"
    )
    mr.font.size = Pt(9.5)
    mr.font.color.rgb = RGBColor(0x55, 0x5E, 0x6B)
    mr._element.get_or_add_rPr().get_or_add_rFonts().set(qn("w:eastAsia"), CN)

    for it in review.get("items") or []:
        mark = "已处理" if it.get("applied") else "未处理"
        bp = doc.add_paragraph()
        bp.paragraph_format.space_after = Pt(1)
        br = bp.add_run(
            f"[{it.get('kind')}] {it.get('section_key')} {it.get('title')}"
            f"（{mark}）：{it.get('detail') or ''}"
        )
        br.font.size = Pt(10)
        br._element.get_or_add_rPr().get_or_add_rFonts().set(qn("w:eastAsia"), CN)


def to_markdown(project: dict, review=None) -> str:
    lines = [f"# {project['name']}", ""]
    if project.get("one_liner"):
        lines += [f"> {project['one_liner']}", ""]
    lines += [f"生成时间：{datetime.now().strftime('%Y-%m-%d %H:%M')}", ""]

    for s in project.get("sections", []):
        lines += [f"## {s['no']} {s['title']}", ""]
        content = _norm(s.get("content")).strip()
        lines += [content if content else "（未填写）", ""]

    its = project.get("iterations") or []
    if its:
        lines += ["## 迭代记录", ""]
        for it in its:
            lines.append(f"### R{it['round_no']} {it.get('goal', '')}")
            lines.append(f"- 改动：{it.get('change') or '—'}")
            lines.append(f"- 依据：{it.get('evidence') or '—'}")
            if it.get("effect"):
                lines.append(f"- 效果：{it['effect']}")
            lines.append("")

    lines += _review_md(review)
    return "\n".join(lines)


def to_docx(project: dict, path: Path, review=None) -> None:
    doc = Document()
    st = doc.styles["Normal"]
    st.font.name = CN
    st.font.size = Pt(10.5)
    st.element.get_or_add_rPr().get_or_add_rFonts().set(qn("w:eastAsia"), CN)
    for sec in doc.sections:
        sec.top_margin = Cm(2.2)
        sec.bottom_margin = Cm(2.2)
        sec.left_margin = Cm(2.4)
        sec.right_margin = Cm(2.4)

    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    r = p.add_run(project["name"])
    r.font.name = CN
    r.font.size = Pt(20)
    r.bold = True
    r._element.get_or_add_rPr().get_or_add_rFonts().set(qn("w:eastAsia"), CN)

    if project.get("one_liner"):
        p = doc.add_paragraph()
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        r = p.add_run(project["one_liner"])
        r.font.size = Pt(10)
        r.font.color.rgb = RGBColor(0x55, 0x5E, 0x6B)
        r._element.get_or_add_rPr().get_or_add_rFonts().set(qn("w:eastAsia"), CN)

    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    r = p.add_run("导出时间：" + datetime.now().strftime("%Y-%m-%d %H:%M"))
    r.font.size = Pt(9)
    r.font.color.rgb = RGBColor(0x7A, 0x80, 0x89)
    r._element.get_or_add_rPr().get_or_add_rFonts().set(qn("w:eastAsia"), CN)

    for s in project.get("sections", []):
        h = doc.add_paragraph()
        h.paragraph_format.space_before = Pt(14)
        rr = h.add_run(f"{s['no']}  {s['title']}")
        rr.font.size = Pt(13)
        rr.bold = True
        rr.font.color.rgb = RGBColor(0x1E, 0x4E, 0x79)
        rr._element.get_or_add_rPr().get_or_add_rFonts().set(qn("w:eastAsia"), CN)

        content = _norm(s.get("content")).strip()
        for line in (content if content else "（未填写）").split("\n"):
            bp = doc.add_paragraph()
            bp.paragraph_format.space_after = Pt(2)
            bp.paragraph_format.line_spacing = 1.5
            br = bp.add_run(line)
            br.font.size = Pt(10.5)
            br._element.get_or_add_rPr().get_or_add_rFonts().set(qn("w:eastAsia"), CN)

    its = project.get("iterations") or []
    if its:
        h = doc.add_paragraph()
        h.paragraph_format.space_before = Pt(18)
        rr = h.add_run("迭代记录")
        rr.font.size = Pt(13)
        rr.bold = True
        rr.font.color.rgb = RGBColor(0x1E, 0x4E, 0x79)
        rr._element.get_or_add_rPr().get_or_add_rFonts().set(qn("w:eastAsia"), CN)

        for it in its:
            hp = doc.add_paragraph()
            hp.paragraph_format.space_before = Pt(8)
            hr = hp.add_run(f"R{it['round_no']}  {it.get('goal', '')}")
            hr.bold = True
            hr.font.size = Pt(11)
            hr._element.get_or_add_rPr().get_or_add_rFonts().set(qn("w:eastAsia"), CN)
            for label, val in (("改动", it.get("change")), ("依据", it.get("evidence")),
                               ("效果", it.get("effect"))):
                if not val:
                    continue
                bp = doc.add_paragraph()
                bp.paragraph_format.space_after = Pt(1)
                bp.paragraph_format.left_indent = Cm(0.5)
                br = bp.add_run(f"{label}：{val}")
                br.font.size = Pt(10)
                br._element.get_or_add_rPr().get_or_add_rFonts().set(qn("w:eastAsia"), CN)

    _review_docx(doc, review)
    doc.save(str(path))


def export(project: dict, fmt: str, out_dir: str, review=None) -> str:
    folder = Path(out_dir).expanduser()
    if not folder.exists():
        try:
            folder.mkdir(parents=True, exist_ok=True)
        except OSError as exc:
            raise ValueError(f"导出目录不可用：{exc}") from exc

    base = _safe_name(project["name"]) + "_设计文档"
    if fmt == "md":
        path = folder / (base + ".md")
        path.write_text(to_markdown(project, review), encoding="utf-8")
    else:
        path = folder / (base + ".docx")
        to_docx(project, path, review)

    if not path.exists() or path.stat().st_size == 0:
        raise ValueError("导出失败：文件没有写入成功，请检查目录权限")
    return str(path)
