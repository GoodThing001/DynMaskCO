"""Export complete notes and traceable sources from the reviewed presentation."""
import json,re,posixpath
from io import BytesIO
from copy import copy
from openpyxl import load_workbook
from pathlib import Path
from zipfile import ZipFile,ZIP_DEFLATED
from lxml import etree as E
R=Path(__file__).resolve().parent
A='http://schemas.openxmlformats.org/drawingml/2006/main'
P='http://schemas.openxmlformats.org/presentationml/2006/main'
REL='http://schemas.openxmlformats.org/package/2006/relationships'
NS={'a':A,'p':P,'r':REL,'c':'http://schemas.openxmlformats.org/drawingml/2006/chart'}
source=R/'versions/v02_draft/MASKCO_静态冷链完整汇报_20261203_v02_draft.pptx'
meta=json.loads((R/'build/appendix_meta.json').read_text(encoding='utf-8'))['slides']
chart_sources={}
with ZipFile(source) as z:parts={n:z.read(n) for n in z.namelist()}
def body(root):return root.xpath('.//p:sp[p:nvSpPr/p:nvPr/p:ph[@type="body"]]/p:txBody',namespaces=NS)[0]
def addpara(parent,value,bold=False):
    p=E.SubElement(parent,f'{{{A}}}p');r=E.SubElement(p,f'{{{A}}}r');pr=E.SubElement(r,f'{{{A}}}rPr',lang='zh-CN',sz='1200')
    if bold:pr.set('b','1')
    E.SubElement(pr,f'{{{A}}}latin',typeface='华文楷体');E.SubElement(pr,f'{{{A}}}ea',typeface='华文楷体');E.SubElement(r,f'{{{A}}}t').text=value
def note_root(i):return E.fromstring(parts[f'ppt/notesSlides/notesSlide{i}.xml'])
def save_note(i,root):parts[f'ppt/notesSlides/notesSlide{i}.xml']=E.tostring(root,xml_declaration=True,encoding='UTF-8',standalone=True)
for i in range(1,21):
    root=note_root(i);b=body(root)
    if i>=10:
        addpara(b,'批次说明',True);addpara(b,'本页属于 2026-11-21 原统一前瞻汇报批次；后续同期四臂与增强基线采用各自新种子，结果在补充章节分别呈现。')
    if i==20:
        for t in root.findall('.//a:t',NS):
            if t.text:t.text=t.text.replace('我的汇报到这里，谢谢各位老师。','接下来进入补充实验与相关方法，进一步解释机制及适用范围。').replace('请各位老师提问。','转到补充证据总览。')
    if i==1:
        addpara(b,'补充汇报主线',True);addpara(b,'本次在原模型与前瞻结果基础上，加入同期四臂、增强传统基线、冷链情景、精确解和规模测试，再报告经典任务以及五篇相关论文。最后据完整证据说明方法贡献和适用边界。')
    save_note(i,root)
ccf=(R/'evidence/papers_car_rrnco_ccf/ccf_verification.md').read_text(encoding='utf-8')
ccfurls=list(dict.fromkeys(re.findall(r'https?://[^\s)<>]+',ccf)))
for i in range(21,56):
    root=note_root(i);b=body(root);m=meta[i-21]
    addpara(b,'证据定位',True)
    if 21<=i<=34:addpara(b,str(R.parent/'bottleneck_plan/supplementary_20261127/FINAL_REPORT.md'))
    if 35<=i<=47:addpara(b,str(R/'evidence/classic_source/evidence.md'))
    if 48<=i<=52:
        addpara(b,'CCF 分类为现行 2026 第七版，不倒推论文发表当年的目录。')
        for u in ccfurls:addpara(b,u)
    for u in m.get('sources',[]):
        if u.startswith('http'):continue
        if '/' in u:addpara(b,u)
    save_note(i,root)
for i in [25,29,34]:
    rel=E.fromstring(parts[f'ppt/slides/_rels/slide{i}.xml.rels'])
    for q in rel:
        if q.get('Type','').endswith('/chart'):
            target=posixpath.normpath('ppt/slides/'+q.get('Target'))
            chart_sources[target]=meta[i-21]['sources'][0]+'；图表工作簿数值保留12位有效数字，完整精度见原始CSV。'
            cr=E.fromstring(parts[target])
            for value in cr.xpath('//c:numLit/c:pt/c:v',namespaces=NS):
                value.text=format(float(value.text),'.12g')
            parts[target]=E.tostring(cr,xml_declaration=True,encoding='UTF-8',standalone=True)
legend=E.fromstring(parts['ppt/slides/slide15.xml'])
tail=legend.findall('.//p:spTree/p:sp',NS)[-7:]
for n,color in zip([1,3,5],['B7A17C','8FA6B8','326C85']):
    tail[n].find('p:spPr/a:solidFill/a:srgbClr',NS).set('val',color)
