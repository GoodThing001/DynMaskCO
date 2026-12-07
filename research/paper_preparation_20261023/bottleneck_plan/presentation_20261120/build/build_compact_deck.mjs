import fs from 'node:fs/promises';
import {drawTaskObjective,drawReconstructionCombined,drawRecentEffects,drawComponentEffects} from './compact_visuals.mjs';
import {drawSyncComparison,drawSyncAblation,drawProcessTime,drawCompactConclusion} from './compact_sync_visuals.mjs';
import {drawRecentDelta,drawRecentCI,drawCostProtocol,drawExtendedRank} from './recent5_visuals.mjs';
import path from 'node:path';
import {drawFramework,drawHybridReconstruction,drawSplitSearch} from './academic_frameworks_compact.mjs';
import {drawTask,drawObjective,drawModel,drawSplit,drawDataFlow,drawDataSelection,drawProtocol,drawComparators,drawStoredHeatmap} from './academic_details_compact.mjs';

import {drawHeatmapUse,drawSplitUse,drawPaperConclusion} from './paper_visuals_blue.mjs';
import {drawRankHeatmap,drawRouteCase,drawPairedAblation} from './academic_results_compact.mjs';
import {FileBlob, PresentationFile} from 'file:///C:/Program%20Files/WindowsApps/OpenAI.CodexPrimaryRuntime.v26-1119-907-0_26.1119.907.0_x64__3k8sg7r9htsxt/dependencies/node/node_modules/@oai/artifact-tool/dist/artifact_tool.mjs';

