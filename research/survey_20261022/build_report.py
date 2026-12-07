import json, re, csv
from pathlib import Path
from docx import Document
from docx.shared import Cm, Pt, RGBColor
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.enum.table import WD_TABLE_ALIGNMENT, WD_CELL_VERTICAL_ALIGNMENT
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.opc.constants import RELATIONSHIP_TYPE as RT

B=Path(__file__).parent
ROOT=B.parents[1]
chapters=json.loads((B/'report_content.json').read_text(encoding='utf-8'))
refs=json.loads((B/'references_enriched.json').read_text(encoding='utf-8'))
journals=json.loads((B/'journals.json').read_text(encoding='utf-8'))
evidence=json.loads((B/'project_evidence.json').read_text(encoding='utf-8'))
doc=Document();sec=doc.sections[0]
sec.page_width=Cm(21);sec.page_height=Cm(29.7)
sec.top_margin=Cm(2);sec.bottom_margin=Cm(1.9);sec.left_margin=Cm(2);sec.right_margin=Cm(2)
sec.header_distance=Cm(.8);sec.footer_distance=Cm(.8)
styles=doc.styles
for name in ['Normal','Title','Subtitle','Heading 1','Heading 2','Heading 3','Caption']:
    st=styles[name]; st.font.name='Calibri';st.font.color.rgb=RGBColor(0,0,0)
    st.element.get_or_add_rPr().get_or_add_rFonts().set(qn('w:eastAsia'),'宋体' if name=='Normal' else '黑体')
    for border in list(st.element.xpath('./w:pPr/w:pBdr')):border.getparent().remove(border)
normal=styles['Normal'];normal.font.size=Pt(11)
normal.paragraph_format.line_spacing=1.25;normal.paragraph_format.space_after=Pt(6)
normal.paragraph_format.widow_control=True
for name,size in [('Title',23),('Heading 1',16),('Heading 2',12.5),('Heading 3',11.5)]:
    st=styles[name];st.font.size=Pt(size);st.font.bold=True
    st.paragraph_format.space_before=Pt(13);st.paragraph_format.space_after=Pt(7)
    st.paragraph_format.keep_with_next=True
styles['Subtitle'].font.size=Pt(12)
styles['Caption'].font.size=Pt(9.5)

def runfont(run,size=None,bold=None):
    run.font.name='Calibri';run.font.color.rgb=RGBColor(0,0,0)
    run._element.get_or_add_rPr().get_or_add_rFonts().set(qn('w:eastAsia'),'宋体')
    if size:run.font.size=Pt(size)
    if bold is not None:run.bold=bold
    return run

def add_link(p,label,url):
    link=OxmlElement('w:hyperlink');link.set(qn('r:id'),p.part.relate_to(url,RT.HYPERLINK,is_external=True))
    r=OxmlElement('w:r');pr=OxmlElement('w:rPr');font=OxmlElement('w:rFonts');font.set(qn('w:eastAsia'),'宋体');pr.append(font)
    col=OxmlElement('w:color');col.set(qn('w:val'),'174A72');pr.append(col)
    sz=OxmlElement('w:sz');sz.set(qn('w:val'),'19');pr.append(sz);r.append(pr)
    t=OxmlElement('w:t');t.text=label;r.append(t);link.append(r);p._p.append(link)

def p(text,style=None):
    para=doc.add_paragraph(style=style)
    # Citations are printable and link to the matching reference bookmark.
    for part in re.split(r'(\b[RE]\d{2}\b)',text):
        if re.fullmatch(r'[RE]\d{2}',part):
            link=OxmlElement('w:hyperlink');link.set(qn('w:anchor'),part)
            rr=OxmlElement('w:r');tt=OxmlElement('w:t');tt.text=part;rr.append(tt);link.append(rr);para._p.append(link)
        else:runfont(para.add_run(part))
    return para

bookmark_counter=100
def bookmark(para,name):
    global bookmark_counter
    bookmark_counter+=1
    start=OxmlElement('w:bookmarkStart');start.set(qn('w:id'),str(bookmark_counter));start.set(qn('w:name'),name)
    end=OxmlElement('w:bookmarkEnd');end.set(qn('w:id'),str(bookmark_counter))
    para._p.insert(0,start);para._p.append(end)

