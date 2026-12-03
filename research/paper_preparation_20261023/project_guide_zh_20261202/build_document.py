"""编写中文项目说明书与可编辑 Word 文档。"""
from pathlib import Path
import csv
import json
from html import escape
from lxml import etree
from docx import Document
from docx.shared import Inches, Pt, RGBColor
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.enum.table import WD_TABLE_ALIGNMENT, WD_CELL_VERTICAL_ALIGNMENT
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.opc.constants import RELATIONSHIP_TYPE as RT

HERE = Path(__file__).resolve().parent
BASE = HERE.parent
ROOT = HERE.parents[2]
MANU = BASE / 'manuscript_cie_20261130'
DATA = HERE / 'data'
SUP = DATA / 'supplementary'
RAW = BASE / 'bottleneck_plan/supplementary_20261127'
FIGURES = {x['id']:x for x in json.loads((HERE/'figure_catalog.json').read_text(encoding='utf8'))}
doc = Document()
sec = doc.sections[0]
sec.page_width,sec.page_height=Inches(8.5),Inches(11)
sec.top_margin=sec.bottom_margin=sec.left_margin=sec.right_margin=Inches(1)
sec.header_distance=sec.footer_distance=Inches(.45)
for name in ['Normal','Title','Subtitle','Heading 1','Heading 2','Caption','Header','Footer']:
    s=doc.styles[name];s.font.name='Times New Roman';s.element.get_or_add_rPr().rFonts.set(qn('w:eastAsia'),'宋体')
    s.font.color.rgb=RGBColor(0,0,0)
    for a in ['asciiTheme','hAnsiTheme','eastAsiaTheme','cstheme']:s.element.get_or_add_rPr().rFonts.attrib.pop(qn('w:'+a),None)
doc.styles['Normal'].font.size=Pt(12)
doc.styles['Normal'].paragraph_format.line_spacing=1.1
doc.styles['Normal'].paragraph_format.space_after=Pt(6)
doc.styles['Title'].font.size=Pt(19)
doc.styles['Heading 1'].font.size=Pt(15)
doc.styles['Heading 1'].paragraph_format.space_after=Pt(10)
doc.styles['Heading 1'].paragraph_format.space_before=Pt(0)
doc.styles['Heading 2'].font.size=Pt(12)
doc.styles['Caption'].font.size=Pt(9)
doc.styles['Caption'].paragraph_format.space_after=Pt(5)
for n in ['Title','Heading 1','Heading 2']:
    doc.styles[n].element.get_or_add_rPr().rFonts.set(qn('w:eastAsia'),'黑体')
    doc.styles[n].font.bold=True
for border in doc.styles['Title'].element.xpath('./w:pPr/w:pBdr/w:bottom'):border.set(qn('w:val'),'nil')
header=sec.header.paragraphs[0];header.text='MASKCO 静态冷链物流项目说明';header.runs[0].font.size=Pt(9)
footer=sec.footer.paragraphs[0];footer.alignment=WD_ALIGN_PARAGRAPH.CENTER
field=OxmlElement('w:fldSimple');field.set(qn('w:instr'),'PAGE');footer._p.append(field)
doc.core_properties.title='MASKCO 静态冷链物流项目完整说明'
doc.core_properties.subject='研究目标、方法机制、实验结果与复现入口'
doc.core_properties.author=''
doc.core_properties.keywords='静态冷链；车辆路径；掩码重构；经济分车；消融实验'
md=[];toc=[];table_count=0;fig_count=0
sources={
 'S01':('方法冻结说明',MANU/'METHOD_FREEZE.md'),
 'S02':('冻结问题与物理经济参数',ROOT/'C-VRP_Cold-chainVehicleRoutingProblem/configs/static_delivery/publication_model_v1.json'),
 'S03':('算法数学说明',MANU/'overleaf/sections/method.tex'),
 'S04':('实验设计与统计口径',MANU/'overleaf/sections/protocol.tex'),
 'S05':('核心同期四臂报告',RAW/'factorial_confirm01/RESULTS.md'),
 'S06':('增强 ALNS 外部比较',RAW/'p7_external04/RESULTS.md'),
 'S07':('冷链九情景报告',RAW/'p6_extended02/RESULTS.md'),
 'S08':('完整控制器检查点重复',RAW/'fullwall02r1/RESULTS.md'),
 'S09':('排序与预算诊断',RAW/'rankbudget01/RESULTS.md'),
 'S10':('原生小规模与规模结果',RAW/'sized_native01r1/RESULTS.md'),
 'S11':('固定状态局部排序诊断',RAW/'P8_FIXED_STATE_RESULTS.md'),
 'S12':('补充实验最终报告',RAW/'FINAL_REPORT.md'),
 'S13':('原外部面板图表数据',MANU/'reproducibility/data/figure_values.json'),
 'S14':('实际路线示例',MANU/'reproducibility/data/route_example.json'),
 'S15':('论文证据索引',MANU/'reproducibility/EVIDENCE_MAP.md'),
 'S16':('英文论文整合稿',MANU/'MaskCO_CIE_Manuscript.pdf'),
 'S17':('精确子问题证书',MANU/'reproducibility/data/supplementary/p9_exact_10_compiled.jsonl'),
 'S18':('原始固定适配评估',ROOT/'C-VRP_Cold-chainVehicleRoutingProblem/results/static_delivery/fixed_adapt_repeat03_20261022/RESULTS.md'),
}

def rows(name):
    return list(csv.DictReader((SUP/name).open(encoding='utf-8-sig')))
def f(x,n=3,sign=False):
    return format(float(x),('+' if sign else '')+f',.{n}f')
def ci(r,lo='lo',hi='hi'):
    return f'[{f(r[lo])}, {f(r[hi])}]'
def hyperlink(p,text,path):
    e=OxmlElement('w:hyperlink');e.set(qn('r:id'),p.part.relate_to(path.resolve().as_uri(),RT.HYPERLINK,is_external=True))
    rr=OxmlElement('w:r');pr=OxmlElement('w:rPr');col=OxmlElement('w:color');col.set(qn('w:val'),'245B7A');pr.append(col)
    rr.append(pr);t=OxmlElement('w:t');t.text=text;rr.append(t);e.append(rr);p._p.append(e)
def para(text,source=None,style=None):
    p=doc.add_paragraph(text,style=style);p.paragraph_format.widow_control=True
    md.append(text+'\n')
    if source:
        p.add_run(' ');hyperlink(p,f'[{source}]',sources[source][1]);md[-1]=text+f' [{source}]({sources[source][1].as_posix()})\n'
    return p
def page(title):
    if toc:doc.add_page_break()
    h=doc.add_paragraph(title,'Heading 1' if toc else 'Title');toc.append(title);md.append('\n## '+title+'\n')
def mi(s): return '<mi>'+escape(s)+'</mi>'
def mo(s): return '<mo>'+escape(s)+'</mo>'
def mt(s): return '<mtext>'+escape(s)+'</mtext>'
def row(*s): return '<mrow>'+''.join(s)+'</mrow>'
def sub(a,b): return '<msub>'+mi(a)+mi(b)+'</msub>'
def sup(a,b): return '<msup>'+mi(a)+mo(b)+'</msup>'
def frac(a,b): return '<mfrac>'+a+b+'</mfrac>'
def under(a,b): return '<munder>'+mo(a)+mi(b)+'</munder>'
math_transform=etree.XSLT(etree.parse(r'C:\Program Files\Microsoft Office\root\Office16\MML2OMML.XSL'))
def native_math(p,content):
    math=etree.fromstring(('<math xmlns="http://www.w3.org/1998/Math/MathML">'+content+'</math>').encode('utf8'))
    result=math_transform(math).getroot()
    ns={'m':'http://schemas.openxmlformats.org/officeDocument/2006/math'}
    for summation in result.xpath('.//m:nary',namespaces=ns):
        operand=summation.find(qn('m:e'))
        for term in list(summation.itersiblings()):
            if ''.join(term.xpath('.//m:t/text()',namespaces=ns)) in ['−','-','；']:
                break
            operand.append(term)
    p._p.append(result)
