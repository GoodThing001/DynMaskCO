"""Build the English manuscript with editable Word math, tables and captions."""
from pathlib import Path
import re
import sys

from docx import Document
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Inches, Pt, RGBColor

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from build_docx import hyperlink

NAME = "DynMaskCO-CC_English_Manuscript"
RULE = re.compile(r"\\\((.+?)\\\)|\*\*(.+?)\*\*|\*(.+?)\*|\[([^\]]+)\]\((https?://[^)]+)\)")
TEX = re.compile(r"\\[A-Za-z]+|\\.|[^\s]")
MACROS = {
    r"\le": "≤", r"\ge": "≥", r"\ell": "ℓ", r"\Delta": "Δ", r"\in": "∈",
    r"\ldots": "…", r"\quad": "\u2003", r"\qquad": "\u2003\u2003", r"\ ": " ",
    r"\{": "{", r"\}": "}", r"\min": "min", r"\max": "max", r"\sum": "∑",
}


def add(parent, tag, *children):
    node = OxmlElement(tag)
    node.extend(children)
    parent.append(node)
    return node


def math_run(text, upright=False):
    run = OxmlElement("m:r")
    if upright:
        add(add(run, "m:rPr"), "m:nor")
    child = add(run, "m:t")
    child.set(qn("xml:space"), "preserve")
    child.text = text
    return run


def math_expression(source):
    tokens = iter(TEX.findall(source))
    current = next(tokens, None)

    def take():
        nonlocal current
        previous, current = current, next(tokens, None)
        return previous

    def group():
        if current != "{":
            return atom()
        take()
        result = sequence()
        if take() != "}":
            raise ValueError(source)
        return result

    def take_group_text():
        if take() != "{":
            raise ValueError(source)
        value = []
        while current not in ("}", None):
            value.append(take())
        if take() != "}":
            raise ValueError(source)
        return "".join(value)

    def atom():
        token = take()
        if token == r"\mathcal":
            return [math_run({"A": "𝒜", "R": "ℛ"}[take_group_text()])]
        if token == r"\text":
            return [math_run(" " + take_group_text().replace("whereapplicable", "where applicable"), True)]
        if token == r"\underline":
            bar = OxmlElement("m:bar")
            add(add(bar, "m:barPr"), "m:pos").set(qn("m:val"), "bot")
            add(bar, "m:e", *group())
            return [bar]
        if token == r"\mathrm":
            return [math_run(take_group_text(), True)]
        if token is None or token.startswith("\\") and token not in MACROS:
            raise ValueError(f"Unsupported token {token} in {source}")
        return [math_run(MACROS.get(token, token), token in (r"\min", r"\max", r"\sum"))]

    def sequence():
        result = []
        while current not in ("}", None):
            base = group()
            scripts = {}
            while current in ("_", "^"):
                key = take()
                scripts[key] = group()
            if scripts:
                tag = "m:sSubSup" if len(scripts) == 2 else "m:sSub" if "_" in scripts else "m:sSup"
                script = OxmlElement(tag)
                add(script, "m:e", *base)
                for key, field in (("_", "m:sub"), ("^", "m:sup")):
                    if key in scripts:
                        add(script, field, *scripts[key])
                base = [script]
            result.extend(base)
        return result

    math = OxmlElement("m:oMath")
    math.extend(sequence())
    if current is not None:
        raise ValueError(source)
    return math


def styled_text(paragraph, value):
    start = 0
    for token in RULE.finditer(value):
        paragraph.add_run(value[start:token.start()])
        inline, bold, italic, label, href = token.groups()
        if inline:
            paragraph._p.append(math_expression(inline))
        elif bold:
            paragraph.add_run(bold).bold = True
        elif italic:
            paragraph.add_run(italic).italic = True
        else:
            hyperlink(paragraph, label, href)
        start = token.end()
    paragraph.add_run(value[start:])


def new_document():
    doc = Document()
    doc.core_properties.author = ""
    doc.core_properties.title = "Economic search for large-scale vehicle routing under strict cold-chain constraints"
    doc.core_properties.keywords = "vehicle routing, cold-chain logistics, economic objective"
    section = doc.sections[0]
    section.page_width = Inches(8.5)
    section.page_height = Inches(11)
    section.left_margin = section.right_margin = Inches(1)
    section.top_margin = section.bottom_margin = Inches(0.9)
    for style in ("Normal", "Title", "Heading 1", "Heading 2", "Caption", "No Spacing"):
        s = doc.styles[style]
        s.font.name = "Times New Roman"
        fonts = s.element.get_or_add_rPr().rFonts
        for key in ("asciiTheme", "hAnsiTheme", "eastAsiaTheme", "cstheme"):
            fonts.attrib.pop(qn(f"w:{key}"), None)
        fonts.set(qn("w:eastAsia"), "Times New Roman")
        s.font.size = Pt({"Title": 19, "Heading 1": 14, "Heading 2": 12, "Caption": 10}.get(style, 12))
        s.font.color.rgb = RGBColor.from_string("151515")
        if style in ("Heading 1", "Heading 2"):
            s.paragraph_format.space_before = Pt(13)
            s.paragraph_format.space_after = Pt(5)
        if style == "Caption":
            s.font.italic = False
            s.paragraph_format.space_after = Pt(7)
            s.paragraph_format.space_before = Pt(4)
    for border in doc.styles["Title"].element.xpath("./w:pPr/w:pBdr/w:bottom"):
        border.set(qn("w:val"), "nil")
    normal = doc.styles["Normal"].paragraph_format
    normal.line_spacing = 1.10
    normal.space_after = Pt(6)
    footer = section.footer.paragraphs[0]
    footer.alignment = WD_ALIGN_PARAGRAPH.CENTER
    add(footer._p, "w:fldSimple").set(qn("w:instr"), "PAGE")
    return doc