const ROOT='D:/PyCharm_/MASKCO-Main';
const BASE=ROOT+'/research/paper_preparation_20261023/bottleneck_plan';
const DIR=BASE+'/presentation_20261120';
const EXT=BASE+'/maskco_perishable_external_20261119';
const REF=DIR+'/build/template_preserved.pptx';
const P=await PresentationFile.importPptx(await FileBlob.load(REF));
const coverCopy=P.slides.getItem(0).copy();
const bodyCopy=P.slides.getItem(1).copy();
P.slides.delete([0,1,2]);
const C={navy:'#293E52',blue:'#2C6E9F',cyan:'#8BBFD8',teal:'#477FA8',orange:'#D55E00',red:'#B7653A',ink:'#263445',gray:'#7F8C98',light:'#F5F7F9',pale:'#EAF2F8',line:'#DCE2E7',white:'#FFFFFF'};
const FONT='华文楷体', NUM='Times New Roman';
const chartOwners=[],tableOwners=[],slideList=[];
const main=EXT+'/reserved_validation/RESULTS.md';
const low=EXT+'/xtw_low_overlap/RESULTS.md';
const total=EXT+'/总报告.md';
const recent=BASE+'/recent5_20261120/results/benchmark01/RESULTS.md';
const recentData=JSON.parse(await fs.readFile(BASE+'/recent5_20261120/results/benchmark01/recent_summary.json','utf8'));
const recentSources=JSON.parse(await fs.readFile(DIR+'/build/recent5_sources.json','utf8'));
const syncPath=BASE+'/supplement_sync_20261120/results/sync01';
const sync=JSON.parse(await fs.readFile(syncPath+'/sync_summary.json','utf8'));
if(sync.independent_audit.status!=='PASS'||sync.independent_audit.endpoints!==360)throw new Error('Paired replication is not complete');
const refText=await fs.readFile(DIR+'/references_academic.md','utf8');
function shape(s,x,y,w,h,fill,line='none',geom='rect'){return s.shapes.add({geometry:geom,position:{left:x,top:y,width:w,height:h},fill,line:{fill:line,width:line==='none'?0:1}});}
function text(s,str,x,y,w,h,size=24,color=C.ink,bold=false,align='left',family=FONT){
 const a=shape(s,x,y,w,h,'none');a.text=str;a.text.insets=0;
 a.text.style={typeface:family,fontSize:size,color,bold,alignment:align,verticalAlignment:'middle',wrap:'square'};return a;
}
function add(title,conclusion='',sources=[],small=''){
 const s=P.slides.addCopy(bodyCopy);
 text(s,title.replaceAll('｜','：'),42,30,1170,42,32,C.navy,true);
 const n=P.slides.items.length;
 if(conclusion)text(s,conclusion,60,642,1155,37,23,C.navy,false);
 if(small)text(s,small,65,607,1140,28,17,C.gray);
 text(s,String(n).padStart(2,'0'),1175,678,50,18,14,C.navy,false,'right',NUM);
 s.speakerNotes.text=sources.map(x=>'来源：'+x).join('\n');
 slideList.push({number:n,title,sources});return s;
}
function note(s,txt){s.speakerNotes.append('\n'+txt);}
function table(s,rows,x=65,y=112,w=1140,h=390,widths=null,size=23,highlight=[]){
 const compact=h/rows.length<42 || size<=20;
 const t=s.tables.add({rows:rows.length,columns:rows[0].length,left:x,top:y,width:w,height:h,values:rows,columnWidths:widths??undefined});
 t.borders.assign({fill:'#BACBD8',width:0.6,style:'solid'});
 
 t.cells.block({row:0,column:0,rowCount:rows.length,columnCount:rows[0].length}).assign({textStyle:{typeface:FONT,fontSize:size,color:C.ink},margins:{left:10,right:10,top:compact?2:5,bottom:compact?2:5},anchor:'center'});
 for(let r=0;r<rows.length;r++){
  t.rows[r].height=h/rows.length;
  for(let c=0;c<rows[0].length;c++){
   const cell=t.getCell(r,c);cell.fill=r===0?C.navy:highlight.includes(r)?'#D5E5F0':r%2===0?'#EDF2F6':C.white;
   cell.text.style={typeface:FONT,fontSize:size,color:r===0?C.white:C.ink,bold:r===0||highlight.includes(r),alignment:c===0?'left':'center',verticalAlignment:'middle',...(compact?{lineSpacing:1}: {})};
  }
 }
 tableOwners.push(P.slides.items.length);return t;
}
function chart(s,cats,series,x,y,w,h,{title='',horizontal=false,legend=false,format='0.0',min,max,unit,labels=true,colors=null}={}){
 const ch=s.charts.add('bar',{position:{left:x,top:y,width:w,height:h},categories:cats,
  series:series.map((r,i)=>({name:r.name,values:r.values,fill:r.fill??[C.blue,C.teal,C.orange,C.navy][i%4],...(colors?{points:colors.map((fill,idx)=>({idx,fill}))}:{}),...(horizontal?{dataLabels:{showValue:labels,position:'outEnd',numberFormatCode:format,textStyle:{typeface:NUM,fontSize:18,fill:C.ink}},dataLabelOverrides:r.values.flatMap((v,idx)=>v<-200?[{idx,showValue:true,position:'inEnd',textStyle:{fill:C.white,typeface:NUM,fontSize:18}}]:[])}:{})})),
  title,titleTextStyle:{typeface:FONT,fontSize:23,bold:false,fill:C.ink},hasLegend:legend,
  legend:{position:'bottom',textStyle:{typeface:FONT,fontSize:18,fill:C.ink}},
  barOptions:{direction:horizontal?'bar':'column',grouping:'clustered',gapWidth:105},
  xAxis:{tickLabelPosition:'low',textStyle:{typeface:FONT,fontSize:18,fill:C.ink},line:{fill:'#9EA9B0',width:1},majorGridlines:null},
  yAxis:{textStyle:{typeface:NUM,fontSize:17,fill:C.gray},numberFormatCode:horizontal?'0':format,...(min!==undefined?{min}:{}),...(max!==undefined?{max}:{}),...(unit?{majorUnit:unit}:{}),majorGridlines:{fill:'#E8EDF0',width:0.55},line:{fill:'#9EA9B0',width:0.7}},
  dataLabels:{showValue:labels,position:'outEnd',numberFormatCode:format,textStyle:{typeface:NUM,fontSize:18,fill:C.ink}},
  chartFill:C.white,plotAreaFill:C.white,chartLine:{fill:'none',width:0}});
 chartOwners.push(P.slides.items.length);return ch;
}
function stat(s,val,label,x,y,w,color=C.blue){text(s,val,x,y,w,75,55,color,true,'center',NUM);text(s,label,x,y+83,w,62,24,C.ink,false,'center');}
function para(s,label,body,x,y,w){text(s,label,x,y,w,37,27,C.blue,true);text(s,body,x,y+46,w,100,24);}

const formulas={}; for(const key of ['objective','ce','score']) formulas[key]=await fs.readFile(DIR+'/build/equations/'+key+'.svg','utf8');
const ctx={shape,text,table,chart,C,FONT,NUM,formulas};