def equation(text):
    if text.startswith('python '):
        p=para(text)
        for r in p.runs:r.font.size=Pt(9)
        return
    p=doc.add_paragraph();p.alignment=WD_ALIGN_PARAGRAPH.CENTER
    latex_map={
        'B_j':r'B_j=\max\{a_i,C_{j-1}+d_{\mathrm{prev},i}/v\},\qquad C_j=B_j+s_i',
        'q_i':r'q_i=1-\rho(C_j-t_r),\qquad T_r=C_k+d_{\mathrm{last},0}/v',
        'u(r)':r'u(r)=p\sum_{i\in r}m_iq_i-c_dD_r-c_t(T_r-t_r)',
        'U =':r'U=\sum_r u(r),\qquad L=\sum_i pm_i-U',
        'k_min':r'k_{\min}(T)=60k_{\mathrm{ref}}\exp\left[-\frac{E_a}{R}\left(\frac1T-\frac1{T_{\mathrm{ref}}}\right)\right]',
        '插位':r'h_{a,i}+h_{i,b}-h_{a,b}',
        'w_ij':r'w_{ij}=u(\pi_{i+1},\ldots,\pi_j)\text{ if feasible};\quad w_{ij}=-\infty\text{ otherwise}',
        'V_0':r'V_0=0,\qquad V_j=\max_{0\leq i<j}\{V_i+w_{ij}\}',
        'Gap_L':r'\mathrm{Gap}_L=100\frac{U^*-U}{L^*},\qquad L^*=\sum_i pm_i-U^*'
    }
    md.append('$$\n'+next(v for k,v in latex_map.items() if text.startswith(k))+'\n$$\n')
    if text.startswith('B_j'):
        content=row(sub('B','j'),mo('='),mi('max'),mo('{'),sub('a','i'),mo(','),sub('C','j−1'),mo('+'),frac(sub('d','prev,i'),mi('v')),mo('}'),mt('；'),sub('C','j'),mo('='),sub('B','j'),mo('+'),sub('s','i'))
    elif text.startswith('q_i'):
        content=row(sub('q','i'),mo('='),mi('1'),mo('−'),mi('ρ'),mo('('),sub('C','j'),mo('−'),sub('t','r'),mo(')'),mt('；'),sub('T','r'),mo('='),sub('C','k'),mo('+'),frac(sub('d','last,0'),mi('v')))
    elif text.startswith('u(r)'):
        content=row(mi('u'),mo('('),mi('r'),mo(')'),mo('='),mi('p'),under('∑','i∈r'),sub('m','i'),sub('q','i'),mo('−'),sub('c','d'),sub('D','r'),mo('−'),sub('c','t'),mo('('),sub('T','r'),mo('−'),sub('t','r'),mo(')'))
    elif text.startswith('U ='):
        content=row(mi('U'),mo('='),under('∑','r'),mi('u'),mo('('),mi('r'),mo(')'),mt('；'),mi('L'),mo('='),under('∑','i'),mi('p'),sub('m','i'),mo('−'),mi('U'))
    elif text.startswith('k_min'):
        content=row(sub('k','min'),mo('('),mi('T'),mo(')'),mo('='),mi('60'),sub('k','ref'),mi('exp'),mo('{'),mo('−'),frac(sub('E','a'),mi('R')),mo('('),frac(mi('1'),mi('T')),mo('−'),frac(mi('1'),sub('T','ref')),mo(')'),mo('}'))
    elif text.startswith('插位'):
        content=row(mt('插位热图分数：'),sub('h','a,i'),mo('+'),sub('h','i,b'),mo('−'),sub('h','a,b'))
    elif text.startswith('w_ij'):
        content=row(sub('w','ij'),mo('='),mi('u'),mo('('),sub('π','i+1'),mo(','),mo('…'),mo(','),sub('π','j'),mo(')'),mt('（片段可行）；否则 '),sub('w','ij'),mo('='),mo('−∞'))
    elif text.startswith('V_0'):
        content=row(sub('V','0'),mo('='),mi('0'),mt('；'),sub('V','j'),mo('='),under('max','0≤i<j'),mo('{'),sub('V','i'),mo('+'),sub('w','ij'),mo('}'))
    elif text.startswith('Gap_L'):
        content=row(sub('Gap','L'),mo('='),mi('100'),mo('×'),frac(row(sup('U','*'),mo('−'),mi('U')),sup('L','*')),mt('；'),sup('L','*'),mo('='),under('∑','i'),mi('p'),sub('m','i'),mo('−'),sup('U','*'))
    else:
        raise ValueError(text)
    native_math(p,content)
def table(title,heads,values,widths=None):
    global table_count
    table_count+=1
    cap=doc.add_paragraph(f'表 {table_count}　{title}','Caption');cap.paragraph_format.keep_with_next=True
    t=doc.add_table(rows=1,cols=len(heads));t.alignment=WD_TABLE_ALIGNMENT.CENTER;t.autofit=False
    widths=widths or [6.5/len(heads)]*len(heads)
    for j,w in enumerate(widths):t.columns[j].width=Inches(w)
    for j,h in enumerate(heads):t.rows[0].cells[j].text=str(h)
    rep=OxmlElement('w:tblHeader');t.rows[0]._tr.get_or_add_trPr().append(rep)
    for vals in values:
        row=t.add_row()
        for j,x in enumerate(vals):row.cells[j].text=str(x)
    for i,row in enumerate(t.rows):
        trPr=row._tr.get_or_add_trPr();trPr.append(OxmlElement('w:cantSplit'))
        for j,cell in enumerate(row.cells):
            cell.width=Inches(widths[j]);cell.vertical_alignment=WD_CELL_VERTICAL_ALIGNMENT.CENTER
            tcpr=cell._tc.get_or_add_tcPr();borders=OxmlElement('w:tcBorders')
            for edge in ['top','left','bottom','right']:
                e=OxmlElement('w:'+edge);e.set(qn('w:val'),'single');e.set(qn('w:sz'),'4');e.set(qn('w:color'),'D9D9D9');borders.append(e)
            tcpr.append(borders)
            if i==0:
                sh=OxmlElement('w:shd');sh.set(qn('w:fill'),'E9EEF2');tcpr.append(sh)
            for p in cell.paragraphs:
                p.paragraph_format.space_after=Pt(3);p.paragraph_format.space_before=Pt(3);p.paragraph_format.line_spacing=1.0
                if i==0:p.paragraph_format.keep_with_next=True
                for r in p.runs:r.font.size=Pt(10.5);r.font.bold=(i==0)
    md.extend([f'\n**表 {table_count}　{title}**\n','| '+' | '.join(heads)+' |','| '+' | '.join(['---']*len(heads))+' |'])
    md.extend('| '+' | '.join(str(x).replace('\n','<br>') for x in vals)+' |' for vals in values);md.append('\n')
    return t
