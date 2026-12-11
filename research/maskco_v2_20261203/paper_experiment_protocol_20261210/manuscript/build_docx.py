"""Build the editable manuscript with the archived Word styles and figures."""
import argparse
import csv
from pathlib import Path
import re

from docx import Document
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.opc.constants import RELATIONSHIP_TYPE as RT
from docx.shared import Inches, Pt
from PIL import Image

HERE=Path(__file__).resolve().parent
LINK=re.compile(r"\[([^\]]+)\]\(([^)]+)\)")
PICTURE=re.compile(r"!\[([^\]]+)\]\(<([^>]+)>\)")
FORMATTED=re.compile(r"(\*\*[^*]+\*\*|\b[cCL]_[ders]\b)")


def render_tables(text):
    summary=HERE.parent/"summary"
    with (summary/"P0-3_factorial.csv").open(encoding="utf-8-sig",newline="") as stream:
        factor={(r["N"],r["effect"]):r for r in csv.DictReader(stream)}
    with (summary/"P1-3_deadline.csv").open(encoding="utf-8-sig",newline="") as stream:
        deadline={(r["N"],r["source"],int(float(r["budget_s"]))):r for r in csv.DictReader(stream)
                  if r["arm"]=="MASKCO_V2"}
    factor_rows=[]
    for term,label in (("R","路线定价复用"),("S","空间成组重启"),("full_vs_original","两项同时启用")):
        vals=[label]
        for n in ("500","1000"):
            r=factor[n,term]
            vals.extend((f'{float(r["mean_delta_U"]):+,.2f}',
                         f'[{float(r["CI95_low_U"]):,.2f}, {float(r["CI95_high_U"]):,.2f}]'))
        factor_rows.append(vals)
    deadline_rows=[]
    for n,source,label in (("100","XLTW","XLTW 100 客"),("500","XLTW独立500","独立 XLTW 500 客"),
                           ("1000","XLTW","XLTW 1,000 客"),("1000","Routific几何","Routific 几何 1,000 客")):
        a,b=(deadline[n,source,i] for i in (30,60))
        vals=[f'{float(r["mean_delta_U"]):+,.2f}'.replace("-","−") for r in (a,b)]
        deadline_rows.append([label,a["registered"],*vals])
    tables={"效应":factor_rows,"面板":deadline_rows}
    blocks=text.split("\n\n")
    for i,block in enumerate(blocks):
        if block.startswith("|"):
            top,rule,*_=block.splitlines()
            rows=tables[top.split("|")[1].strip()]
            blocks[i]="\n".join([top,rule,*["| "+" | ".join(row)+" |" for row in rows]])
    return "\n\n".join(blocks)


def hyperlink(p,text,target):
    el=OxmlElement("w:hyperlink")
    el.set(qn("r:id"),p.part.relate_to(target,RT.HYPERLINK,is_external=True))
    run=OxmlElement("w:r")
    properties=OxmlElement("w:rPr")
    style=OxmlElement("w:rStyle")
    style.set(qn("w:val"),"Hyperlink")
    properties.append(style)
    run.append(properties)
    token=OxmlElement("w:t")
    token.text=text
    run.append(token)
    el.append(run)
    p._p.append(el)


def add_text(p,text):
    end=0
    for match in LINK.finditer(text):
        add_runs(p,text[end:match.start()])
        hyperlink(p,match[1],match[2])
        end=match.end()
    add_runs(p,text[end:])


def add_runs(p,text):
    for token in FORMATTED.split(text.replace(" · ","，")):
        if token.startswith("**") and token.endswith("**"):
            p.add_run(token[2:-2]).bold=True
        elif FORMATTED.fullmatch(token):
            p.add_run(token[0]).italic=True
            suffix=p.add_run(token[-1])
            suffix.font.subscript=True
            suffix.italic=True
        elif token:
            p.add_run(token)


def methods_revision():
    original=HERE/"DynMaskCO-CC_论文修订稿_20261211.md"
    data=original.read_text(encoding="utf-8")
    first=data.index("## 2 相关工作")
    last=data.index("## 5 计算实验")
    data=data[:first]+(HERE/"sections234.md").read_text(encoding="utf-8").strip()+"\n\n"+data[last:]
    with (HERE/"固定路线启用费_汇总.csv").open(encoding="utf-8-sig",newline="") as source:
        rows={(r["panel"],float(r["fee_U_per_vehicle"])):r for r in csv.DictReader(source)}
    base=rows["XLTW · 1000 客",0.]
    fee=rows["XLTW · 1000 客",300.]
    at_600=rows["XLTW · 1000 客",600.]
    mid=rows["XLTW 独立 · 500 客",300.]
    amount=lambda r:f'{float(r["mean_delta_U"]):+,.2f}'
    para=("在全部 131 个严格共同可行的 60 秒比较中，使用已保存车队复评车辆启用费用。"
          f"以 XLTW 千客为例，对每辆车追计 300 U 后，平均净效益差从 {amount(base)} 降至 {amount(fee)} U，"
          f"胜例由 {base['W']}/{base['pairs']} 变为 {fee['W']}/{fee['pairs']}。"
          f"费率为 600 U 时，平均差为 {amount(at_600)} U，胜例 {at_600['W']}/{at_600['pairs']}。"
          f"独立 500 客组在费用 300 U 时的平均差为 {amount(mid)} U。"
          "这些差额反映固定车队的费用敏感性。"
          "[按面板和费用汇总](../02_实验证据/投稿方法对标_20261211/固定路线启用费_汇总.csv)")
    insert=data.index("品质衰减及费用采用有来源的模型场景")
    data=data[:insert]+para+"\n\n"+data[insert:]
    md=HERE/"DynMaskCO-CC_方法强化稿_20261211.md"
    md.write_text(render_tables(data),encoding="utf-8")
    return md