// Report cover using the supplied master and frame.
{
 const a=P.slides.addCopy(coverCopy);
 text(a,'基于 MASKCO 掩码重构与经济分车的',85,195,1110,85,47,C.navy,true,'center');
 text(a,'静态冷链多车配送优化',85,285,1110,85,57,C.navy,true,'center');
 text(a,'模型设计与实验结果',150,432,980,48,32,C.navy,false,'center');
 text(a,'2026年11月20日',150,530,980,42,27,C.navy,false,'center');
 a.speakerNotes.text='主方法：锁版ORDER_SPLIT。'+recent;
 slideList.push({number:1,title:'基于MASKCO掩码重构与经济分车的静态冷链多车配送优化'});
}


{
 const a=add('静态冷链配送：在硬约束下最大化车队净效益','统一净效益 U：品质折算交付价值减里程与制冷费用',[ROOT+'/C-VRP_Cold-chainVehicleRoutingProblem/configs/static_delivery/publication_model_v1.json']);
 drawTaskObjective(a,ctx);
}

// 5. Base method.
{
 const s=add('基线｜MaskCO 通过遮蔽与恢复学习组合结构','本项目继承掩码生成骨干，冷链可行性与净效益由任务评价器处理',[ROOT+'/MASKCO_code/overview.jpg','https://proceedings.iclr.cc/paper_files/paper/2026/hash/d85816bf41e54d9b0847e02249f4fcc6-Abstract-Conference.html'], 'Chen、Li、Yan，MaskCO，ICLR 2026，CCF A（2026目录）；机制示意依据作者论文重绘');
 const stages=[['完整教师解','路由邻接 Y'],['遮蔽组合结构','残缺解 + MASK'],['掩码生成模型','Transformer'],['恢复与搜索','邻接预测 → 候选解']];
 const boxes=stages.map((v,i)=>{
  const x=78+i*300;
  const a=shape(s,x,164,263,143,i===2?C.pale:C.light,C.blue,'roundRect');
  text(s,v[0],x+10,180,243,42,29,C.navy,true,'center');
  text(s,v[1],x+10,237,243,43,24,C.blue,false,'center');return a;
 });
 for(let i=0;i<3;i++){const a=s.shapes.connect(boxes[i],boxes[i+1],{kind:'straight',line:{fill:C.blue,width:2},tail:{type:'triangle',width:'sm',length:'sm'}});a.bringToFront();}
 text(s,'训练：从残缺结构恢复教师邻接     ·     推理：反复遮蔽与重构，搜索更优解',80,352,1120,45,27,C.navy,false,'center');
 table(s,[['原始机制','本项目接入'],['残缺解与遮蔽节点作为条件','读取当前可行车队及被遮客户'],['Transformer 预测连接分数','热图排序插位与跨路线客户顺序'],['多次遮蔽、恢复并搜索','严格冷链净效益评价、保存最佳可行车队']],65,450,1140,145,[460,680],23);
}


// 6. Complete framework and learned scores.
{
 const s=add('整体框架｜冻结预测、经济重构与分车形成搜索闭环','同规则距离消融保留相同搜索结构，只替换排序信息',[total,main]);
 drawFramework(s,ctx);
}


{
 const a=add('固定模型的网络结构与训练目标','交叉熵学习邻接结构，在线候选由冷链净效益 U 评价',[ROOT+'/C-VRP_Cold-chainVehicleRoutingProblem/scripts/static_profit/profit_neural.py',ROOT+'/C-VRP_Cold-chainVehicleRoutingProblem/scripts/static_profit/profit_core.py',ROOT+'/MASKCO_code/models/TSPModel.py']);
 drawModel(a,ctx);
 note(a,'101节点含仓库。maskco_base / maskco_256；seed2000；1440步。16层编码器、6层解码器、嵌入256、8头、SwiGLU768、19127808参数。前11输入通道为相对坐标、需求、时窗、服务、品质衰减率、最低品质、货值、制冷系数、可见标记，基础版后5通道恒0。目标Y由完整教师路线双向邻接逐行归一，仓库行权重0，100个客户行权重1。遮20客户但CE覆盖全部客户行。AdamW lr=1e-4, weight_decay=1e-4, grad_clip=1。在线预测掩码40客。');
}