def figure(key,width=6.3):
    global fig_count
    fig_count+=1;entry=FIGURES[key]
    p=doc.add_paragraph();p.alignment=WD_ALIGN_PARAGRAPH.CENTER;p.paragraph_format.space_after=Pt(2);p.paragraph_format.keep_with_next=True
    p.add_run().add_picture(str(HERE/'figures'/f'{key}.png'),width=Inches(width))
    cap=f'图 {fig_count}　{entry["title"]}。'
    if key in ['13_factorial_effects','14_split_sources','17_enhanced_baseline','21_scenarios','23_checkpoints','25_rank_budget']:
        cap+='点为配对均值，横线为 95% 描述区间。'
    if entry['kind']!='实验结果':cap+=entry['kind']+'。'
    c=doc.add_paragraph(cap,'Caption');c.paragraph_format.keep_with_next=False
    q=doc.add_paragraph('数据／依据：'+entry['source'],'Caption');q.paragraph_format.space_after=Pt(6)
    md.append(f'\n![{cap}](figures/{key}.png)\n\n{cap} 数据／依据：{entry["source"]}\n')

# 1
page('MASKCO 静态冷链物流项目完整说明')
para('研究目标、算法机制、实验结果与复现入口','S01')
para('版本日期：2026 年 12 月 2 日。研究阶段：方法冻结与论文整合。')
para('本项目研究已知全部订单的静态冷链配送：在容量、时间窗、交付品质和回仓要求全部满足的前提下，使所有车辆的总净效益最大。冻结方法 MaskCO–OrderSplit 将掩码边重构、经济插位、跨车访问顺序搜索和动态规划分车连接起来。')
figure('01_overview')
table('最重要的结果',['问题','已有结果'],[
 ['完整方法是否有效','相对增强 ALNS：+40.248 U，95% 描述区间 [2.669, 88.586]。'],
 ['主要机制是否成立','Split 组合增量：学习引导 +60.756 U；距离引导 +56.782 U，两项校正区间均为正。'],
 ['结论适用到哪里','百客静态固定外部面板；学习收益存在来源和检查点差异，500 客受前向计算限制。']], [1.7,4.8])
para('全文区分算法示意、模型计算曲线和真实实验统计。数值结果沿用已完成实验，方法、权重与参数保持冻结。','S12')

# 2
page('阅读导航与术语')
para('业务读者可先阅读第 3—6 节的目标与约束、第 20—25 节的费用和情景分析；算法读者可重点阅读第 7—11 节及第 15—19 节；论文整合和复现可从第 32—36 节进入。章节位置以标题顺序为准。')
table('全文结构',['章节','内容与用途'],[
 ['1—2','项目结论与阅读导航'],['3—6','任务边界、数学模型、调度时钟与参数'],['7—11','掩码网络、候选修复、顺序提案、经济 Split 与控制器'],['12—14','数据来源、实验矩阵、统计单位和指标'],['15—19','同期四臂设计、主效应、来源差异、逐案例结果与计算代价'],['20—25','增强基线、广泛方法比较、实际路线、经济情景与重新规划'],['26—31','检查点稳定性、局部排序、预算诊断、精确最优值与规模边界'],['32—36','结论边界、项目工程、复现方式、证据和图表索引']], [1,5.5])
table('核心名称与记号',['名称','含义'],[
 ['MASKCO','原始掩码重构学习思想及本项目使用的网络基础。'],['MaskCO–OrderSplit','冻结的完整静态冷链方法；实现名称 ORDER_SPLIT。'],['ORDER_SPLIT_D','保留同框架与经济 Split，以距离代替神经引导的对照。'],['HYBRID / HYBRID_D','同期四臂中关闭跨车顺序与 Split 分支的学习版／距离版。'],['ALNS_NATIVE','在训练几何上锁定设置的增强 ALNS；原生全插位经济评价。'],['U / ΔU / L','净效益单位／配对净效益差／可控经济损失。'],['端点 / 案例 / 种子','一次方法运行的预算内终值／一个实例单位／一次搜索随机性。']], [1.8,4.7])

# 3
page('3　业务问题：在硬约束内最大化交付净效益')
para('所有客户在车辆出发前已知且必须完成配送。每条非空路线对应一辆同质车辆，车辆从同一仓库出发并返回仓库。一次求解同时决定客户访问顺序、客户所属路线、使用车辆数以及每辆车的可行出发时间。','S02')
figure('02_objective')
table('任务范围与约束',['项目','本研究设置'],[
 ['服务方式','静态、单仓、同质多车；每位客户恰好服务一次。'],['载重与车数','每车 20,000 kg；百客任务最多 100 条非空路线。'],['时窗','客户服务开始时刻必须落在原时间窗内。'],['品质','完成交付时品质保留率不低于阈值，主条件为 0.80。'],['回仓','完成最后一次服务后必须在仓库截止时间前返回。'],['配送限制','不拆分订单；每车只执行一趟；不含动态新增订单与取货。']], [1.4,5.1])
para('距离更短并不必然带来更高净效益。增加一条路线可能减少高货值订单在车上的时间，其品质价值收益可能超过新增距离和制冷费用。模型用同一个经济目标判断这种取舍。')

# 4
page('4　数学模型与关键量')
para('对访问顺序 r=(i₁,…,iₖ)，先给定车辆出发时刻 t_r，按顺序计算到达、等待、服务完成和回仓。品质年龄从本车出发开始，到该客户服务完成结束。','S03')
equation('B_j = max{a_i, C_(j−1) + d_(prev,i)/v}；C_j = B_j + s_i')
equation('q_i = 1 − ρ(C_j − t_r)；T_r = C_k + d_(last,0)/v')
equation('u(r) = p Σ_(i∈r) m_i q_i − c_d D_r − c_t(T_r − t_r)')
equation('U = Σ_r u(r)；L = Σ_i p m_i − U')
table('数学符号与单位',['符号','含义','单位'],[
 ['m_i','客户 i 的配送质量','kg'],['[a_i,b_i]','客户服务开始时间窗','min'],['s_i','客户服务持续时间','min'],['d_ij / v','路段距离／车辆速度','km；km/min'],['t_r / T_r','路线出发／回仓时刻','min'],['B_j / C_j','当前客户服务开始／完成时刻','min'],['q_i / ρ','交付品质保留率／每分钟衰减率','无量纲；1/min'],['p','单位质量的名义交付价值','U/kg'],['c_d / c_t','单位距离／单位车辆时间费用','U/km；U/(车·min)'],['L','品质损失、距离费用与制冷费用之和','U']], [1.3,3.7,1.5])
para('在强制覆盖且客户货量固定时，Σ p m_i 是常数，因此最大化 U 等价于最小化 L。报告相对改善时使用可控损失作为分母，避免大额固定货值把实际优化作用稀释。品质损失已经通过 q_i 扣除，不再从 U 中重复扣一次。')

# 5
page('5　时间、等待与品质：为什么出发时刻重要')
para('给定客户顺序，评价器向后计算最晚可行出发时刻，再向前计算时间线。适当延后出发可以把原本在路线上发生的等待吸收掉，从而缩短运输品质年龄，并减少车辆启程后的制冷持续时间。','S03')
figure('03_timeline')
figure('04_quality')
para('服务开始满足时间窗即可，服务完成可以晚于客户时间窗右端，但仍须满足品质和回仓约束。仓内等待不进入运输品质年龄；制冷费用覆盖车辆出发后的行驶、等待、服务和空载回仓。图中的品质曲线由冻结参数计算，不是食品品质实测数据。')

