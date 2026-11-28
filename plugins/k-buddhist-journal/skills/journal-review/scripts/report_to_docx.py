#!/usr/bin/env python3
"""편집점검보고서 Markdown → Word(.docx) 변환기.

사용법: python3 report_to_docx.py 보고서.md 출력.docx

지원: # 제목(1~4단계), 표(| 구분), 글머리·번호 목록, 체크리스트(- [ ]),
      **굵게**, *기울임*, `코드`, 구분선(---). 그 밖의 줄은 일반 문단.

제작 표시: 모든 쪽 아래에 스킬 제작자와 쪽 번호를 넣고, 문서 속성에 제작자를 적는다.
          보고서에 제작 표시 블록이 없으면 끝에 붙인다.

Copyright (c) 2026 한민수(동명대), 진영아(신라대) · MIT License
"""
import re
import sys

try:
    from docx import Document
    from docx.oxml.ns import qn
    from docx.oxml import OxmlElement
    from docx.shared import Pt, Mm, RGBColor
except ImportError:
    sys.exit("python-docx가 필요합니다: pip install python-docx")

FONT = "맑은 고딕"
GRADE_COLORS = {
    "[필수수정]": RGBColor(0xB0, 0x1E, 0x1E),
    "[강력권고]": RGBColor(0xC2, 0x5B, 0x00),
    "[권고]": RGBColor(0x1F, 0x5F, 0x99),
    "[확인필요]": RGBColor(0x6B, 0x3F, 0xA0),
}
SKILL_AUTHORS = "한민수(동명대), 진영아(신라대)"
SKILL_URL = "https://github.com/soomuk/k-buddhist-journal"
FOOTER_TEXT = f"journal-review 편집점검보고서 · 스킬 제작 {SKILL_AUTHORS}"
CREDIT_MARK = "**제작 표시**"
CREDIT_BLOCK = (
    f"{CREDIT_MARK} 이 보고서는 journal-review 스킬(K-Buddhist Journal)로 작성한 AI 보조 편집검토 자료입니다. "
    f"스킬 제작: {SKILL_AUTHORS} · {SKILL_URL} · 스킬 라이선스 MIT. "
    "검토 기준으로 쓴 학술지 투고규정의 저작권은 해당 학회에 있습니다. "
    "인명·생몰연대·문헌명·대장경 번호·최신 투고규정은 사람이 최종 확인해야 합니다."
)
INLINE = re.compile(r"(\*\*[^*]+\*\*|\*[^*\s][^*]*\*|`[^`]+`)")


def set_font(run, size=None, bold=None, italic=None, color=None):
    run.font.name = FONT
    rpr = run._element.get_or_add_rPr()
    fonts = rpr.find(qn("w:rFonts"))
    if fonts is None:
        fonts = OxmlElement("w:rFonts")
        rpr.append(fonts)
    for attr in ("w:ascii", "w:hAnsi", "w:eastAsia", "w:cs"):
        fonts.set(qn(attr), FONT)
    if size:
        run.font.size = Pt(size)
    if bold is not None:
        run.bold = bold
    if italic is not None:
        run.italic = italic
    if color is not None:
        run.font.color.rgb = color


def add_inline(par, text, size=None, bold=False):
    for part in INLINE.split(text):
        if not part:
            continue
        b, i, t = bold, False, part
        if part.startswith("**") and part.endswith("**"):
            b, t = True, part[2:-2]
        elif part.startswith("`") and part.endswith("`"):
            t = part[1:-1]
        elif part.startswith("*") and part.endswith("*") and len(part) > 2:
            i, t = True, part[1:-1]
        color = None
        for grade, c in GRADE_COLORS.items():
            if t.strip() == grade:
                color, b = c, True
        set_font(par.add_run(t), size=size, bold=b, italic=i, color=color)


def shade(cell, hex_color):
    tcpr = cell._element.get_or_add_tcPr()
    shd = OxmlElement("w:shd")
    shd.set(qn("w:val"), "clear")
    shd.set(qn("w:color"), "auto")
    shd.set(qn("w:fill"), hex_color)
    tcpr.append(shd)


def split_row(line):
    line = line.strip()
    if line.startswith("|"):
        line = line[1:]
    if line.endswith("|"):
        line = line[:-1]
    cells = re.split(r"(?<!\\)\|", line)
    return [c.strip().replace("\\|", "|") for c in cells]


def is_sep(line):
    return bool(re.match(r"^\s*\|?\s*:?-{2,}:?\s*(\|\s*:?-{2,}:?\s*)*\|?\s*$", line))