{
 const data=JSON.parse(await fs.readFile(DIR+'/build/heatmap_case.json','utf8'));
 const s=add('真实热图｜遮蔽上下文改变同一批客户的边分数','丹麦初解条件示例：总预测掩码均为 40 客，展示实际移动客户中的前 10 客',[data.source_npz,data.source_config,data.source_metadata]);
 drawStoredHeatmap(s,ctx,data);
 note(s,JSON.stringify(data));
 note(s,'两图是同一冻结网络与父状态的原始对称边logits，不是概率、可行性或净效益。共同色标取展示子矩阵的实际范围。该诊断与后面的XTW终点路线案例分属不同记录。');
}


{
 const a=add('经济重构：边分数引导插位与跨车访问顺序','一次预测支持多种经济重构，候选统一按严格冷链净效益择优',[total,main]);
 drawReconstructionCombined(a,ctx);
}

// 7. Split.
{
 const s=add('经济分车｜给定访问顺序上的可行连续分段图','动态规划求给定顺序内的最优分车，客户访问顺序由外层搜索提出',[total,'https://doi.org/10.1016/0305-0483(83)90033-6','https://www.sciencedirect.com/science/article/pii/S0305054815002798']);
 drawSplit(s,ctx);
 note(s,'经典Split依据：Beasley, Omega 1983；Vidal, Computers & Operations Research 2016。本项目按严格冷链路线定价，不继承普通CVRP的线性复杂度结论。');
}

{
 const a=add('数据来源与版本','直接下载来源、底层文献和本项目选取口径分别列明',[DIR+'/build/dataset_sources.json',DIR+'/references_academic.md']);
 table(a,[['数据集','直接来源 / 版本','原始文献','本项目使用'],
 ['VRPTWQ\nSolomon','作者 GitHub\nvrptwq-solomon-instances','Hülagü et al.\nTransportation Science, 2026','56原始 / 47可行 / 4几何\nf0训练38例 / 2几何'],
 ['丹麦 PDPCDPG','Nisyrios, Mendeley Data\nV2, 2026-07-14','Wen et al.\nJORS, 2009（底座）','a–e五个母实例\n各取预留100请求补集'],
 ['XTW','CVRPLIB\nXTW release, 2026','Uchoa et al.\nXTW技术说明, 2026','固定10例\n原仓 + 前100客户'],
 ['GH800','SINTEF\nHomberger benchmark','Homberger & Gehring\nINFOR 1999 / EJOR 2005','六类各前两例\n12例 / 5个几何']],65,122,1140,366,[210,320,300,310],20);
 text(a,'VRPTWQ  DOI: 10.1287/trsc.2025.0262     丹麦 V2  DOI: 10.17632/93w8ynrk59.2',72,523,1120,35,19,C.gray,false,'left',NUM);
 text(a,'XTW: galgos.inf.puc-rio.br/cvrplib     GH: sintef.no/projectweb/top/vrptw/homberger-benchmark',72,567,1120,34,19,C.gray,false,'left',NUM);
 note(a,refText);
}


// 9. Actual spatial charts.
{
 const s=add('数据集｜真实输入的空间布局与需求结构','坐标展示源输入；统一目标下仍保留各来源的空间与货量差异',[EXT+'/reserved_validation/inputs',EXT+'/来源输入对照.md']);
 const names=['dk_complement_a','xtw_n351_p100','gh_c1_8_1_p100'];
 const labels=['(a) 丹麦补集 a','(b) XTW n351-p100','(c) GH C1_8_1-p100'];
 for(let k=0;k<3;k++){
  const d=JSON.parse(await fs.readFile(EXT+'/reserved_validation/inputs/'+names[k]+'.json','utf8'));
  const n=d.nodes, x=n.slice(1).map(v=>Number((v[1]-n[0][1]).toFixed(6))),y=n.slice(1).map(v=>Number((v[2]-n[0][2]).toFixed(6)));
  s.charts.add('scatter',{position:{left:65+390*k,top:100,width:360,height:380},title:labels[k],titleTextStyle:{typeface:FONT,fontSize:25,bold:true},series:[{name:'客户',xValues:x,values:y,marker:{symbol:'circle',size:4,fill:[C.blue,C.teal,C.orange][k]},line:{fill:'none',width:0}},{name:'仓库',xValues:[0],values:[0],marker:{symbol:'diamond',size:11,fill:C.navy},line:{fill:'none',width:0}}],scatterOptions:{style:'marker'},hasLegend:false,xAxis:{min:-300,max:300,majorUnit:100,tickLabelPosition:'low',textStyle:{typeface:NUM,fontSize:16}},yAxis:{min:-300,max:300,majorUnit:100,tickLabelPosition:'low',textStyle:{typeface:NUM,fontSize:16},majorGridlines:{fill:C.line,width:0.5}},chartFill:C.white});chartOwners.push(P.slides.items.length);
 }
 text(s,'坐标为相对仓库的 x、y（km）；深蓝菱形为仓库，三图采用共同坐标范围',72,484,1120,25,19,C.gray);
 table(s,[['输入统计（预留）','丹麦','XTW','GH'],['平均单客需求 / 车容量','30.9%','4.9%','5.7%'],['最近客户距离中位数','2.9 km','15.9 km','7.6 km']],65,517,1140,98,[480,220,220,220],21);
}