# 6
page('6　物理经济参数及其解释')
para('本项目采用文献支撑的组合数值模型，物性、货值比例和车辆成本来自不同来源后按公开规则形成共同口径。U 是以 1 km 距离费用定义的归一化单位，不对应直接可结算的企业利润。','S02')
table('冻结主条件参数',['参数','数值','解释'],[
 ['容量','20,000 kg','所有方法一致。'],['速度','1 km/min','共同恒定速度。'],['舱温／环境温度','275 K / 293 K','主条件恒温模型。'],['基准衰减率','3.08×10⁻⁶ /s','每分钟 1.848×10⁻⁴。'],['主品质阈值','0.80','研究接受条件。'],['单位名义货值','5/3 U/kg','保持文献货值与距离费用的相对比例。'],['距离费率','1 U/km','U 的归一化基准。'],['制冷费率','0.0972 U/(车·min)','恒温箱壁热负荷费用代理。'],['车辆启用费','0','当前目标没有单独启用费用。']], [1.5,1.8,3.2])
equation('k_min(T) = 60 k_ref exp{−E_a/R × (1/T − 1/T_ref)}')
para('主条件的箱壁热负荷为 1,944 W，乘以冻结费用系数得到 0.0972 U/(车·min)。热负荷代理不等于实测电功率。情景中的外界温度升高只改变相关制冷负荷，舱温保持 275 K。')
table('品质约束对应的最大运输年龄',['衰减参数','q≥0.80','q≥0.85'],[
 ['慢衰减（1.176×10⁻⁴/min）','1,700.68 min','1,275.51 min'],['基准（1.848×10⁻⁴/min）','1,082.25 min','811.69 min'],['快衰减（2.304×10⁻⁴/min）','868.06 min','651.04 min']], [2.9,1.8,1.8])
para('年龄上限由 (1−q_min)/ρ 解析得到，实际可行性还受客户时窗和回仓截止共同约束。')

# 7
page('7　完整算法：预测、修复与分车协同')
para('算法从共同可行车队出发，维护当前工作解和预算内最好可行解。神经网络负责为候选结构排序，严格冷链评价器负责判断可行性和真实净效益。所有被返回的客户序列都要完成独立评价。','S03')
figure('05_algorithm')
table('三个层面的搜索决策',['层面','决策','目标'],[
 ['候选结构','哪些插位、客户对或访问顺序值得优先尝试','用有限时间覆盖更有价值的邻域。'],['路线评价','每条候选路线怎样发车、品质是否合格、经济价值多少','保持目标和硬约束一致。'],['车队组合','哪些客户应重新分到不同车辆','改变路线边界，改善车队总价值。']], [1.2,2.7,2.6])
para('完整方法的作用不等同于“预测一条最短路线”。它是在持续扰动和修复中利用学习信息，并通过跨车顺序提案让动态规划重新选择分车边界。每个动作最终都以经济净效益筛选。')

# 8
page('8　掩码边重构网络与冻结训练')
para('网络保留节点的静态属性，隐藏部分车队边，再根据仍可见的边结构预测缺失邻接。移除客户时隐藏其关联边，不把原前后邻居之间的新连接伪装成已观察到的边。输出为对称边分数，但后续路线按有向访问顺序计算经济价值。','S03')
figure('06_network')
table('固定网络和训练设置',['项目','冻结设置'],[
 ['网络规模','256 维；16 层编码器、6 层解码器、8 个注意力头。'],['训练目标','掩码客户行的邻接交叉熵。'],['训练输入','训练划分上的可行启发式车队；三种衰减参数、两种品质阈值。'],['优化器','AdamW；学习率与权重衰减均为 10⁻⁴。'],['更新与批量','1,440 次更新；batch size 1；训练掩码 20 客。'],['主检查点','f0_r0；根种子 2000；沿用 repeat02 检查点。']], [1.4,5.1])
para('神经网络学的是结构重构任务，训练交叉熵不是业务收益。方法在求解阶段把边分数转化为候选排序，并由真实经济评价完成最终选择。')

# 9
page('9　经济修复：从短名单到严格插位评价')
para('一次热图预测后，算法对多个客户子集重复扰动和修复，以摊薄前向成本。候选短名单结合几何距离和热图信息，每一个候选位置均重新计算受影响路线的净效益。','S03')
figure('07_repair')
table('两种修复策略',['策略','客户选择与插位规则'],[
 ['贪心修复','优先考虑 6 个最小距离绕行插位，并补充最多 6 个热图排序插位；最终按经济边际增益选择。'],['Regret-2','优先处理“错过最佳位置后损失最大”的客户；使用 8 个候选插位，并保护最短可行绕行。'],['单客户路线','始终保留，以支持完整强制覆盖。'],['短名单不可行','贪心修复继续按距离扫描其他插位，直到找到可行选择。']], [1.35,5.15])
equation('插位热图分数：h_(a,i) + h_(i,b) − h_(a,b)')
para('热图分数只改变尝试顺序；插入后的等待、品质损失、距离和制冷费用均由评价器重新计算。通过这一分工，候选排序可以使用代理信息，而最终结果保持统一业务目标。')

# 10
page('10　跨车顺序与经济动态规划分车')
para('每三轮尝试选择两到四条相近完整路线，合计不超过 24 个客户。路线的随机拼接、局部逆序和移位产生一个覆盖这些客户的完整访问顺序，动态规划再决定在哪里断开、分成几辆车。','S03')
figure('08_split')
equation('w_ij = u(π_(i+1),…,π_j)，若该连续片段可行；否则 w_ij = −∞')
equation('V_0 = 0；V_j = max_(0≤i<j) {V_i + w_ij}')
table('Split 子问题的含义',['项目','说明'],[
 ['状态 V_j','覆盖给定顺序前 j 位客户的最大净效益。'],['转移','选择最后一条路线所覆盖的连续片段。'],['候选规模','24 客顺序最多有 24×25/2=300 个连续片段。'],['回溯','从最后一个状态恢复路线切点和车辆划分。'],['最优性范围','给定候选顺序时精确；全体顺序和路线组合仍由启发式搜索。']], [1.45,5.05])
para('当前消融识别的是“相近路线分组、跨车顺序提案和经济 Split”的组合贡献。这种组合让原本分属不同车辆的客户重新组织，而不要求逐个小插位动作逐步跨越路线边界。')

# 11
page('11　在线控制器、预算与固定参数')
para('每个搜索轮包含神经前向、短时策略试选和重复修复。策略试选比较距离、原始热图、距离校准热图与两种修复规则；选择当轮试运行后经济价值最好的方案继续搜索。','S01')
figure('09_epochs')
table('冻结在线配置',['配置项','数值／规则'],[
 ['搜索预算','模型就绪后 60 秒，单物理 CPU 核。'],['时间计入','实例特征构建、前向、修复、Split、终值评价和选择。'],['掩码','每轮 40 客，热图在轮内复用。'],['轮预算','1.6 秒，包含神经前向，并受剩余总时间截断。'],['Split','每三轮一次；2—4 条路线、≤24 客；局部最多 0.30 秒。'],['回到最好解','每四轮一次；工作解采用有界退火式接受。'],['校准','距离与热图名次的裁剪对数比；冻结权重 0.25。'],['预算内终值','只选截止前已完成独立评价的最好可行车队。']], [1.5,5])
para('模型加载和与实例无关的准备不计入主在线预算；规模实验的形状编译也单独处理。后续进程清理时间与预算内解质量分开记录。')

# 12
page('12　数据来源与共同任务映射')
para('主要外部面板包含三类不同来源的 26 个百客案例：货运订单日、低重叠路由几何和城市零售布局。它们经明确的数据映射进入相同的冷链经济任务，保留真实来源及映射身份。','S04')
figure('10_sources')
table('三来源面板',['来源','选择与映射','解释单位'],[
 ['VRPPDL','比利时与荷兰各周一至周五，源索引 1；保留首 100 个合格 depot-0 配送。秒转分钟，货量按源容量比例映射。','10 个订单日；共享一个运营商背景。'],['XTW','n716、749、766、801、819、876、936、979；各取首 100 客。距离、时窗、服务时长同步缩放，保持相对比例。','8 个低重叠几何案例。'],['RWVRP','8 个城市／区域，Medium 与 Large 两档；各取首 100 客，容量从 18 托盘映射到 20 吨。','8 个城市布局；订单属性来自源基准建模。']], [1,3.65,1.85])