parts['ppt/slides/slide15.xml']=E.tostring(legend,xml_declaration=True,encoding='UTF-8',standalone=True)
X='http://schemas.openxmlformats.org/spreadsheetml/2006/main'
for k in range(1,5):
    chart=f'ppt/charts/chart{k}.xml';cr=E.fromstring(parts[chart])
    rels=E.fromstring(parts[f'ppt/charts/_rels/chart{k}.xml.rels'])
    workbook=posixpath.normpath('ppt/charts/'+next(q.get('Target') for q in rels if q.get('Type','').endswith('/package')))
    nativebook=load_workbook(BytesIO(parts[workbook]))
    for ws in nativebook.worksheets:
        for row in ws:
            for cell in row:
                if cell.value is not None:
                    font=copy(cell.font);font.name='华文楷体';font.scheme=None;cell.font=font
    buf=BytesIO();nativebook.save(buf);parts[workbook]=buf.getvalue()
    with ZipFile(BytesIO(parts[workbook])) as wb:
        sheet=E.fromstring(wb.read('xl/worksheets/sheet1.xml'))
        values={c.get('r'):c.findtext(f'{{{X}}}v') for c in sheet.findall(f'.//{{{X}}}c')}
    for ser in cr.xpath('//c:ser',namespaces=NS):
        refs=ser.xpath('.//c:numRef',namespaces=NS)
        tx=ser.find('c:tx/c:strRef/c:f',NS)
        if tx is not None and '!' not in (tx.text or ''):
            ref=refs[-1].findtext('c:f',namespaces=NS)
            sheetname,rng=ref.split('!');col=re.match(r'\$?([A-Z]+)',rng).group(1)
            tx.text=f'{sheetname}!${col}$1'
        for ref in refs:
            formula=ref.findtext('c:f',namespaces=NS);rng=formula.split('!')[1]
            col,row=re.match(r'\$?([A-Z]+)\$?(\d+)',rng).groups()
            for pt in ref.findall('c:numCache/c:pt',NS):
                v=values.get(f'{col}{int(row)+int(pt.get("idx"))}')
                if v is not None:pt.find('c:v',NS).text=v
    parts[chart]=E.tostring(cr,xml_declaration=True,encoding='UTF-8',standalone=True)
classic=E.fromstring(parts['ppt/slides/slide36.xml'])
for frame in classic.findall('.//p:graphicFrame',NS):
    table=frame.find('.//a:tbl',NS)
    if table is not None:
        for row in table.findall('a:tr',NS):row.set('h',str(round(int(row.get('h'))*410/435)))
        extent=frame.find('p:xfrm/a:ext',NS)
        if extent is not None:extent.set('cy',str(round(int(extent.get('cy'))*410/435)))
parts['ppt/slides/slide36.xml']=E.tostring(classic,xml_declaration=True,encoding='UTF-8',standalone=True)
with ZipFile(R/'build/reviewed.pptx','w',ZIP_DEFLATED) as z:
    for n,v in parts.items():z.writestr(n,v)
(R/'build/chart_sources.json').write_text(json.dumps(chart_sources,ensure_ascii=False,indent=2),encoding='utf-8')
out=R/'versions/v02';out.mkdir(exist_ok=True)
lines=['# MASKCO 静态冷链完整汇报：逐页讲稿','', '55 页；原统一前瞻结果、后续补充实验与相关论文分别保留来源和批次。','']
for i in range(1,56):
    slide=E.fromstring(parts[f'ppt/slides/slide{i}.xml'])
    texts=slide.xpath('//a:t/text()',namespaces=NS)
    title=meta[i-21]['title'] if i>20 else next((t for t in texts if len(t)>8),'项目汇报')
    lines.extend([f'## 第 {i} 页　{title}',''])
    nr=note_root(i);b=body(nr)
    for p in b.findall('a:p',NS):
        value=''.join(p.xpath('.//a:t/text()',namespaces=NS))
        if value:lines.extend([value,''])
(out/'MASKCO_逐页讲稿与来源_20261203_v02.md').write_text('\n'.join(lines),encoding='utf-8')
sources=['# MASKCO 汇报来源与数据说明','',
'PPT 第 1–20 页沿用原统一前瞻汇报；第 21–55 页为补充证据与方法说明。所有结果来自已完成实验，没有新增训练或求解。','',
'## 原始文件','',str(R/'source/MASKCO_静态冷链模型汇报_统一前瞻实验_20261121.pptx'),'','## 实验来源','',
str(R.parent/'manuscript_cie_20261130/README.md'),str(R.parent/'bottleneck_plan/supplementary_20261127/FINAL_REPORT.md'),str(R/'evidence/classic_source/evidence.md'),'']
for m in meta:sources.extend([f'### 第 {m["slide"]} 页　{m["title"]}','',*m['sources'],''])
sources.extend(['## 五篇论文与 CCF','',ccf,'','## 数据展示口径','',
'冷链 U、CVRP 距离 Gap、VRPTW 车辆数与距离分别展示。VRPTW 旧混合统计量不标为百分比；PyVRP 为距离目标参照。STD_NORM 的 VRPTW 总配对数为 168，74 胜、22 平、72 负。来源端作者算法尚无当前同目标完整端点时，仅介绍原文机制。','',
'完整派生表及精确来源映射见 evidence/classic_source/source_map.json；补充实验展示表由 prepare_data.py 读取已冻结表格。原论文框架图为直接裁切，内容未重绘。'])
(out/'MASKCO_来源说明_20261203_v02.md').write_text('\n'.join(sources),encoding='utf-8')
print('Prepared 55-slide PPT, complete speaker notes, sources and chart data citations')