{
 const a=add('评价协议：同核、同初解、同预算，分批报告结果','同一案例和种子内的方法共用物理核，在线搜索预算均为 60 秒',[recent,main,syncPath+'/RESULTS.md']);
 table(a,[['实验组','案例 / 种子','方法数','终点 / 独立复算路线'],
 ['近期五法比较','30个已测案例 × 3种子','6','540 / 12,239'],
 ['同期强对照与消融','同30例 × 同3种子','4','360 / '+sync.independent_audit.routes.toLocaleString('en-US')],
 ['历史全方法比较','27个主面板案例 × 3种子','13','1,053 / 30,899']],65,118,1140,240,[330,310,120,380],23,[2]);
 const labels=[['输入','100客、20吨、固定单位映射'],['配对','共同初解、种子与物理核'],['计时','模型就绪后60秒在线搜索'],['评价','路线、时刻与净效益独立复算']];
 labels.forEach(([v,d],i)=>{const x=75+i*290;shape(a,x,405,270,112,C.light,C.line,'roundRect');text(a,v,x+10,416,250,34,27,C.blue,true,'center');text(a,d,x+10,459,250,45,22,C.ink,false,'center');});
 text(a,'主面板：27例 / 20几何。低重叠 XTW：10例，其中7例复用、3例替换。',75,548,1120,35,24,C.navy);
 text(a,'MASKCO 使用冷链适配权重；近期四项神经对照使用作者公开权重直接迁移。',75,590,1120,30,22,C.gray);
}

{
 const a=add('近期主结果｜六法在三来源的净效益对比','锁版 MASKCO 在三个来源均列第 1；PyVRP-HGS 为本轮最接近的对照',[recent,DIR+'/build/recent5_sources.json']);
 const keys=['PDPCDPG-D100','XTW-p100','GH-p100'];
 const vals=m=>keys.map(k=>recentData.panels[k].scores[m].toFixed(2));
 table(a,[['方法名称','期刊 / 会议（年）','期刊 / 会议等级','丹麦 / U','XTW / U','GH / U'],
 ['MASKCO（本文）','—','—',...vals('ORDER_SPLIT')],
 ...recentSources.methods.map(m=>[m.method,m.venue_short+' ('+m.publication_year+')',m.grade_display,...vals(m.method==='PyVRP-HGS'?'PyVRP':m.method)])],65,126,1140,350,[205,245,180,170,170,170],21,[1]);
 text(a,'会议：CCF 2026第七版；期刊：中科院2025大类。IJOC为计算机科学3区*。',70,513,1120,35,22,C.gray);
 text(a,'*依据公开逐刊分区页；官方分区原表未直核。TMLR分区尚未核实。',70,560,1120,34,21,C.gray);
 note(a,JSON.stringify(recentSources));
}

const methods=['ORDER_SPLIT','ORDER_SPLIT_D','HYBRID','HYBRID_D','ALNS','NDS-Econ','DIST','DIST_SLOT','VNS','DeepACO','CaR','POMO','AttentionModel'];
const values=[[989574.94,144963.45,173650.84],[989575.89,144934.10,173620.62],[989568.65,144867.41,173641.91],[989546.14,144851.86,173593.98],[989387.02,144882.10,173607.83],[989227.45,144876.36,173523.63],[989403.91,144464.68,173386.83],[989379.17,144580.18,173402.38],[988898.86,144142.34,173286.34],[987170.62,139486.94,169867.40],[987170.62,139208.97,169232.13],[987170.62,139085.42,169056.07],[987170.62,137715.88,166195.37]];
const ranks=[[2,1,1],[1,2,3],[3,5,2],[4,6,5],[6,3,4],[8,4,6],[5,8,8],[7,7,7],[9,9,9],[13,10,10],[13,11,11],[13,12,12],[13,13,13]];