def table(headers,rows,widths=None):
    t=doc.add_table(rows=1, cols=len(headers));t.alignment=WD_TABLE_ALIGNMENT.CENTER;t.autofit=False
    widths=widths or ([2.6,4.7,4.8,4.9] if len(headers)==4 else [3.5,6.6,6.9] if len(headers)==3 else [17/len(headers)]*len(headers))
    for c,w in zip(t.columns,widths):c.width=Cm(w)
    pr=t._tbl.tblPr
    borders=OxmlElement('w:tblBorders')
    for side in ['top','left','bottom','right','insideH','insideV']:
        x=OxmlElement('w:'+side);x.set(qn('w:val'),'single');x.set(qn('w:sz'),'4');x.set(qn('w:color'),'D9D9D9');borders.append(x)
    pr.append(borders)
    for ri,values in enumerate([headers]+rows):
        row=t.rows[0] if ri==0 else t.add_row()
        trpr=row._tr.get_or_add_trPr();cant=OxmlElement('w:cantSplit');trpr.append(cant)
        if ri==0:
            repeat=OxmlElement('w:tblHeader');trpr.append(repeat)
        for ci,(cell,text) in enumerate(zip(row.cells,values)):
            cell.width=Cm(widths[ci]);cell.vertical_alignment=WD_CELL_VERTICAL_ALIGNMENT.CENTER
            tcpr=cell._tc.get_or_add_tcPr()
            mar=OxmlElement('w:tcMar')
            for tag in ['top','left','bottom','right']:
                v=OxmlElement('w:'+tag);v.set(qn('w:w'),'85');v.set(qn('w:type'),'dxa');mar.append(v)
            tcpr.append(mar)
            if ri==0 or ri%2==0:
                shade=OxmlElement('w:shd');shade.set(qn('w:fill'),'E6EEF5' if ri==0 else 'F7F8FA');tcpr.append(shade)
            para=cell.paragraphs[0];para.paragraph_format.space_after=Pt(2);para.paragraph_format.space_before=Pt(2);para.paragraph_format.line_spacing=1.1
            if len(str(text))<20 and (ci==0 or ri==0):para.alignment=WD_ALIGN_PARAGRAPH.CENTER
            runfont(para.add_run(str(text)),9.3,ri==0)
    doc.add_paragraph().paragraph_format.space_after=Pt(0)
    return t

header=sec.header.paragraphs[0]
header.alignment=WD_ALIGN_PARAGRAPH.RIGHT
runfont(header.add_run('MASKCO 静态冷链路由研究'),9)
footer=sec.footer.paragraphs[0];footer.alignment=WD_ALIGN_PARAGRAPH.CENTER
for val,field in [('第 ',False),('PAGE',True),(' 页  共 ',False),('NUMPAGES',True),(' 页',False)]:
    if field:
        f=OxmlElement('w:fldSimple');f.set(qn('w:instr'),val);footer._p.append(f)
    else:runfont(footer.add_run(val),9)

doc.add_paragraph('MASKCO静态冷链路由研究总报告',style='Title')
doc.add_paragraph('项目证据  文献进展  改进方向  实验设计  期刊选择',style='Subtitle')
p('调研截止日期  2026年10月22日')
p('本报告用于研究选题、算法开发与论文准备。正文13章梳理现有证据并提出可检验的研究路线，附62篇文献卡片、期刊等级来源和14组项目证据索引。')
p('核心建议是研究经济边际价值驱动的候选选择与精确修复。优先补齐训练执行成本、固定配方随机稳定性与同目标强基线证据，再以单因素机制检验决定新模块。')
p('当前成果身份  MASKCO静态冷链任务适配；尚无已成立的独立改进方法。')
doc.add_page_break()
toc_title=doc.add_paragraph('目录')
toc_title.paragraph_format.keep_with_next=True
runfont(toc_title.runs[0],16,True)
toc=doc.add_paragraph()
fld=OxmlElement('w:fldSimple');fld.set(qn('w:instr'),'TOC \\o "1-2" \\h \\z \\u');toc._p.append(fld)
doc.add_page_break()