para('RWVRP 的城市为萨格勒布、巴西利亚、大哥本哈根、鲁尔区、新加坡、墨尔本、大开罗和旧金山湾区。来源坐标、订单模型与运输模型属于不同层面的证据，研究结果对应共同冷链场景下的算法比较。')

# 13
page('13　实验矩阵：每一组实验回答一个问题')
para('实验批次分别估计不同问题。原广泛比较用于完整方法的相对表现，增强 ALNS 用于更强传统实现，四臂确认用于核心机制，P6—P10 解释物理情景、学习稳定性、精确解和规模表现。','S15')
table('主要证据矩阵',['实验','规模／完成量','回答的问题'],[
 ['原广泛比较','26×3×16＝1,248 端点','与 12 个外部方法及 3 个内部对照比较。'],['同期四臂','26×3×4＝312 端点','学习与 Split 两因素；组合贡献和交互。'],['P7 增强 ALNS','312 外部端点；48 开发端点','完整方法对更强原生传统实现的表现。'],['P6 冷链情景','9×9×3×3＝729 端点；648 复评','经济与品质参数变化；旧路线与重新规划。'],['P8 完整控制器','9×3×5＝135 端点','三冻结检查点的在线稳定性。'],['P8 排序预算','9×3×8×2＝432 端点','原始／校准排序与时间／工作预算差异。'],['P8 固定状态','26 案例、78 状态、156 掩码、1,560 客户对照','候选排序的局部插位质量。'],['P9 精确子问题','6 个证书；6×3×3＝54 端点','相对于可证明最优值的差距。'],['P10 原生规模','3×4×3×3＝108 端点','50／100／200／500 客的真实执行。']], [1.4,2.55,2.55])
para('同一个案例可用于多个后续诊断，因此不能把全部端点相加后当作独立测试样本数。主要外部面板曾按预先规则选择；后续补充实验复用已使用面板，属于冻结方法的重复确认。')
para('历史、前瞻选择和压力比较合计涉及 62 个不同案例与 2,976 个方法端点，该较大数字保留原批次身份；核心补充结论仍以本页列出的对应面板和分母解释。','S04')

# 14
page('14　统计口径：先配对，再汇总')
para('每对方法使用相同案例和搜索种子，先计算净效益差，再平均该案例的三个种子。来源内平均后，三个来源各占三分之一，避免案例较多的来源自动获得更大权重。','S04')
figure('11_statistics')
table('结果解释规则',['指标／规则','定义'],[
 ['ΔU','前一方法减后一方法；正值表示前一方法净效益更高。'],['来源等权','(VRPPDL 均值＋XTW 均值＋RWVRP 均值)/3。'],['案例改善数','先平均种子，再数 ΔU>阈值的案例，不计为独立种子胜率。'],['描述性区间','来源内重采样案例，保留其全部配对种子。'],['四臂主比较','C、D 两项给出 97.5% 百分位区间，按两比较 Bonferroni 分配。'],['其他区间','通常为 95% 描述性区间；多情景结果属于探索性描述。']], [1.6,4.9])
para('四臂与增强 ALNS 分别使用 10,000 次分层 bootstrap；原广泛比较与固定状态诊断采用其原登记的 20,000 次重采样。区间描述当前来源案例的变异，不直接构成面向所有企业和城市的总体保证。')

# 15
page('15　核心消融：同核同期的四臂设计')
para('四臂确认覆盖 26 案例、三个新的配对种子 68701—68703。每案例使用同一物理核；区组内轮换运行顺序；78 个案例—种子区组具有完全相同的初解。所有 312 个端点均完成独立复算。','S05')
figure('12_factorial_design')
table('四臂的共同部分与差异',['实现','边引导','跨车顺序＋经济 Split'],[
 ['HYBRID_D','距离','关闭'],['HYBRID','冻结 f0_r0 学习控制器','关闭'],['ORDER_SPLIT_D','距离','开启'],['ORDER_SPLIT','冻结 f0_r0 学习控制器','开启']], [2.15,2.45,1.9])
para('四臂共享移动掩码、试选时间、贪心和 regret 修复、接受与重启机制。含学习的 156 个端点均执行前向，含 Split 的 156 个端点均执行顺序搜索，避免把未执行模块的运行混入机制结论。')
para('C、D 是预先指定的 Split 主比较；A、B 为学习的条件增量；交互为 B−A，也等于 C−D。')

# 16
fac=rows('factorial_confirm01/summary.csv')
page('16　主结果：Split 组合在两种引导下均有收益')
para('学习引导下，加入跨车顺序与经济 Split 平均增加 60.756 U；距离引导下增加 56.782 U。两项主比较的 97.5% 校正区间均为正，三个搜索种子分别计算的来源等权增量也都为正。','S05')
figure('13_factorial_effects')
table('四臂配对结果',['比较','ΔU（U）','95% 描述区间','改善案例'],[
 [name,f(r['U']),ci(r),r['wins']+'/26'] for name,r in zip(['C：Split，学习','D：Split，距离','A：学习，无 Split','B：学习，有 Split','交互'],fac)], [1.8,1,2.6,1.1])
para('C 的 97.5% 区间为 [30.069, 93.171] U；D 为 [32.302, 79.731] U。本批学习增量为正，但交互区间跨零，不能据此主张稳定的超加性协同。图中误差线统一表示 95% 描述区间。')

# 17
page('17　来源差异与经济机制')
para('Split 收益在 VRPPDL 和 XTW 上较明显，RWVRP 上较小且区间跨零。把来源拆开可以看到：整体正增益不是要求每个来源、每个案例都获益。','S05')
figure('14_split_sources')
table('Split 对费用的影响（单位：U）',['比较','品质损失变化','距离费用变化','制冷费用变化','净效益变化'],[
 [label,f(r['quality_loss_U']),f(r['distance_cost_U']),f(r['refrigeration_U']),f(r['U'])] for label,r in zip(['学习引导','距离引导'],fac[:2])],[1.15,1.35,1.35,1.35,1.3])
para('费用列的负值表示费用减少。学习引导时，Split 同时降低品质损失、距离费用和制冷费用；距离引导时，主要依靠更高交付品质抵消额外运输支出。两种路径都由统一净效益目标评价。')
para('该实验支持完整 Split 分支的价值；尚不能把增益精确分摊给路线分组、顺序扰动和动态规划这三个内部步骤。')

# 18
page('18　逐案例消融：总体结果背后的分布')
para('每个格子是同一案例三个配对种子的平均差。五列依次为学习条件 Split、距离条件 Split、无 Split 学习、有 Split 学习与交互。完整案例标签对应 case_labels.csv。','S05')
figure('15_case_effects',width=5.65)
para('颜色以零为中心，数字保留有正有负的案例表现。XTW 的较大收益提高了来源宏平均，RWVRP 多数效应接近零；此图用于展示异质性，未对单格执行显著性筛选。')

# 19
page('19　计算代价：学习占用时间，也改变搜索机会')
para('主比较控制的是同一墙钟预算。因此含学习的方法需要在前向和搜索之间分配时间，距离版可以把省下的时间用于更多重构。比较的是完整在线策略的净效果。','S05')
figure('16_execution')
ex=rows('factorial_confirm01/execution_summary.csv')
table('同期四臂实际执行均值',['实现','重构次数','前向秒','顺序提案数'],[
 [r['arm'],f(r['iterations'],0),f(r['forward_s']),f(r['split_orders'],0)] for r in ex],[2.1,1.55,1.2,1.65])