{
 const a=add('历史同期十三法：发表载体、等级与三来源净效益','净效益 U 越高越好，来源内按几何等权汇总',[main,DIR+'/build/venue_ranks.json',DIR+'/references_academic.md']);
 const venues=['本文','本文消融','本文实现','本文消融','Transp. Sci. (2006)','TMLR (2025)','本文参照','本文参照','Comput. Oper. Res. (1997)','NeurIPS (2023)','ICLR (2026)','NeurIPS (2020)','ICLR (2019)'];
 const grades=['—','—','—','—','中科院 2 区*','中科院：未核实','—','—','中科院 2 区*','CCF A','CCF A','CCF A','CCF A'];
 table(a,[['方法名称','期刊 / 会议（年）','期刊 / 会议等级','丹麦 / U','XTW / U','GH / U'],...methods.map((m,i)=>[m,venues[i],grades[i],...values[i].map(v=>v.toFixed(2))])],65,104,1140,490,[192,250,182,172,172,172],18,[1]);
 text(a,'CCF：2026第七版。中科院：2025版，工程技术大类。*公开分区页一致，官方逐刊表未直核。',68,603,1132,28,16,C.gray);
 note(a,refText);
}



{
 const a=add('近期五法比较：提升幅度与几何变异','相对同期 PyVRP：三来源等权 +2,661.58 U，17/20 个几何获胜',[recent]);
 drawRecentEffects(a,ctx);
}
{
 const a=add('补充验证：锁版四法的同期强基线比较','三个主来源及低重叠 XTW 均列同期四法第 1；全部终点独立复算通过',[syncPath+'/RESULTS.md']);
 drawSyncComparison(a,ctx,sync);
}
{
 const a=add('同规则消融：热图在固定时间预算下的净增量','仅改变排序信息，保留同一搜索结构、分车规则、初解与严格评价',[syncPath+'/RESULTS.md']);
 drawSyncAblation(a,ctx,sync);
}
{
 const a=add('组件解释：顺序分车收益与品质、成本取舍','同批组件对比与分项分解回答不同问题，热图贡献单独计算',[main]);
 drawComponentEffects(a,ctx);
}

{
 const data=JSON.parse(await fs.readFile(DIR+'/build/route_case.json','utf8'));
 const s=add('实例解释：路线结构、车数与模型使用','本例 +112.36 U、6→5辆车；原面板普通重插的热图选用比例为61%–72%',[data.source_input,data.source_paired_csv,data.arms.ORDER_SPLIT.source_cell,data.arms.ORDER_SPLIT_D.source_cell]);
 drawRouteCase(s,ctx,data);chartOwners.push(P.slides.items.length);
 note(s,JSON.stringify(data));
 note(s,'本页是主验证中的一个正向案例，不用于估计总体平均效应。距离费用节省184.18444 U，品质价值减少63.28691 U，制冷费用增加8.54042 U，合计增益112.35710 U。两个终点均有已存独立审计记录。');
}


{
 const a=add('计算成本：在线预算与独立进程总用时','进程总时间覆盖启动、准备、搜索与输出；在线解选择仍统一截止于 60 秒',[syncPath+'/RESULTS.md']);
 drawProcessTime(a,ctx,sync);
}
{
 const a=add('研究结论：掩码重构与经济分车的静态冷链优化','完整方法的竞争力与热图的独立增量，分别由近期比较和同规则消融支持',[recent,syncPath+'/RESULTS.md',main]);
 drawCompactConclusion(a,ctx,sync);
 note(a,refText);note(a,JSON.stringify(recentSources));
}

if(P.slides.items.length!==20)throw new Error('Expected 20 slides, got '+P.slides.items.length);
await fs.writeFile(DIR+'/build/slide_manifest_compact.json',JSON.stringify({slideList,chartOwners:[...new Set(chartOwners)],tableOwners:[...new Set(tableOwners)]},null,2));
await (await PresentationFile.exportPptx(P)).save(DIR+'/build/candidate_compact_final.pptx');
console.log('Exported',P.slides.items.length);