def add_table(doc, rows):
    header, body = rows[0], rows[1:]
    ncol = max(len(r) for r in rows)
    table = doc.add_table(rows=0, cols=ncol)
    table.style = "Table Grid"
    for ri, row in enumerate([header] + body):
        cells = table.add_row().cells
        for ci in range(ncol):
            text = row[ci] if ci < len(row) else ""
            p = cells[ci].paragraphs[0]
            add_inline(p, text, size=8.5, bold=(ri == 0))
            if ri == 0:
                shade(cells[ci], "E8E4DA")
    # 머리행 반복
    trpr = table.rows[0]._tr.get_or_add_trPr()
    th = OxmlElement("w:tblHeader")
    th.set(qn("w:val"), "true")
    trpr.append(th)
    doc.add_paragraph()


def add_page_field(par):
    """쪽 번호 필드(PAGE)를 넣는다."""
    run = par.add_run()
    set_font(run, size=8)
    for tag, text in (("begin", None), (None, "PAGE"), ("end", None)):
        if tag:
            el = OxmlElement("w:fldChar")
            el.set(qn("w:fldCharType"), tag)
        else:
            el = OxmlElement("w:instrText")
            el.set(qn("xml:space"), "preserve")
            el.text = text
        run._r.append(el)


def add_credit_footer(doc):
    """모든 쪽 아래에 스킬 제작 표시와 쪽 번호를 넣는다."""
    grey = RGBColor(0x66, 0x66, 0x66)
    for sec in doc.sections:
        par = sec.footer.paragraphs[0]
        par.alignment = 1  # 가운데
        set_font(par.add_run(FOOTER_TEXT + "  ·  "), size=8, color=grey)
        add_page_field(par)
    props = doc.core_properties
    props.comments = CREDIT_BLOCK.replace("**", "")
    props.keywords = f"journal-review; {SKILL_AUTHORS}"
    props.category = "편집점검보고서"


def convert(md_path, out_path):
    doc = Document()
    sec = doc.sections[0]
    sec.page_width, sec.page_height = Mm(210), Mm(297)
    for side in ("left_margin", "right_margin"):
        setattr(sec, side, Mm(18))
    sec.top_margin = sec.bottom_margin = Mm(20)
    normal = doc.styles["Normal"]
    normal.font.size = Pt(10.5)
    normal.font.name = FONT
    normal.element.rPr.rFonts.set(qn("w:eastAsia"), FONT)

    lines = open(md_path, encoding="utf-8-sig").read().splitlines()
    if not any(CREDIT_MARK in ln for ln in lines):
        lines += ["", "---", CREDIT_BLOCK]
    i, n = 0, len(lines)
    in_code = False
    title_done = False
    while i < n:
        line = lines[i]
        if line.strip().startswith("```"):
            in_code = not in_code
            i += 1
            continue
        if in_code:
            p = doc.add_paragraph()
            set_font(p.add_run(line), size=9)
            i += 1
            continue
        if "|" in line and i + 1 < n and is_sep(lines[i + 1]):
            rows = [split_row(line)]
            i += 2
            while i < n and "|" in lines[i] and lines[i].strip():
                rows.append(split_row(lines[i]))
                i += 1
            add_table(doc, rows)
            continue
        m = re.match(r"^(#{1,4})\s+(.*)", line)
        if m:
            level = len(m.group(1))
            if level == 1 and not title_done:
                h, title_done = doc.add_heading(level=0), True
            else:
                h = doc.add_heading(level=max(1, level - 1) if title_done else level)
            add_inline(h, m.group(2).strip(), size={1: 18, 2: 15, 3: 13, 4: 11.5}[level], bold=True)
            i += 1
            continue
        if re.match(r"^\s*(-{3,}|\*{3,})\s*$", line):
            i += 1
            continue
        m = re.match(r"^(\s*)[-*]\s+\[( |x|X)\]\s+(.*)", line)
        if m:
            p = doc.add_paragraph(style="List Bullet")
            add_inline(p, ("☑ " if m.group(2).strip() else "☐ ") + m.group(3))
            i += 1
            continue
        m = re.match(r"^(\s*)[-*+]\s+(.*)", line)
        if m:
            style = "List Bullet 2" if len(m.group(1)) >= 2 else "List Bullet"
            add_inline(doc.add_paragraph(style=style), m.group(2))
            i += 1
            continue
        m = re.match(r"^(\s*)\d+[.)]\s+(.*)", line)
        if m:
            style = "List Number 2" if len(m.group(1)) >= 2 else "List Number"
            add_inline(doc.add_paragraph(style=style), m.group(2))
            i += 1
            continue
        if line.strip():
            text = re.sub(r"^>\s?", "", line.strip())
            add_inline(doc.add_paragraph(), text)
        i += 1
    add_credit_footer(doc)
    doc.save(out_path)
    print(f"저장 완료: {out_path}")


if __name__ == "__main__":
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    convert(sys.argv[1], sys.argv[2])