para('两个神经臂平均前向约 7.29 秒；所有端点均完成有效搜索。CPU 时间与墙钟时间比值接近 1，选定终值均在预算内完成。次数是每次运行的平均值，不是合并后的独立试验数。')
para('少做一些重构而得到更高收益，说明候选结构和经济选择能够补偿部分计算成本；它不能单独证明网络前向是唯一因果因素，后续受控预算诊断进一步分开考察。')

# 20
page('20　增强 ALNS：完整方法的更强传统参照')
para('增强 ALNS 保留原选择与接受框架，将完整冷链插位评价放入原生代码。移除量 10 沿用训练开发结果，48 个原生开发端点在两类训练几何上选择冷却率 0.995，再锁定进入外部比较。','S06')
figure('17_enhanced_baseline')
p7=rows('p7_external04/summary.csv')
table('增强传统比较的结果',['比较','ΔU（U）','95% 描述区间','改善案例'],[
 [lab,f(r['U']),ci(r),r['wins']+'/26'] for lab,r in zip(['完整−增强','距离版−增强','增强−原 ALNS','完整−距离版'],p7)],[1.8,1,2.6,1.1])
para('完整方法相对增强 ALNS 改善 40.248 U，17/26 个案例改善。增强 ALNS 本身相对原实现提高 25.859 U，表明传统实现的增强具有实质作用。学习在此独立批次相对距离版的区间跨零，应与同期四臂结果分开呈现。')

# 21
page('21　原广泛比较：十二外部方法的来源排序')
para('原主要面板比较 12 个外部算法，并额外保留 3 个内部对照。图中仅列完整方法与 12 个外部方法，以每个来源的平均净效益排序；内部距离对照在专门消融中解释。','S13')
figure('18_ranks')
values=json.loads((DATA/'figure_values.json').read_text(encoding='utf8'))
broad_rows=[]
for key,panel in values['panels'].items():
    stat=panel['contrasts'][panel['strongest_external']]
    broad_rows.append([key.replace('-p100',''),panel['strongest_external'],f(stat['mean']),f'[{f(stat["ci95"][0])}, {f(stat["ci95"][1])}]'])
table('相对每来源最强外部方法',['来源','最强外部方法','ΔU（U）','95% 描述区间'],broad_rows,[1.2,1.5,1.15,2.65])
para('完整方法在三个来源的平均排名均为第一，26 个案例全部进入前三，其中 19 个案例第一。RWVRP 的均值增益较小，区间跨零。最强外部比较对象按来源整体均值确定，区间条件于该已观察身份。')

# 22
page('22　对比方法的身份与经济取舍')
para('对比控制统一部署预算、共同初解和最终评价，但算法的内部目标及训练资源不同。因而这些结果表明指定适配与预算下的性能，不等于对原论文全部方法能力作统一结论。','S04')
table('十二外部方法的适配类别',['类别','方法','本项目使用方式'],[
 ['传统搜索','ALNS、VNS','使用任务适配的冷链邻域与经济评价。'],['学习破坏','NDS-Econ','作者百客时窗破坏策略；经济边际收益重新插入。'],['本地冷链适配','CaR、DeepACO、POMO、AttentionModel','各使用本地冷链训练检查点，11,400 更新。'],['作者预训练迁移','RouteFinder、CaDA、MVMoE、RRNCO','迁移作者策略，由共同冷链模型约束可行性。'],['混合遗传搜索','PyVRP','内部使用费用代理；最终车队以完整经济目标复评。']], [1.35,2.25,2.9])
figure('20_cost_decomposition')
para('增强 ALNS 比较中，完整方法减少品质损失 118.540 U，同时增加距离费用 71.168 U、制冷费用 7.124 U，净增益 40.248 U。这是以额外运输投入换取更高交付价值的具体结果。','S06')

# 23
page('23　实际路线示例：怎样用车队结构换取收益')
para('示例来自比利时周一百客实例 vrppdl_be_mo_1_f_p100，搜索种子 65001。两张图使用相同客户坐标和仓库，展示原 ALNS 与完整方法各自选定的真实路线。','S14')
figure('19_routes')
route=json.loads((DATA/'route_example.json').read_text(encoding='utf8'));a=route['fleets']['ALNS'];b=route['fleets']['ORDER_SPLIT']
table('示例中的车队经济量',['指标','原 ALNS','完整方法'],[
 ['车辆数',len(a['routes']),len(b['routes'])],['距离（km）',f(a['distance_km'],2),f(b['distance_km'],2)],['品质损失（U）',f(a['quality_loss_U'],2),f(b['quality_loss_U'],2)],['制冷费用（U）',f(a['refrigeration_U'],2),f(b['refrigeration_U'],2)],['净效益（U）',f(a['net_benefit_U'],2),f(b['net_benefit_U'],2)]],[2.5,2,2])
para('完整方法多用两辆车，品质损失减少约 85.65 U，距离和制冷费用增加约 60.08 U，净增益约 25.57 U。图中的橙圈标出最大货量客户，两方法对它的交付品质均约 98.32%；车队改进并非必须通过改变这一位客户实现。')
para('主目标没有车辆启用费。若只对这两组固定路线补加每车约 12.78 U 的启用费，其差额即可抵消上述收益；这不是加入该费用后重新求解的结果。')

# 24
page('24　冷链情景：品质与成本改变后的表现')
para('P6 预先在每来源选取标识排序的首、中、末三个案例，共九案例。九情景、三个种子和三个方法形成 729 个端点。每个情景独立重新求解，完整方法与增强 ALNS 的配对差见图。','S07')
figure('21_scenarios')
table('情景变化的含义',['维度','设置'],[
 ['品质动力学','慢衰减、基准、快衰减，舱温均为 275 K。'],['品质要求','主阈值 0.80；强化情景 0.85。'],['经济比例','货值 ×0.5 或 ×2；距离费率或制冷费率 ×2。'],['环境温度','293 K 改为 303 K，舱内恒温设置不变。']], [1.5,5])
para('品质阈值 0.85 情景的均值为 +31.855 U，描述区间 [10.973, 50.366]。货值翻倍和距离单价翻倍下分别为 −33.391 与 −42.102 U，区间均跨零。情景比较反映冻结策略随参数变化的表现，不构成重新调参后的最优配置。')

# 25
page('25　重新规划：恢复可行与提高价值是两件事')
para('将基准路线原样放入变化情景复评，共得到 648 条固定车队评价。旧路线不可行时记录约束失效和恢复可行，不给不可行旧路线填入有限的经济增益；旧路线可行时才报告重新规划净收益。','S07')
figure('22_replanning')
table('约束变化下的路线可行性',['情景','每种方法基准路线失效','重新求解'],[
 ['快衰减','9/27 条固定车队不可行','对应重新求解全部可行。'],['品质阈值 0.85','9/27 条固定车队不可行','对应重新求解全部可行。'],['货值翻倍','27/27 条固定车队仍可行','可比较新旧车队净效益。']], [1.6,2.6,2.3])
para('货值翻倍时，完整方法、距离版、增强 ALNS 的平均重新规划收益依次为 170.771、196.245、315.856 U。这是每种方法与自身旧路线的比较，不能把它当作三方法之间的直接排名。')
para('所有订单在新一次求解前已知，这里研究的是参数改变后的静态重新规划。独立重新求解的个别结果可以比旧可行路线更差，完整配对记录保留这些结果。')

