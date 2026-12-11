"""Write the current Markdown and Word manuscript pair and the archive guide."""
from pathlib import Path
from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml.ns import qn
from docx.shared import Inches, Pt, RGBColor

HERE=Path(__file__).resolve().parent
OUT=HERE/"DynMaskCO-CC"
DRAFT=OUT/"01_论文文档/01_写作稿"
FIG=OUT/"02_论文图"
TITLE="严格冷链约束下的车辆路径经济搜索"

PAGES=(
    (
        ("摘要",
         "本文研究静态多车冷链配送的有限预算优化。以全车队的品质折算交付价值扣除里程和制冷费用为净效益，并同时满足客户完整覆盖、载重、服务时窗、最低到货品质、回仓和给定车数上限。求解器从原始实例构造经济初解，通过严格定价复用、局部改进和面向中大规模的成组重启优化净效益。固定 60 秒对照显示，在本批 XLTW 三个规模上，冻结版本的平均净效益领先组内最强外部配置。来源间结果存在差异，短预算响应和终值质量分别报告。"),
        ("1 问题与方法",
         "计算候选路线的最晚可行出发时刻，并顺序复算行驶、等待、服务与到货品质。按客户时窗紧迫度构造首解，在距离增量筛出的插入位置中用严格净效益选位。随后复用严格线路定价，搜索可行的重定位、交换与重连。中大规模在局部改进停滞时移除同一空间邻域的 18 个客户，并严格计价重插。所有纳入结果的车队按统一规则复算。"),
        ("figure","01_方法框架/DynMaskCO-CC经济搜索框架.png",
         "图 1　从原始冷链实例到严格可行车队。图中成组重启对应 500 和 1,000 客的冻结配置。"),
    ),
    (
        ("2 外部方法与数据",
         "全方法固定 60 秒对比覆盖 22 个配置、17 个数据组和 141 个实例情景，共 3,102 条结果。对照尽量使用同预算、同机单核和严格评价。可行率使用全部登记情景为分母，配对净效益差仅计算共同可行例。XLTW 的 100、500 和 1,000 客三档共享母例前缀，独立 500 客组使用另外 30 个母例。静态冷链 Solomon、Routific 几何及有向道路、雅典四车运营分别沿用各自约束。"),
        ("3 固定预算的净效益",
         "全方法主批中，XLTW 100、500、1,000 客对最强外部配置的配对平均优势分别为 126.23、1,663.81 和 4,103.01 U，独立 500 客组为 1,486.75 U。Solomon C1、Routific 百客和雅典四车出现回落。组内最强对照优先按严格可行数选择，再按可行例平均净效益选择。"),
        ("figure","02_主结果/全数据来源的60秒净效益差.png",
         "图 2　17 个数据组相对各自最强外部配置的 60 秒配对净效益差。各分面使用独立横轴。"),
    ),
    (
        ("4 组件消融",
         "在独立 XLTW 500 客的 30 个母例中，从共同经济初解起跑的经济搜索相对改动前配方平均提高 1,027.83 U。相对单用严格计价复用，空间 18 客重启在 XLTW 500 和 1,000 客的平均增量分别为 772.50 和 1,636.82 U。百客和 500 客真热图相对无热图的 60 秒变化分别为 +7.58 和 −20.27 U，千客为 −321.13 U。本文以严格冷链经济搜索作为方法主线。"),
        ("figure","04_消融/经济搜索组件与热图消融.png",
         "图 3　固定 60 秒的经济搜索和热图模块消融。误差线为原报告的 95% 描述区间。空心菱形为仅存点估计的对照。"),
        ("5 预算和适用范围",
         "固定 60 秒用于横向比较。中大规模另报告 180 秒和自适应停机结果。涉及城市运营的数据需写明道路时间、原始车数与来源。采用几何投影或衍生回仓界的 Routific 数据应按对应投影解释。千客原经济构造加速试验在相同初解下缩短约 0.38 秒，但 60 秒平均净效益低 14.14 U，冻结版本仍为主结果的方法。"),
    ),
)


def markdown():
    lines=[f"# {TITLE}","","DynMaskCO-CC 方法论文工作稿","","版本日期 2026-12-10"]
    for page in PAGES:
        for item in page:
            if item[0]=="figure":
                lines.extend(("",f"![{item[2]}](<../../02_论文图/{item[1]}>)","",item[2]))
            else:
                lines.extend(("",f"## {item[0]}","",item[1]))
    lines.extend(("","## 实验数据出处","",
                  "[外部主结果](../02_实验证据/60秒外部主结果.md) · [模块消融](../02_实验证据/模块消融结果.md) · "
                  "[时间预算与补充验证](../02_实验证据/时间预算与补充验证.md)"))
    (DRAFT/"DynMaskCO-CC_论文工作稿.md").write_text("\n".join(lines)+"\n",encoding="utf-8")