def table(doc, lines):
    data=[[value.strip() for value in x.strip("|").split("|")] for x in [lines[0],*lines[2:]]]
    t=doc.add_table(rows=len(data),cols=len(data[0]))
    t.alignment=WD_TABLE_ALIGNMENT.CENTER
    t.autofit=False
    section=doc.sections[0]
    width=section.page_width-section.left_margin-section.right_margin
    fractions=(.23,.16,.225,.16,.225) if len(data[0])==5 else (.32,.12,.28,.28)
    for j,col in enumerate(t.columns):
        col.width=int(width*fractions[j])
        for c in col.cells:
            c.width=col.width
    for i,row in enumerate(data):
        trpr=t.rows[i]._tr.get_or_add_trPr()
        trpr.append(OxmlElement("w:cantSplit"))
        if i==0:
            trpr.append(OxmlElement("w:tblHeader"))
        for j,word in enumerate(row):
            cell=t.cell(i,j)
            p=cell.paragraphs[0]
            p.alignment=WD_ALIGN_PARAGRAPH.LEFT if j==0 else WD_ALIGN_PARAGRAPH.RIGHT
            p.paragraph_format.space_after=Pt(4)
            p.paragraph_format.space_before=Pt(4)
            p.paragraph_format.keep_with_next=i==0
            r=p.add_run(word)
            r.font.size=Pt(9)
            r.bold=i==0
            if i==0 or i==len(data)-1:
                borders=OxmlElement("w:tcBorders")
                edge=OxmlElement("w:bottom")
                for k,v in (("val","single"),("sz","5"),("color","777777")):
                    edge.set(qn(f"w:{k}"),v)
                borders.append(edge)
                cell._tc.get_or_add_tcPr().append(borders)


def main():
    cli=argparse.ArgumentParser()
    cli.add_argument("archive",type=Path)
    cli.add_argument("--methods-revision",action="store_true")
    a=cli.parse_args()
    draft=a.archive/"01_论文文档/01_写作稿"
    doc=Document(draft/"DynMaskCO-CC_论文工作稿.docx")
    body=doc._element.body
    for el in list(body):
        if el.tag!=qn("w:sectPr"):
            body.remove(el)
    md=methods_revision() if a.methods_revision else HERE/"DynMaskCO-CC_论文修订稿_20261211.md"
    source=md.read_text(encoding="utf-8")
    content=render_tables(source)
    if source!=content:
        md.write_text(content,encoding="utf-8")
    for block in content.split("\n\n"):
        block=block.strip()
        if not block:
            continue
        if (figure:=PICTURE.fullmatch(block)):
            file=(draft/figure[2]).resolve()
            with Image.open(file) as img:
                w,h=img.size
            section=doc.sections[0]
            span=(section.page_width-section.left_margin-section.right_margin)/914400
            if a.methods_revision and "硬截止" in figure[2]:
                span*=.94
            p=doc.add_paragraph()
            p.alignment=WD_ALIGN_PARAGRAPH.CENTER
            p.paragraph_format.keep_with_next=True
            p.add_run().add_picture(str(file),width=Inches(min(span,4.55*w/h)))
        elif block.startswith("|"):
            table(doc,block.splitlines())
        elif block.startswith("#"):
            mark,title=block.split(" ",1)
            p=doc.add_paragraph(title,style="Title" if mark=="#" else f"Heading {len(mark)-1}")
            p.paragraph_format.keep_with_next=True
            if a.methods_revision and title=="实验材料":
                p.paragraph_format.space_before=Pt(8)
                p.paragraph_format.space_after=Pt(3)
        elif block.startswith(("图 ","表 ")):
            p=doc.add_paragraph(block,style="Caption")
            p.alignment=WD_ALIGN_PARAGRAPH.CENTER
            p.paragraph_format.keep_with_next=block.startswith("表 ")
        elif block.startswith("> "):
            p=doc.add_paragraph()
            p.alignment=WD_ALIGN_PARAGRAPH.CENTER
            p.paragraph_format.keep_together=True
            add_text(p,"\n".join(x[2:].rstrip() for x in block.splitlines()))
        elif block.startswith("```text"):
            p=doc.add_paragraph()
            p.paragraph_format.keep_together=True
            p.paragraph_format.left_indent=Inches(.18)
            r=p.add_run("\n".join(block.splitlines()[1:-1]))
            r.font.name="Consolas"
            r.font.size=Pt(10)
        else:
            p=doc.add_paragraph()
            add_text(p,block)
    doc.core_properties.title=content.splitlines()[0].lstrip("# ")
    doc.core_properties.subject="DynMaskCO-CC"
    doc.save(md.with_suffix(".docx"))


if __name__=="__main__":
    main()