target_venues=['Computers & Operations Research','Computers & Industrial Engineering','European Journal of Operational Research','Transportation Research Part E','International Journal of Production Economics','Expert Systems with Applications','International Journal of Production Research','IEEE Transactions on Intelligent Transportation Systems','INFORMS Journal on Computing','Transportation Science','Resources, Conservation and Recycling','Food Control']
target_notes={
 'Computers & Operations Research':'候选筛选 精确增量及可复现计算 优先参照',
 'Computers & Industrial Engineering':'冷链应用与优化算法 需完整系统比较',
 'European Journal of Operational Research':'需扎实算法性质 强基线及充分计算研究',
 'Transportation Research Part E':'需明确物流决策价值及外部有效性',
 'International Journal of Production Economics':'需品质价值与经济管理洞见',
 'Expert Systems with Applications':'需学习机制消融及可靠应用评价',
 'International Journal of Production Research':'需生产配送或冷链运营联系',
 'IEEE Transactions on Intelligent Transportation Systems':'需智能运输方法与充分泛化证据',
 'INFORMS Journal on Computing':'高效算法组件与通用软件交付',
 'Transportation Science':'精确法或深入方法与运输机制',
 'Resources, Conservation and Recycling':'需真实资源 环境或碳机制 现主线不足',
 'Food Control':'需食品品质 安全或温控证据 现主线不足'
}
for chapter in chapters:
    doc.add_heading(chapter['title'],level=1)
    for b in chapter['blocks']:
        if b.get('p'):p(b['p'])
        elif 'sub' in b:doc.add_heading(b['sub'],level=2)
        elif 'table' in b:table(b['table']['headers'],b['table']['rows'])
        elif 'equation' in b:
            q=p(b['equation']);q.paragraph_format.left_indent=Cm(.5);q.paragraph_format.right_indent=Cm(.4)
            for r in q.runs:runfont(r,10)
        elif 'journals' in b:
            rows=[]
            for venue in target_venues:
                j=next(j for j in journals if j['venue']==venue);c=j['cas']
                rank=f"{c['category']}{c['zone']}区\n表行 {c['source_row']}" if c else '未核验'
                rows.append([venue,rank,j['jcr_label'],target_notes[venue]])
            table(['期刊','中科院2025大类','JCR公开证据','选题匹配判断'],rows,[5,3,3,6])

doc.add_page_break();doc.add_heading('附录一 逐篇文献卡片',level=1)
p('每条先给出参考文献信息，再列出机制、项目用途、访问层级与局限。分区按本报告证据年份记录；未核验不代表未收录。会议不使用JCR与中科院期刊分区。')
groups=[('冷链模型与累计路由',1,18),('神经求解与近年进展',19,42),('传统方法与数据基准',43,50),('方法论 决策学习与评价',51,62)]
for title,start,end in groups:
    doc.add_heading(title,level=2)
    for r in refs[start-1:end]:
        card_start=len(doc.paragraphs)
        head=p(f"{r['id']}  {r['verified_title']}");head.paragraph_format.keep_with_next=True
        for rr in head.runs:rr.bold=True
        bookmark(head,r['id'])
        authors=r['authors'].replace(' and ','; ')
        line=f"{authors}. {r['year']}. {r['venue']}"
        if r.get('volume'):line+=', '+r['volume']
        if r.get('issue'):line+='('+r['issue']+')'
        if r.get('pages'):line+=': '+r['pages']
        p(line+'。')
        p('机制与用途  '+r['method']+'。'+r['project_use']+'。')
        p('阅读与边界  '+r['access']+'；'+r['limitation']+'。')
        j=next(j for j in journals if j['venue']==r['venue'])
        grade=r['CAS2025']+'；JCR '+r['JCR']
        if r['venue'] in {'NeurIPS','ICML'}:grade='会议；CCF人工智能推荐A类；不适用期刊分区'
        elif r['venue'] in {'ICLR','ECAI','CPAIOR'}:grade='会议；不适用期刊分区；本次未核验对应CCF条目'
        p('等级证据  '+grade+'。')
        linkp=doc.add_paragraph();add_link(linkp,'DOI '+r['doi'] if r['doi'] else '原始文献与出版记录',('https://doi.org/'+r['doi']) if r['doi'] else r['url'])
        for card_paragraph in doc.paragraphs[card_start:-1]:card_paragraph.paragraph_format.keep_with_next=True