# 26
page('26　学习收益：冻结检查点之间并不一致')
para('九案例完整控制器重复比较距离、经济代理及三份既有冻结检查点，共 135 个端点。该实验用于评估学习的稳定性，主方法始终使用 f0_r0。','S08')
figure('23_checkpoints')
fw=[r for r in rows('fullwall02r1/summary.csv') if r['arm'].startswith('f0_')]
table('完整控制器相对距离版',['检查点','ΔU（U）','95% 描述区间'],[
 [r['arm'],f(r['vs_distance_U']),ci(r,'vs_distance_U_lo','vs_distance_U_hi')] for r in fw],[1.4,1.5,3.6])
para('f0_r0 和 f0_r1 的均值为负，区间跨零；f0_r2 在该九案例面板上为正。三个检查点相对经济代理的区间均跨零。与 26 案例四臂结果结合，合理结论是学习在部分来源和配置中带来增益，其跨检查点稳定性仍有限。')
table('学习结论的三个层次',['层次','已观察结果'],[
 ['局部排序','训练热图优于随机初始化的平均插位遗憾。'],['完整在线控制器','收益取决于来源、检查点、候选机会和计算时间。'],['冻结方法身份','主检查点不因补充结果改变；所有结果保留原分析身份。']], [1.6,4.9])

# 27
page('27　固定状态诊断：热图到底改善了什么')
para('固定状态实验在相同车队状态、掩码与客户上比较候选短名单。插位遗憾表示短名单中最好可行插位相对于全插位参照损失的经济价值；数值越小，局部候选覆盖越好。','S11')
figure('24_fixed_state')
table('训练热图与代理排序',['排序','遗憾（U）','最优插位召回率'],[
 ['距离','5.8465','92.03%'],['经济代理','4.7476','97.64%'],['f0_r0 原始','4.1727','91.39%'],['f0_r1 原始','4.6482','91.81%'],['f0_r2 原始','4.0016','91.51%']],[2.3,1.7,2.5])
para('训练热图的平均遗憾低于随机初始化，但三份原始热图相对距离的遗憾差区间均跨零。遗憾与最优插位召回率衡量不同性质：错过最佳位置的次数和错过时的价值损失不能互相替代。')
para('该实验覆盖 26 案例、78 状态、156 个共同掩码及 1,560 个逐客户比较，是局部决策证据，不能直接替代完整在线求解的效益比较。')

# 28
page('28　排序与预算：同时间和同工作量的差别')
para('受控排序实验固定同一搜索实现，比较距离、经济代理、三检查点原始热图和三检查点校准热图，共八种排序、两个预算、432 个端点。该批没有随机初始化对照。','S09')
figure('25_rank_budget')
table('两种预算的控制对象',['预算','固定量','仍可不同的量'],[
 ['墙钟预算','60 秒在线时间','前向时间、重构次数、路线请求数。'],['固定工作量','20 轮、87,040 次重构；每个合格路线包 512 个 Split 顺序提案','每次重构所引起的具体路线评价次数。']], [1.2,3.0,2.3])
para('所有原始与校准热图相对距离排序的区间均跨零。固定工作量下原始热图均值为正，墙钟条件下方向随检查点变化；校准收益也依赖检查点和预算。')
para('固定工作量下，f0_r1 与 f0_r2 的“校准减原始”分别为 −82.904 U 和 −36.396 U，描述区间分别为 [−128.985, −8.886] 与 [−58.841, −8.853]。因此冻结校准不作为稳定独立创新收益。')

# 29
page('29　小规模精确最优值：验证完整求解质量')
para('六个十客户子问题来自既有真实案例，各保留原客户属性。枚举可行有序路线并做集合划分动态规划，得到精确目标证书；三方法按原生十客户尺寸各运行三个种子和 60 秒。','S17')
figure('26_exact')
equation('Gap_L = 100 × (U* − U) / L*；L* = Σ_i p m_i − U*')
table('六个精确子问题汇总',['方法','平均 Gap_L','最大 Gap_L','最优命中'],[
 ['ORDER_SPLIT','0.000000%','0.000000%','18/18'],['ORDER_SPLIT_D','0.000000%','0.000000%','18/18'],['ALNS_NATIVE','4.418937%','17.484893%','3/18']],[2.1,1.45,1.45,1.5])
para('两条 ORDER_SPLIT 方法的最大净效益误差为约 1.82×10⁻¹² U，低于 10⁻⁶ U 的判定容差。两臂同时达到最优支持完整框架解质量，但不识别学习模块的独立优势。','S10')
para('增强 ALNS 在这里沿用百客开发时锁定的移除量 10，等于一次移除全部十客户。结果描述该锁定配方在六个子问题上的表现，不代表为小规模重新调参后的全部传统方法。')

# 30
page('30　规模解质量：百客附近有效，大规模受限')
para('规模实验来自 XTW-n716、n819、n979 三个母实例，分别取首 50、100、200、500 客。三方法、三种子形成 108 个正式端点，使用真实尺寸特征、神经前向、原生重构、Split 和严格评价。','S10')
figure('27_scale_quality')
sc=rows('sized_native01r1/scale_contrasts.csv')
table('按母实例平均后的规模效应',['客户数','完整−增强 ALNS','距离版−增强 ALNS','完整−距离版'],[
 [r['N'],f(r['order_minus_classical_U']),f(r['distance_minus_classical_U']),f(r['order_minus_distance_U'])] for r in sc],[.8,1.9,1.9,1.9])
para('单位均为 U。50 客完整方法均值优于增强 ALNS，100 客接近，200 客和 500 客下落后。两面板纵轴不同，以保留小规模差异并显示 500 客的大幅变化。')
para('三个规模母实例不是每个尺寸各新增三个独立几何。客户数在同一母实例内嵌套，统计先在母实例内平均种子，再对三个母实例等权。')

# 31
page('31　规模计算边界：前向挤占有效搜索时间')
para('规模增长时，权重和全部搜索设置保持固定；车辆上限扩展为 K≤N。神经版在 500 客时平均前向耗时 55.352 秒，九个正式端点中有七个未完成重构，只返回共同初解。','S10')
figure('28_scale_runtime')
es=[r for r in rows('sized_native01r1/execution_summary.csv') if r['arm']=='ORDER_SPLIT']
table('完整方法的规模执行情况',['客户数','前向均值（s）','前向占 60 秒比例','只返回初解'],[
 [r['N'],f(r['forward_s']),f(float(r['forward_s'])/60*100,1)+'%',r['initial_only']+'/9'] for r in es],[1,1.7,2.1,1.7])
para('固定 1.6 秒轮窗口包含推理。前向过长时，同一轮内可用于重构的时间被耗尽；因此图中“其余时间”也不能全部等同于有效搜索。这一现象解释了冻结配置在 500 客条件下的计算瓶颈。')
para('所有选定终值均在 60 秒内完成评价；实际搜索或库清理可以稍后退出。完整方法、距离版、增强 ALNS 的最大搜索结束时刻分别为 60.996、60.009、61.661 秒，截止后的改善不计入终值。')

# 32
page('32　研究结论与适用边界')
para('当前证据足以组织一篇百客静态冷链方法论文：完整方法比较、同预算机制确认、冷链情景、小规模最优证书和规模边界已经形成相互补充的论证。主结论围绕经济路线重构和跨车顺序分车展开。','S12')
table('证据支持的结论',['结论','证据范围'],[
 ['完整方法有竞争力','固定三来源百客面板，原广泛比较与增强 ALNS 比较。'],['Split 组合具有同预算贡献','同期四臂的 C、D 两项主比较，校正区间均为正。'],['能够进行经济取舍','品质价值、距离与制冷费用分解，以及真实车队示例。'],['可响应冷链条件变化','九情景下重新求解，品质收紧时恢复可行。'],['小问题可达到精确最优','六个十客户问题，两条 ORDER_SPLIT 臂均 18/18 命中。'],['计算边界明确','三个规模母实例中 500 客前向和重构瓶颈可观察。']], [2.2,4.3])