TABLE_WIDTHS = {
    "Panel|V2 ok": (1.18, 0.44, 0.65, 0.96, 0.44, 0.66, 0.60, 0.47, 0.59, 0.51),
    "Size|Search objective": (0.56, 1.08, 0.62, 0.86, 0.85, 0.88, 0.79, 0.86),
    "Symbol|Definition": (1.35, 3.75, 1.40),
    "Study|Problem or evaluation feature": (1.40, 2.38, 2.72),
    "Panel family|Customers and registered cases": (1.28, 1.62, 1.93, 1.67),
    "Arm|Granular route pricing": (0.60, 2.20, 1.80, 1.90),
    "Contrast|500 mean": (1.55, 0.78, 1.60, 0.88, 1.69),
    "Panel|Mothers": (2.69, 0.86, 1.48, 1.47),
    "Candidate|Development protocol": (1.40, 2.50, 2.60),
}


def word_table(doc, content):
    rows = [[cell.strip() for cell in line.strip("|").split("|")] for line in content.splitlines()]
    widths = TABLE_WIDTHS["|".join(rows[0][:2])]
    table = doc.add_table(rows=0, cols=len(widths))
    table.alignment = WD_TABLE_ALIGNMENT.CENTER
    table.autofit = False
    for col, width in zip(table.columns, widths):
        col.width = Inches(width)
    props = table._tbl.tblPr
    edges = add(props, "w:tblBorders")
    for edge in ("top", "bottom"):
        child = add(edges, f"w:{edge}")
        child.set(qn("w:val"), "single")
        child.set(qn("w:sz"), "8")
    padding = add(props, "w:tblCellMar")
    for edge in ("left", "right", "top", "bottom"):
        child = add(padding, f"w:{edge}")
        child.set(qn("w:type"), "dxa")
        child.set(qn("w:w"), "38" if len(widths) > 7 else "68")
    for i, values in enumerate(rows[:1] + rows[2:]):
        row = table.add_row()
        trpr = row._tr.get_or_add_trPr()
        add(trpr, "w:cantSplit")
        if i == 0:
            add(trpr, "w:tblHeader")
        for cell, width, value in zip(row.cells, widths, values):
            cell.width = Inches(width)
            if i == 0:
                rule = add(add(cell._tc.get_or_add_tcPr(), "w:tcBorders"), "w:bottom")
                rule.set(qn("w:val"), "single")
                rule.set(qn("w:sz"), "5")
            p = cell.paragraphs[0]
            p.paragraph_format.line_spacing = 1.02
            p.paragraph_format.space_after = Pt(2.3)
            p.paragraph_format.space_before = Pt(1.8)
            p.paragraph_format.keep_with_next = i == 0
            if i == 0 and len(widths) >= 8:
                p.alignment = WD_ALIGN_PARAGRAPH.CENTER
            elif re.match(r"^[−+0-9]", value):
                p.alignment = WD_ALIGN_PARAGRAPH.RIGHT
            run = p.add_run(value)
            run.font.size = Pt(9 if len(widths) >= 8 else 10)
            run.bold = i == 0


def main():
    content = (HERE / f"{NAME}.md").read_text(encoding="utf-8")
    content = re.sub(r"<!-- [a-z-]+ -->\n", "", content)
    doc = new_document()
    refs = False
    for block in content.strip().split("\n\n"):
        if block.startswith("#"):
            heading, label = block.split(" ", 1)
            doc.add_heading(label, len(heading) - 1)
            refs = label == "References"
        elif block.startswith("|"):
            word_table(doc, block)
        elif block.startswith("$$\n"):
            paragraph = doc.add_paragraph()
            paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER
            paragraph._p.append(math_expression(block.splitlines()[1]))
        elif block.startswith(chr(96) * 3):
            lines = block.splitlines()[1:-1]
            for i, line in enumerate(lines):
                p = doc.add_paragraph(style="No Spacing")
                p.paragraph_format.keep_with_next = i < len(lines) - 1
                p.paragraph_format.left_indent = Inches(0.20)
                run = p.add_run(line)
                run.font.name = "Consolas"
                run.font.size = Pt(9)
            p.paragraph_format.space_after = Pt(8)
        elif block.startswith("!["):
            label, figure_path = re.fullmatch(r"!\[([^\]]+)\]\(([^)]+)\)", block).groups()
            p = doc.add_paragraph()
            p.alignment = WD_ALIGN_PARAGRAPH.CENTER
            p.paragraph_format.keep_with_next = True
            shape = p.add_run().add_picture(str(HERE / figure_path), width=Inches(6.25))
            shape._inline.docPr.set("descr", label)
        else:
            caption = block.startswith(("**Table ", "**Figure ", "**Algorithm "))
            p = doc.add_paragraph(style="Caption" if caption else "Normal")
            if block.startswith(("**Table ", "**Algorithm ")):
                p.paragraph_format.keep_with_next = True
            if refs:
                p.paragraph_format.left_indent = Inches(0.24)
                p.paragraph_format.first_line_indent = Inches(-0.24)
                p.paragraph_format.keep_together = True
                p.paragraph_format.space_after = Pt(4)
                p.paragraph_format.line_spacing = 1.04
            styled_text(p, block)
    doc.save(HERE / f"{NAME}.docx")


if __name__ == "__main__":
    main()