def word():
    doc=Document()
    sec=doc.sections[0]
    sec.page_width,sec.page_height=Inches(8.27),Inches(11.69)
    sec.top_margin=sec.bottom_margin=Inches(.92)
    sec.left_margin=sec.right_margin=Inches(.83)
    for name,size in (("Normal",12),("Title",18),("Subtitle",11),("Heading 1",15),("Caption",10)):
        style=doc.styles[name]
        style.font.name="Times New Roman"
        style.font.color.rgb=RGBColor(0,0,0)
        style.font.size=Pt(size)
        style.element.get_or_add_rPr().rFonts.set(qn("w:eastAsia"),"宋体")
        if name=="Title":
            style.font.bold=True
            for border in style.element.xpath("./w:pPr/w:pBdr/w:bottom"):
                border.set(qn("w:val"),"nil")
    normal=doc.styles["Normal"].paragraph_format
    normal.line_spacing=1.1
    normal.space_after=Pt(6)
    doc.add_heading(TITLE,0)
    doc.add_paragraph("DynMaskCO-CC 方法论文工作稿",style="Subtitle")
    doc.add_paragraph("2026 年 12 月 10 日")
    for i,page in enumerate(PAGES):
        if i:
            doc.add_page_break()
        for item in page:
            if item[0]=="figure":
                p=doc.add_paragraph()
                p.paragraph_format.keep_with_next=True
                p.alignment=WD_ALIGN_PARAGRAPH.CENTER
                p.add_run().add_picture(str(FIG/item[1]),width=Inches(6.45))
                doc.add_paragraph(item[2],style="Caption")
            else:
                doc.add_heading(item[0],1)
                doc.add_paragraph(item[1])
    doc.add_paragraph("数据出处：同归档中的《60秒外部主结果》《模块消融结果》《时间预算与补充验证》。")
    doc.save(DRAFT/"DynMaskCO-CC_论文工作稿.docx")


def guide():
    text="""# DynMaskCO-CC 项目总说明

更新日期 2026-12-10

本项目面向严格冷链约束下的静态多车经济配送。论文方法主线是经济构造、严格计价复用和有限预算内的局部及成组搜索。评价目标为品质折算交付价值减里程和制冷费用，单位 U。冻结 V2 的主方法仍用于正式对照。

## 归档目录

| 目录 | 内容 |
|---|---|
| [01 论文文档](01_论文文档/) | Markdown 和 Word 同版工作稿、版本与证据边界、外部结果、消融、运营外测、运行说明 |
| [02 论文图](02_论文图/) | 方法框架、主结果、时间和收敛、消融、运营外测。PNG 用于 Word，PDF 用于排版 |
| [03 对照表与数据](03_对照表与数据/) | 22 个配置与 17 组数据的单表 Excel，及逐组、逐例、逐种子的配表数据 |
| [04 历史论文稿](04_历史论文稿/) | 2026-11-30 的百客 CIE 稿、冻结说明和 Overleaf 源稿 |
| [MASKCO](MASKCO/) | 原有研究文档、已收集论文及汇报材料 |

## 写作和引用入口

- [当前 Markdown 稿](01_论文文档/01_写作稿/DynMaskCO-CC_论文工作稿.md) · [同版 Word 稿](01_论文文档/01_写作稿/DynMaskCO-CC_论文工作稿.docx)
- [外部算法完整对照](03_对照表与数据/DynMaskCO-CC全方法全数据集对照.xlsx) · [主结果释义](01_论文文档/02_实验证据/60秒外部主结果.md) · [消融结果](01_论文文档/02_实验证据/模块消融结果.md)
- [冻结方法复现说明](01_论文文档/02_实验证据/冻结方法复现说明.md) · [时间预算](01_论文文档/02_实验证据/时间预算与补充验证.md)

## 数据和版本

全方法单表统一固定 60 秒，列名保留各数据来源和规模。XLTW 三种规模共享母例前缀，独立 500 客组另取 30 母例。净效益差只在共同可行例上计算，严格不可行包含在可行率分母中。期刊、会议、等级与原结果的来源批注随 Excel 保存。

阶段性前瞻验证、全方法主批、预算验证和外部运营面板采用各自记录的版本和数据约束。论文草稿的三规模数值来自全方法主批，历史百客稿保留其原方法身份。图的比较对象和统计口径见[图表说明](02_论文图/图表说明.md)。
"""
    if (OUT/"01_论文文档/02_实验证据/两例60秒搜索对齐.md").exists():
        text+="\n千客加速候选的工程诊断见[两例 60 秒搜索对齐](01_论文文档/02_实验证据/两例60秒搜索对齐.md)。\n"
    (OUT/"项目总说明.md").write_text(text,encoding="utf-8")
    figure_text="""# 论文图表说明

| 子目录 | 图件和引用口径 |
|---|---|
| 01_方法框架 | 原始订单、严格计价、经济构造与搜索。空间 18 客重启用于中大规模。 |
| 02_主结果 | 全数据来源图来自 17 组全方法主表。三规模 XLTW 配对与独立 500 客图来自各自前瞻和确认批次。 |
| 03_时间与收敛 | 保留预算实验的可行率、收益轨迹、固定与自适应收敛。 |
| 04_消融 | 经济搜索与热图的 60 秒配对结果。误差线使用原报告的描述区间。 |
| 05_运营外测 | 雅典原始配送日的配对分析。 |

每幅图的 PDF 与 PNG 共用图名。工作稿嵌入框架图、全数据来源主结果和消融图。
"""
    (FIG/"图表说明.md").write_text(figure_text,encoding="utf-8")


if __name__=="__main__":
    DRAFT.mkdir(parents=True,exist_ok=True)
    markdown()
    word()
    guide()