doc.add_page_break();doc.add_heading('附录二 项目证据索引',level=1)
p('路径均相对D盘MASKCO项目工作区。E编号在正文中对应当前文件与已封存记录。')
for ev in evidence:
    evidence_start=len(doc.paragraphs)
    para=p(ev['id']+'  '+ev['title']);bookmark(para,ev['id'])
    for rr in para.runs:rr.bold=True
    p(ev['use']+'。')
    for rel in ev['paths']:
        q=doc.add_paragraph();q.paragraph_format.space_after=Pt(4)
        add_link(q,rel,(ROOT/rel).as_uri())
    for evidence_paragraph in doc.paragraphs[evidence_start:-1]:evidence_paragraph.paragraph_format.keep_with_next=True

doc.add_heading('附录三 期刊分区的完整来源',level=1)
p('中科院2025表的26种匹配期刊来自高校转载完整表，记录工作表期刊汇总的原始行号。表中Top字段与大类分区独立。JCR公开证据的学科类别与链接逐条列出，未取得认证导出的期刊保持未核验。')
q=doc.add_paragraph();add_link(q,'华北电力大学公开2025升级版分区表页面','https://cce.ncepu.edu.cn/xzzx/yjsjx1/7632005045644e61a0d12c7bbeff6204.htm')
q=doc.add_paragraph();add_link(q,'CCF人工智能推荐国际学术会议页面','https://www.ccf.org.cn/Academic_Evaluation/AI/')
for j in journals:
    if not j['cas']:continue
    journal_start=len(doc.paragraphs)
    c=j['cas'];q=p(j['venue']);q.paragraph_format.keep_with_next=True
    for rr in q.runs:rr.bold=True
    p(f"ISSN {c['issn']}；2025大类{c['category']}{c['zone']}区；Top标记{c['top']}；原表行{c['source_row']}。")
    p('中科院小类  '+str(c['subcategories'])+'。')
    if j['jcr_source']:
        p('JCR公开记录  '+j['jcr_label']+'；'+j['jcr_category']+'；'+j['jcr_evidence_year']+'。')
        q=doc.add_paragraph();add_link(q,'武汉大学图书馆分区记录',j['jcr_source'])
    else:p('JCR年度与类别本次未核验。')
    for journal_paragraph in doc.paragraphs[journal_start:-1]:journal_paragraph.paragraph_format.keep_with_next=True

doc.add_heading('附录四 随附材料与复用方式',level=1)
table(['文件','用途'],[
 ['文献证据总表.csv','62篇论文的结构化筛选 阅读 分区及项目用途'],
 ['references.bib','可导入参考文献管理器的62条引用'],
 ['references_enriched.json','含Crossref核对后作者和出版字段的文献库'],
 ['journals.json 和 CAS2025_NCEPU.xlsx','期刊等级 类别 年份 原表行及来源'],
 ['project_inventory.csv 和 content_index.json','工作区全量盘点及3,859份内容或结构索引'],
 ['project_evidence.json','正文项目证据路径与用途'],
 ['search_evidence.json 和 bibliography_verification.json','检索查询 来源摘录及DOI元数据证据']
],[5,12])

# Keep the Title and headings black in saved OOXML.
settings=doc.settings.element
update=OxmlElement('w:updateFields');update.set(qn('w:val'),'true');settings.append(update)
doc.core_properties.title='MASKCO静态冷链路由研究总报告'
doc.core_properties.subject='文献调研与可实施研究设计'
doc.core_properties.author=''
doc.core_properties.keywords='MASKCO 冷链路径优化 净效益 文献调研'
out=B/'MASKCO静态冷链路由研究总报告_20261022.docx'
doc.save(out)
print(json.dumps({'docx':str(out),'paragraphs':len(doc.paragraphs),'tables':len(doc.tables),'reference_cards':len(refs)},ensure_ascii=True))
