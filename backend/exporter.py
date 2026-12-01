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


def _safe_name(name: str) -> str:
    return re.sub(r'[\\/:*?"<>|]', "_", name).strip() or "未命名项目"


def to_markdown(project: dict) -> str:
    lines = [f"# {project['name']}", ""]
    if project.get("one_liner"):
        lines += [f"> {project['one_liner']}", ""]
    lines += [f"生成时间：{datetime.now().strftime('%Y-%m-%d %H:%M')}", ""]

    for s in project.get("sections", []):
        lines += [f"## {s['no']} {s['title']}", ""]
        content = (s.get("content") or "").strip()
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

    return "\n".join(lines)


def to_docx(project: dict, path: Path) -> None:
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

        content = (s.get("content") or "").strip()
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

    doc.save(str(path))


def export(project: dict, fmt: str, out_dir: str) -> str:
    folder = Path(out_dir).expanduser()
    if not folder.exists():
        try:
            folder.mkdir(parents=True, exist_ok=True)
        except OSError as exc:
            raise ValueError(f"导出目录不可用：{exc}") from exc

    base = _safe_name(project["name"]) + "_设计文档"
    if fmt == "md":
        path = folder / (base + ".md")
        path.write_text(to_markdown(project), encoding="utf-8")
    else:
        path = folder / (base + ".docx")
        to_docx(project, path)

    if not path.exists() or path.stat().st_size == 0:
        raise ValueError("导出失败：文件没有写入成功，请检查目录权限")
    return str(path)
