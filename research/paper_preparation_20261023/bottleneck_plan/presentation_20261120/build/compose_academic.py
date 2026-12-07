from pathlib import Path
import re
import json

b=Path(__file__).resolve().parent
refs=(b.parent/'references.md').read_text(encoding='utf-8').split('## 汇报页简写')[0]
refs='\n'.join(line for line in refs.splitlines() if 'VRPPDL' not in line and '补充来源与准入' not in line)
refs=refs.replace('最新候选继续复用固定 f0_r0 权重','已锁版方法复用固定 f0_r0 权重')
grades=json.loads((b/'venue_ranks.json').read_text(encoding='utf-8'))
refs+='\n\n## 发表载体等级\n会议采用CCF 2026第七版，期刊采用中科院2025升级版大类。\n'
for v in grades['venues']:
    refs+='\n'+v['venue']+'：'+v.get('reported_grade_display',v['display'])+'。'+v['sourceURL']+'\n'
    refs+='\n'.join(v.get('supporting_sources',[]))+'\n'
refs+='\nTransportation Science与Computers & Operations Research的2区为公开逐刊资料的一致记录，官方逐刊原表未直核。\n'
(b.parent/'references_academic.md').write_text(refs,encoding='utf-8')
s=(b/'build_paper_deck.mjs').read_text(encoding='utf-8')
s=s.replace("import {drawTask,drawObjective,drawEvolution,drawSplit,drawFramework,drawHybridReconstruction,drawSplitSearch} from './mechanism_visuals.mjs';", "import {drawFramework,drawHybridReconstruction,drawSplitSearch} from './academic_frameworks.mjs';\nimport {drawTask,drawObjective,drawModel,drawSplit,drawDataFlow,drawDataSelection,drawProtocol,drawComparators,drawStoredHeatmap} from './academic_details.mjs';")
s=s.replace("import {drawDataFlow,drawProtocol,drawComparators,drawResearchOverview,drawDataSelection} from './research_visuals.mjs';",'')
s=s.replace('drawRankHeatmap,drawDiagnostics,drawGaps,drawStoredHeatmap,drawRouteCase,drawPairedAblation','drawRankHeatmap,drawRouteCase,drawPairedAblation')
s=s.replace("from './result_visuals.mjs'", "from './academic_results.mjs'")
s=s.replace("const FONT='华文楷体', NUM='Times New Roman';", "const FONT='Microsoft YaHei', NUM='Arial';")
s=s.replace("navy:'#293E52',blue:'#007DB7',cyan:'#37AAFF',teal:'#00A583',orange:'#D86600',red:'#BD4B42',ink:'#111111',gray:'#555555',light:'#F2F6F8',pale:'#EAF3F8',line:'#D8E0E6'", "navy:'#18334B',blue:'#0072B2',cyan:'#56B4E9',teal:'#009E73',orange:'#D55E00',red:'#B24A4A',ink:'#202C34',gray:'#64727C',light:'#F5F7F8',pale:'#EBF3F7',line:'#DCE3E8'")
start=s.index('function add(');end=s.index('function note(',start)
s=s[:start]+'''function add(title,conclusion='',sources=[],small=''){
 const s=P.slides.add(); s.background.fill=C.white;
 shape(s,58,37,4,42,C.blue);
 text(s,title.replace(/^[^｜]+｜/,''),77,32,1123,53,31,C.navy,true);
 shape(s,65,89,1140,1,C.line);
 const n=P.slides.items.length;
 if(conclusion){shape(s,65,636,1140,1,C.line);text(s,conclusion,68,647,1132,37,21,C.navy,false);}
 if(small)text(s,small,65,607,1140,28,16,C.gray);
 text(s,'MASKCO · STATIC COLD-CHAIN ROUTING',65,694,650,16,11,C.gray,false,'left',NUM);
 text(s,String(n).padStart(2,'0'),1160,691,45,23,13,C.gray,false,'right',NUM);
 s.speakerNotes.text=sources.map(x=>'来源：'+x).join('\\n');
 slideList.push({number:n,title,sources});return s;
}
''' +s[end:]
s=s.replace("t.borders.assign({fill:C.line,width:1,style:'solid'});", "t.borders.assign({fill:C.white,width:0,style:'solid'});\n shape(s,x,y,w,1.5,C.navy);shape(s,x,y+h/rows.length,w,1,C.navy);shape(s,x,y+h,w,1.5,C.navy);")
s=s.replace("cell.fill=r===0?C.navy:highlight.includes(r)?C.pale:r%2?C.white:C.light;", "cell.fill=highlight.includes(r)?C.pale:C.white;")
s=s.replace("color:r===0?C.white:C.ink", "color:r===0?C.navy:C.ink")
s=s.replace("fontSize:25,bold:true,fill:C.ink", "fontSize:23,bold:false,fill:C.ink")
s=s.replace("gapWidth:65", "gapWidth:105")
s=s.replace("{fill:'#E5EAED',width:0.7}", "{fill:'#E8EDF0',width:0.55}")
s=s.replace("fontSize:19,fill:C.ink", "fontSize:18,fill:C.ink")
s=s.replace('const ctx={shape,text,table,chart,C,FONT,NUM};', "const formulas={}; for(const key of ['objective','ce','score']) formulas[key]=await fs.readFile(DIR+'/build/equations/'+key+'.svg','utf8');\nconst ctx={shape,text,table,chart,C,FONT,NUM,formulas};")
modelpage='''
{
 const a=add('固定模型的网络结构与训练目标','交叉熵学习邻接结构，在线候选由冷链净效益 U 评价',[ROOT+'/C-VRP_Cold-chainVehicleRoutingProblem/scripts/static_profit/profit_neural.py',ROOT+'/C-VRP_Cold-chainVehicleRoutingProblem/scripts/static_profit/profit_core.py',ROOT+'/MASKCO_code/models/TSPModel.py']);
 drawModel(a,ctx);
 note(a,'101节点含仓库。maskco_base / maskco_256；seed2000；1440步。16层编码器、6层解码器、嵌入256、8头、SwiGLU768、19127808参数。前11输入通道为相对坐标、需求、时窗、服务、品质衰减率、最低品质、货值、制冷系数、可见标记，基础版后5通道恒0。目标Y由完整教师路线双向邻接逐行归一，仓库行权重0，100个客户行权重1。遮20客户但CE覆盖全部客户行。AdamW lr=1e-4, weight_decay=1e-4, grad_clip=1。在线预测掩码40客。');
}
'''
s=s.replace('// 6. Complete framework and learned scores.',modelpage+'\n// 6. Complete framework and learned scores.')
# Cover adopts the same sparse scientific style.
a=s.index('// Model report cover.');z=s.index('// Research overview.',a)
s=s[:a]+'''// Model report cover.
{
 const a=P.slides.add();a.background.fill=C.white;
 shape(a,78,113,1124,2,C.navy);
 text(a,'MASKCO  /  STATIC COLD-CHAIN ROUTING',82,67,1100,34,22,C.blue,false,'left',NUM);
 text(a,'基于 MASKCO 掩码重构与经济分车的',80,196,1120,85,48,C.navy,true);
 text(a,'静态冷链多车配送优化',80,289,1120,86,57,C.navy,true);
 text(a,'模型设计与实验结果',84,426,1000,51,31,C.gray);
 shape(a,82,539,1118,1,C.line);
 text(a,'100 客户   /   3 类外部来源   /   13 项方法',84,562,1100,46,27,C.navy);
 text(a,'2026.11.20',84,638,1000,31,22,C.gray,false,'left',NUM);
 a.speakerNotes.text='论文主方法为已锁版ORDER_SPLIT。'+BASE+'/archive_20261120_maskco_static_coldchain/归档与论文判断.md';
 slideList.push({number:1,title:'基于MASKCO掩码重构与经济分车的静态冷链多车配送优化'});
}
''' +s[z:]
# The opening directly establishes the problem, objective and model.
a=s.index('// Research overview.');z=s.index('// 3. Task.',a);s=s[:a]+s[z:]
a=s.index("{\n const s=add('方法演进");z=s.index('// 7. Split.',a);s=s[:a]+s[z:]
# Publication and dataset source material remains visible in the main text.
source_pages='''
{
 const a=add('数据来源与版本','直接下载来源、底层文献和本项目选取口径分别列明',[DIR+'/build/dataset_sources.json',DIR+'/references.md']);
 table(a,[['数据集','直接来源 / 版本','原始文献','本项目使用'],
 ['VRPTWQ\\nSolomon','作者 GitHub\\nvrptwq-solomon-instances','Hülagü et al.\\nTransportation Science, 2026','56原始 / 47可行 / 4几何\\nf0训练38例 / 2几何'],
 ['丹麦 PDPCDPG','Nisyrios, Mendeley Data\\nV2, 2026-07-14','Wen et al.\\nJORS, 2009（底座）','a–e五个母实例\\n各取预留100请求补集'],
 ['XTW','CVRPLIB\\nXTW release, 2026','Uchoa et al.\\nXTW技术说明, 2026','固定10例\\n原仓 + 前100客户'],
 ['GH800','SINTEF\\nHomberger benchmark','Homberger & Gehring\\nINFOR 1999 / EJOR 2005','六类各前两例\\n12例 / 5个几何']],65,122,1140,366,[210,320,300,310],20);
 text(a,'VRPTWQ  DOI: 10.1287/trsc.2025.0262     丹麦 V2  DOI: 10.17632/93w8ynrk59.2',72,523,1120,35,19,C.gray,false,'left',NUM);
 text(a,'XTW: galgos.inf.puc-rio.br/cvrplib     GH: sintef.no/projectweb/top/vrptw/homberger-benchmark',72,567,1120,34,19,C.gray,false,'left',NUM);
 note(a,refText);
}
'''
needle='// 9. Actual spatial charts.';s=s.replace(needle,source_pages+'\n'+needle)
# Full comparison table placed before the rank visualization.
needle='// 13. Complete ranking heatmap.'
table_page='''
{
 const a=add('主结果：发表载体、等级与三来源净效益','净效益 U 越高越好，来源内按几何等权汇总',[main,DIR+'/build/venue_ranks.json',DIR+'/references.md']);
 const venues=['本文','本文消融','本文实现','本文消融','Transp. Sci. (2006)','TMLR (2025)','本文参照','本文参照','Comput. Oper. Res. (1997)','NeurIPS (2023)','ICLR (2026)','NeurIPS (2020)','ICLR (2019)'];
 const grades=['—','—','—','—','中科院 2 区*','中科院：未核实','—','—','中科院 2 区*','CCF A','CCF A','CCF A','CCF A'];
 table(a,[['方法名称','期刊 / 会议（年）','期刊 / 会议等级','丹麦 / U','XTW / U','GH / U'],...methods.map((m,i)=>[m,venues[i],grades[i],...values[i].map(v=>v.toFixed(2))])],65,104,1140,490,[192,250,182,172,172,172],18,[1]);
 text(a,'CCF：2026第七版。中科院：2025版，工程技术大类。*公开分区页一致，官方逐刊表未直核。',68,603,1132,28,16,C.gray);
 note(a,refText);
}
'''
s=s.replace(needle,table_page+'\n'+needle)
# Source-specific plots include the correct primary data label.
s=s.replace("const labels=['丹麦补集 a','XTW n351-p100','GH C1_8_1-p100'];", "const labels=['(a) 丹麦补集 a','(b) XTW n351-p100','(c) GH C1_8_1-p100'];")
s=s.replace("shape(s", "shape(s")
# The complete numeric matrix is now in the main results section.
a=s.index('// Appendix: full reported values.');z=s.index('// 30. Method references.',a);s=s[:a]+s[z:]
# More legible interpretation of the learned contribution.
s=s.replace("丹麦来源的热图收益随种子改变方向", "热图的配对增量随来源与搜索种子变化")
s=s.replace("具体来源链接与本地报告位置见各页备注", "文献与数据来源链接保存在备注，正文列示直接来源和固定选取规则")
s=s.replace("drawStoredHeatmap(s,ctx,data);", "drawStoredHeatmap(s,ctx,data);")
s=s.replace('65,520,1140,85,[470,280,390],23','65,516,1140,100,[470,280,390],21')
s=s.replace('65,521,1140,85,[480,220,220,220],22','65,517,1140,98,[480,220,220,220],21')
s=s.replace('65,510,1140,88,[570,190,190,190],24','65,510,1140,96,[570,190,190,190],24')
# The bibliography is split so full titles retain readable type and generous rows.
a=s.index('// 30. Method references.');z=s.index('// 31. Dataset and split references.',a)
s=s[:a]+'''// Method bibliography.
{
 const refs=[
 ['[1] MaskCO','Chen, Li & Yan. MaskCO: Masked Generation Drives Effective\\nRepresentation Learning and Exploiting for Combinatorial Optimization','ICLR, 2026'],
 ['[2] ALNS','Ropke & Pisinger. An Adaptive Large Neighborhood Search\\nHeuristic for the Pickup and Delivery Problem with Time Windows','Transportation Science, 2006'],
 ['[3] VNS','Mladenović & Hansen. Variable neighborhood search','Computers & Operations\\nResearch, 1997'],
 ['[4] NDS','Hottung et al. Neural Deconstruction Search for Vehicle Routing Problems','TMLR, 2025'],
 ['[5] AM','Kool et al. Attention, Learn to Solve Routing Problems!','ICLR, 2019'],
 ['[6] POMO','Kwon et al. POMO: Policy Optimization with Multiple Optima\\nfor Reinforcement Learning','NeurIPS, 2020'],
 ['[7] DeepACO','Ye et al. DeepACO: Neural-enhanced Ant Systems\\nfor Combinatorial Optimization','NeurIPS, 2023'],
 ['[8] CaR','Bi et al. Towards Efficient Constraint Handling\\nin Neural Solvers for Routing Problems','ICLR, 2026']
 ];
 for(let k=0;k<2;k++){
  const a=add(k===0?'参考文献：基础模型与邻域搜索':'参考文献：学习式对比方法','作者、正式题名和发表载体分别列明',[DIR+'/references.md']);
  table(a,[['方法','作者与正式题名','发表载体'],...refs.slice(k*4,k*4+4)],65,132,1140,414,[180,650,310],20);
  text(a,k===0?'MaskCO / ALNS / VNS / NDS':'AttentionModel / POMO / DeepACO / CaR',72,574,1110,31,22,C.gray);
  note(a,refText);
 }
}
''' +s[z:]
# New outputs remain separate from the earlier report.
s=s.replace('references.md','references_academic.md')
s=s.replace('Chen、Li、Yan，MaskCO，ICLR 2026（会议）；图为作者原始框架','Chen、Li、Yan，MaskCO，ICLR 2026，CCF A（2026目录）；图为作者原始框架')
s=s.replace('render_paper','render_academic').replace('slide_manifest_paper','slide_manifest_academic').replace('candidate_paper.pptx','candidate_academic.pptx')
(b/'build_academic_deck.mjs').write_text(s,encoding='utf-8')
# Add the matching finalization entry points.
f=(b/'finalize_paper.mjs').read_text(encoding='utf-8').replace('slide_manifest_paper','slide_manifest_academic').replace('candidate_paper_complete','candidate_academic_complete').replace('MASKCO_静态冷链多车配送优化_详细汇报_20261120.pptx','MASKCO_静态冷链多车配送优化_学术汇报_20261120.pptx').replace('final_paper_complete.validation','final_academic.validation')
(b/'finalize_academic.mjs').write_text(f,encoding='utf-8')
e=(b/'embed_paper_chart_data.py').read_text(encoding='utf-8').replace('candidate_paper','candidate_academic').replace('chart_data_paper_complete','chart_data_academic_complete')
(b/'embed_academic_chart_data.py').write_text(e,encoding='utf-8')
print('Academic builder prepared')