para('局限与解释边界','',style='Heading 2')
para('后续确认复用既有面板，不能再称为新的盲测。订单日共享运营商，城市与几何数量有限；搜索种子不是新增独立空间样本。多情景和逐来源区间以描述为主。')
para('学习增量存在来源、检查点与预算依赖；交互和校准未形成稳定优势。Split 消融识别整个分支，内部步骤贡献尚未单独分离。')
para('经济参数是明确的数值模型，未经过企业实测标定；恒温品质、线性价值映射、零车辆启用费和既定容量共同限定适用条件。规模结果不支持当前冻结配置的大规模优势。')

# 33
page('33　工程结构：从输入到论文的证据路径')
para('项目将公开源数据、任务配置、求解核心、实验结果与论文材料分开保存。当前中文说明直接读取论文整合包内的归档数据表，原始实验与冻结实现保持各自目录。','S15')
figure('29_project_map')
table('主要入口（路径相对项目根目录）',['用途','路径'],[
 ['当前状态','C-VRP_Cold-chainVehicleRoutingProblem/项目当前状态.md'],['配置','C-VRP_Cold-chainVehicleRoutingProblem/configs/static_delivery/publication_model_v1.json'],['求解入口','C-VRP_Cold-chainVehicleRoutingProblem/scripts/static_profit/run.py'],['冻结实现','research/paper_preparation_20261023/bottleneck_plan/supplementary_20261127/factorial_confirm01/'],['英文论文','research/paper_preparation_20261023/manuscript_cie_20261130/'],['中文说明','research/paper_preparation_20261023/project_guide_zh_20261202/']], [1.3,5.2])
para('冻结核心包括 pool_search.py、masked_repair.cpp、block_split.py、split_order.cpp、calibration.py 和 calibrated.json。当前 f0_r0 的身份见 p8_fixed_state.json；原始模型权重按既有检查点目录保存。')

# 34
page('34　复现与使用：读者应该从哪里开始')
para('复核论文数值和重新运行优化器是两个不同层次。当前说明的图表可直接从归档 CSV 重新生成，不需要启动训练或远端求解。完整方法运行则需要对应源实例、冻结权重和编译环境。','S15')
table('复现层次与可用材料',['层次','入口','得到的内容'],[
 ['阅读论文','英文 PDF 与本中文说明','方法、证据、解释范围。'],['检查图表数值','manuscript_cie_20261130/reproducibility/data/','端点、案例汇总、配对均值、区间。'],['重画本说明图','本目录 build_figures.py','29 幅 PNG、PDF、SVG 及标签对应表。'],['重建可编辑说明','本目录 build_document.py','Word 与 Markdown 同源正文。'],['重新求解实验','原始批次 plan.json 与冻结实现','需原数据、权重、依赖和相同预算条件。']], [1.5,2.6,2.4])
para('在项目根目录使用已有 Python 环境，仅重建本文档与图表：')
equation('python -B research/paper_preparation_20261023/project_guide_zh_20261202/build_figures.py')
equation('python -B research/paper_preparation_20261023/project_guide_zh_20261202/build_document.py')
para('绘图依赖 NumPy、pandas、Matplotlib；Word 编写使用 python-docx、lxml 和本机 Office 公式转换器，具体环境见 README。数学公式为原生可编辑公式；PNG 用于图表嵌入，PDF/SVG 用于进一步排版。来源数据保留原批次和比较对象。')
para('当前交付阶段是方法冻结后的论文整合：英文匿名稿、Overleaf 工程、图表与复现材料已经整理；作者、单位、资助和投稿声明由作者审定。小时实验任务保持关闭。','S16')

# 35
page('35　证据索引与项目演进')
para('本说明引用项目内部可直接打开的原始说明、结果表和论文包。主方法的冻结日期为 2026 年 11 月 30 日，英文整合稿交付日期为 12 月 1 日。本中文说明以这些当前材料为基础。')
table('阶段与当前身份',['阶段','材料状态'],[
 ['基础静态适配','repeat03 完成 12 个检查点与 705 单元；当时对 ALNS 的宏平均为 −119.0165 U，属于基础适配结果。'],['方法发展','掩码经济重构、跨车访问顺序与经济 Split 逐步形成当前完整方法。'],['机制与边界补充','P6—P10 和同期四臂均完成，正负结果共同进入当前论文。'],['方法冻结','固定 ORDER_SPLIT、f0_r0 与全部控制器设置，进入文稿整合。']], [1.4,5.1])
para('基础适配与当前完整方法不是同一个算法版本，不能用基础适配的结果替换当前方法证据，也不能把当前增益回写到历史版本。','S18')
for key in ['S01','S02','S03','S04','S05','S06','S07','S08','S09','S10','S11','S12','S13','S14','S15','S16','S17','S18']:
    p=doc.add_paragraph();p.paragraph_format.space_after=Pt(2)
    hyperlink(p,f'[{key}] {sources[key][0]}',sources[key][1])
    for r in p.runs:r.font.size=Pt(9)
    md.append(f'- [{key} {sources[key][0]}]({sources[key][1].as_posix()})')

# 36
page('36　图表目录与文件说明')
para('全文图表均可在配套目录独立使用。算法和工程结构图明确标注为示意；品质曲线为参数解析计算；结果图由归档数值生成。所有原始数值表的精度保留在配套数据中，正文按阅读需要四舍五入。')
table('图形内容目录',['图号','内容'],[
 ['1—4','项目结构、经济目标、路线时间线与品质曲线。'],['5—9','完整算法、网络、插位修复、经济 Split、轮次控制。'],['10—12','来源组成、统计层次、四臂设计。'],['13—16','四臂主效应、来源效应、逐案例热图、计算开销。'],['17—20','增强基线、广泛排序、费用分解、实际路线。'],['21—25','九情景、重新规划、检查点、固定状态、排序预算。'],['26—28','小规模精确解、规模质量、规模计算。'],['29','项目工程与证据路径。']], [1.1,5.4])
table('配套文件',['文件／目录','用途'],[
 ['MASKCO_项目完整说明_20261202.docx','可编辑正文、原生表格和嵌入图。'],['MASKCO_项目完整说明_20261202.pdf','与 Word 对应的固定版式阅读版。'],['MASKCO_项目完整说明_20261202.md','便于检索和版本维护的文本。'],['figures/','29 幅图，各包含 PNG、PDF 和 SVG。'],['build_figures.py / build_document.py','图表和正文构建程序。'],['figure_catalog.json','每幅图的类型与数据来源。'],['case_labels.csv','逐案例消融热图标签与原实例名的映射。'],['fixed_state_summary.csv','固定状态排序的来源等权汇总。']], [3,3.5])
para('论文的主线是：在统一冷链经济目标下，通过掩码结构重构和跨车访问顺序搜索，以经济动态规划重新分配路线边界。完整方法的比较结果、同期机制实验和清晰的规模边界共同构成研究说明。')

out=HERE/'MASKCO_项目完整说明_20261202.docx'
doc.save(out)
(HERE/'MASKCO_项目完整说明_20261202.md').write_text('\n'.join(md),encoding='utf8')
(HERE/'document_summary.json').write_text(json.dumps({'sections':len(toc),'figures':fig_count,'tables':table_count,'headings':toc,'source_links':len(sources)},ensure_ascii=False,indent=2),encoding='utf8')
print(json.dumps({'docx':str(out),'sections':len(toc),'figures':fig_count,'tables':table_count},ensure_ascii=False))
