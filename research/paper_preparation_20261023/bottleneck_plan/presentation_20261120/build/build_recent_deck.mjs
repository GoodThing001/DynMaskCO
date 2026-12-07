import fs from 'node:fs/promises';
import {drawRecentDelta,drawRecentCI,drawCostProtocol,drawExtendedRank} from './recent5_visuals.mjs';
import path from 'node:path';
import {drawFramework,drawHybridReconstruction,drawSplitSearch} from './academic_frameworks_blue.mjs';
import {drawTask,drawObjective,drawModel,drawSplit,drawDataFlow,drawDataSelection,drawProtocol,drawComparators,drawStoredHeatmap} from './academic_details_blue.mjs';

import {drawHeatmapUse,drawSplitUse,drawPaperConclusion} from './paper_visuals_blue.mjs';
import {drawRankHeatmap,drawRouteCase,drawPairedAblation} from './academic_results_blue.mjs';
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
const C={navy:'#293E52',blue:'#1C649A',cyan:'#90B8D5',teal:'#477FA8',orange:'#8CAFC9',red:'#293E52',ink:'#263645',gray:'#687887',light:'#F3F6F8',pale:'#E7F0F6',line:'#CFDCE6',white:'#FFFFFF'};
const FONT='华文楷体', NUM='Times New Roman';
const chartOwners=[],tableOwners=[],slideList=[];
const main=EXT+'/reserved_validation/RESULTS.md';
const low=EXT+'/xtw_low_overlap/RESULTS.md';
const total=EXT+'/总报告.md';
const recent=BASE+'/recent5_20261120/results/benchmark01/RESULTS.md';
const recentData=JSON.parse(await fs.readFile(BASE+'/recent5_20261120/results/benchmark01/recent_summary.json','utf8'));
const recentSources=JSON.parse(await fs.readFile(DIR+'/build/recent5_sources.json','utf8'));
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
// 3. Task.
{
 const s=add('任务｜单仓、多车与冷链配送的约束关系','决策客户归属、访问顺序及合法时刻，以车队总净效益统一评价',[ROOT+'/C-VRP_Cold-chainVehicleRoutingProblem/configs/static_delivery/publication_model_v1.json']);
 drawTask(s,ctx);
}
// 4. Objective.
{
 const s=add('目标函数｜品质价值与运输、制冷费用共同决定 U','固定品质模型：P = 5/3 U/kg，c_d = 1 U/km，c_f = 0.0972 U/(车·min)',[ROOT+'/C-VRP_Cold-chainVehicleRoutingProblem/configs/static_delivery/publication_model_v1.json']);
 drawObjective(s,ctx);
 note(s,'零阶品质衰减 q_i=1−k(T)(t_服务完成−t_出库)，q_i≥0.8。k(T)=60*k_ref*exp[-Ea/R*(1/T−1/Tref)]，k_ref=3.08e−6 s−1，Ea=77900 J/mol，Tref=275 K。车速1 km/min；20吨车；启用费0。');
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

{
 const a=add('固定模型的网络结构与训练目标','交叉熵学习邻接结构，在线候选由冷链净效益 U 评价',[ROOT+'/C-VRP_Cold-chainVehicleRoutingProblem/scripts/static_profit/profit_neural.py',ROOT+'/C-VRP_Cold-chainVehicleRoutingProblem/scripts/static_profit/profit_core.py',ROOT+'/MASKCO_code/models/TSPModel.py']);
 drawModel(a,ctx);
 note(a,'101节点含仓库。maskco_base / maskco_256；seed2000；1440步。16层编码器、6层解码器、嵌入256、8头、SwiGLU768、19127808参数。前11输入通道为相对坐标、需求、时窗、服务、品质衰减率、最低品质、货值、制冷系数、可见标记，基础版后5通道恒0。目标Y由完整教师路线双向邻接逐行归一，仓库行权重0，100个客户行权重1。遮20客户但CE覆盖全部客户行。AdamW lr=1e-4, weight_decay=1e-4, grad_clip=1。在线预测掩码40客。');
}

// 6. Complete framework and learned scores.
{
 const s=add('整体框架｜冻结预测、经济重构与分车形成搜索闭环','同规则距离消融保留相同搜索结构，只替换排序信息',[total,main]);
 drawFramework(s,ctx);
}

{
 const a=add('普通重插｜一次预测支持六种经济重构试选','排序信息缩小候选范围，实际收益由严格冷链路线评价决定',[total,main]);
 drawHybridReconstruction(a,ctx);
}
{
 const a=add('跨车重构｜访问顺序搜索与经济分车相结合','每三轮触发，选取 2–4 条完整路线、至多 24 客，分车组限时 0.30 秒',[total,main]);
 drawSplitSearch(a,ctx);
}

{
 const data=JSON.parse(await fs.readFile(DIR+'/build/heatmap_case.json','utf8'));
 const s=add('真实热图｜遮蔽上下文改变同一批客户的边分数','丹麦初解条件示例：总预测掩码均为 40 客，展示实际移动客户中的前 10 客',[data.source_npz,data.source_config,data.source_metadata]);
 drawStoredHeatmap(s,ctx,data);
 note(s,JSON.stringify(data));
 note(s,'两图是同一冻结网络与父状态的原始对称边logits，不是概率、可行性或净效益。共同色标取展示子矩阵的实际范围。该诊断与后面的XTW终点路线案例分属不同记录。');
}
// 7. Split.
{
 const s=add('经济分车｜给定访问顺序上的可行连续分段图','动态规划求给定顺序内的最优分车，客户访问顺序由外层搜索提出',[total,'https://doi.org/10.1016/0305-0483(83)90033-6','https://www.sciencedirect.com/science/article/pii/S0305054815002798']);
 drawSplit(s,ctx);
 note(s,'经典Split依据：Beasley, Omega 1983；Vidal, Computers & Operations Research 2016。本项目按严格冷链路线定价，不继承普通CVRP的线性复杂度结论。');
}
// 8. Dataset selection.
{
 const s=add('数据流程｜固定来源与映射，分开训练和验证角色','全部使用公开原始输入的固定配送映射，并以几何分组汇总',[DIR+'/references_academic.md',main,low]);
 drawDataFlow(s,ctx);
 note(s,refText);
}

{
 const a=add('数据选取｜三类外部来源保留不同空间与需求特征','公开原件固定选取，统一静态配送评价，同时保留来源身份',[main,EXT+'/来源输入对照.md',DIR+'/references_academic.md']);
 drawDataSelection(a,ctx);note(a,refText);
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
  s.charts.add('scatter',{position:{left:65+390*k,top:100,width:360,height:380},title:labels[k],titleTextStyle:{typeface:FONT,fontSize:25,bold:true},series:[{name:'客户',xValues:x,values:y,marker:{symbol:'circle',size:4,fill:[C.blue,C.teal,C.orange][k]},line:{fill:'none',width:0}},{name:'仓库',xValues:[0],values:[0],marker:{symbol:'diamond',size:11,fill:C.red},line:{fill:'none',width:0}}],scatterOptions:{style:'marker'},hasLegend:false,xAxis:{min:-300,max:300,majorUnit:100,tickLabelPosition:'low',textStyle:{typeface:NUM,fontSize:16}},yAxis:{min:-300,max:300,majorUnit:100,tickLabelPosition:'low',textStyle:{typeface:NUM,fontSize:16},majorGridlines:{fill:C.line,width:0.5}},chartFill:C.white});chartOwners.push(P.slides.items.length);
 }
 text(s,'坐标为相对仓库的 x、y（km）；深蓝菱形为仓库，三图采用共同坐标范围',72,484,1120,25,19,C.gray);
 table(s,[['输入统计（预留）','丹麦','XTW','GH'],['平均单客需求 / 车容量','30.9%','4.9%','5.7%'],['最近客户距离中位数','2.9 km','15.9 km','7.6 km']],65,517,1140,98,[480,220,220,220],21);
}
// Evaluation protocol.
{
 const a=add('实验协议｜近期六法与历史十三法分别报告','各批次均从共同初解出发，使用严格冷链评价器复算终点',[recent,main]);
 table(a,[['实验批次','案例与种子','方法数','终点 / 路线复算'],
 ['近期对比：主面板','27例 × 3种子','6','486 个终点'],
 ['近期对比：含低重叠','30个不同案例 × 3种子','6','540 / 12,239'],
 ['历史主面板','27例 × 3种子','13','1,053 / 30,899']],65,119,1140,244,[310,350,130,350],24,[2]);
 const b1=shape(a,75,417,324,117,C.pale,C.blue,'roundRect');
 const b2=shape(a,478,417,324,117,C.pale,C.blue,'roundRect');
 const b3=shape(a,881,417,324,117,C.pale,C.blue,'roundRect');
 text(a,'共同输入与初解',90,436,294,65,28,C.navy,true,'center');
 text(a,'单物理核 · 在线60秒',493,436,294,65,27,C.navy,true,'center');
 text(a,'独立复算 · 几何汇总',896,436,294,65,27,C.navy,true,'center');
 for(const [x,y] of [[b1,b2],[b2,b3]]){const e=a.shapes.connect(x,y,{kind:'straight',line:{fill:C.blue,width:2},tail:{type:'triangle',width:'sm',length:'sm'}});e.bringToFront();}
 text(a,'主面板与低重叠面板共享 7 个 XTW 案例；合计按不同案例去重。',75,570,1120,38,23,C.gray);
 note(a,'27主例+低重叠新增3例=30不同案例。主面板486终点；低重叠180终点与主面板共享126，去重总计540。原始结果按种子平均、来源内几何等权，再三来源等权。');
}
{
 const a=add('计算口径｜模型就绪后的在线搜索为共同预算','60 秒包括在线神经前向与搜索；准备计时、离线权重来源分别列示',[recent]);
 drawCostProtocol(a,ctx);
}
// 11. Comparator architecture.
{
 const s=add('历史对照｜不同搜索机制接入同一冷链任务','历史批次包含七项外部参比与六项内部方法，用于机制与同目标强基线比较',[DIR+'/references_academic.md',main]);
 drawComparators(s,ctx);
 note(s,refText);
 note(s,'ALNS框架软件：Wouda & Lan, JOSS 2023。NDS-Econ是本项目适配名，正式方法为NDS。四项构造式神经参比使用epoch50/11400更新的冷链权重。');
}
// Concurrent recent baselines.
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
{
 const a=add('近期主结果｜五项近期方法的分来源配对差','三来源各自均优于五项近期对照，差值使用同批终点计算',[recent]);
 drawRecentDelta(a,ctx);
}
{
 const a=add('近期主结果｜来源等权差值与几何整簇区间','相对 PyVRP-HGS：+2,661.58 U；主面板 17/20 个几何获胜',[recent]);
 drawRecentCI(a,ctx);
}
{
 const a=add('扩展汇总｜近期六法与历史参比的十八法名次','三个主来源为第 1/18，低重叠 XTW 为第 2/18；这是分批汇总名次',[recent,main,low]);
 drawExtendedRank(a,ctx);
}
{
 const a=add('低重叠复核｜同期六法领先，分批汇总位列第二','低重叠十例上，相对同期 PyVRP 高 2,057.24 U；6/10 个几何获胜',[recent,low]);
 const p=Object.values(recentData.panels)[3];
 table(a,[['方法名称','期刊 / 会议（年）','期刊 / 会议等级','低重叠净效益 / U','同期名次'],
 ['MASKCO（本文）','—','—',p.scores.ORDER_SPLIT.toFixed(2),'1'],
 ...recentSources.methods.map(m=>{const k=m.method==='PyVRP-HGS'?'PyVRP':m.method;return [m.method,m.venue_short+' ('+m.publication_year+')',m.grade_display,p.scores[k].toFixed(2),String(p.ranks_recent[k])];})],65,120,1140,350,[205,275,200,260,100],21,[1]);
 text(a,'相对历史同规则距离版：−11.29 U（跨批）。历史同期热图消融：+3.42 U。',72,515,1120,39,24,C.navy);
 text(a,'低重叠面板：7 个复用案例 + 3 个替换案例；每例至多 8/100 个历史客户位置。',72,563,1120,39,22,C.gray);
 note(a,'跨批差值不能替代历史同期热图消融。名次与均值来自recent_summary.json。期刊会议等级口径同近期主结果表。');
}
// 12. Matched neural attribution.
{
 const s=add('消融设计｜排序信息分叉，其余搜索条件对齐','以配对净效益差衡量神经信息增量，DIST 与 DIST_SLOT 另作物理参照',[main,DIR+'/references_academic.md']);
 drawPairedAblation(s,ctx);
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

// 13. Complete ranking heatmap.
{
 const s=add('历史同期十三法｜三来源排名热力图','ORDER_SPLIT 三来源均进前三；丹麦同规则距离版略高',[main]);
 drawRankHeatmap(s,ctx,methods,ranks);
 note(s,JSON.stringify({methods,values,ranks}));
}
{
 const data=JSON.parse(await fs.readFile(DIR+'/build/route_case.json','utf8'));
 const s=add('路线案例｜同一 XTW 案例的两种 60 秒终点','本例净收益增加 112.36 U，车辆由 6 辆减为 5 辆；作为配对路线实例展示',[data.source_input,data.source_paired_csv,data.arms.ORDER_SPLIT.source_cell,data.arms.ORDER_SPLIT_D.source_cell]);
 drawRouteCase(s,ctx,data);chartOwners.push(P.slides.items.length);
 note(s,JSON.stringify(data));
 note(s,'本页是主验证中的一个正向案例，不用于估计总体平均效应。距离费用节省184.18444 U，品质价值减少63.28691 U，制冷费用增加8.54042 U，合计增益112.35710 U。两个终点均有已存独立审计记录。');
}
// 14-16. Each dataset comparison.
for(let k=0;k<3;k++){
 const label=['丹麦配送补集','XTW 预留面板','GH800 投影'][k];
 const summary=['比 ALNS 高 187.92 U；相对同规则距离低 0.95 U','比 ALNS 高 81.35 U；热图增量 +29.35 U','比 ALNS 高 43.01 U；热图增量 +30.22 U'][k];
 const s=add('历史同期结果｜'+label,summary,[main]);
 const indices=[0,1,2,3,4,5,8];
 chart(s,indices.map(i=>methods[i]),[{name:'相对 ALNS 净效益差 U',values:indices.map(i=>Math.round((values[i][k]-values[4][k])*100)/100)}],70,112,780,461,{title:'相对同批 ALNS 的净效益差 / U',horizontal:true,format:'0.00',unit:200,colors:indices.map(i=>i===0?C.teal:i===1?C.orange:i===4?C.gray:C.blue)});
 stat(s,['2 / 13','1 / 13','1 / 13'][k],'完整阵容名次',900,135,270);
 text(s,'对 ALNS '+['+0.019%','+0.056%','+0.025%'][k],875,289,320,34,24,C.teal,true,'center');
 table(s,[['热图对同规则距离','结果'],['平均增量 U',['−0.95','+29.35','+30.22'][k]],['改善几何',['3 / 5','6 / 10','4 / 5'][k]],['正向种子',['1 / 3','3 / 3','3 / 3'][k]]],870,350,320,219,[210,110],22);
 text(s,['5 个几何、3 个种子；对 ALNS 5/5 个几何改善。','10 个几何、3 个种子；对 ALNS 8/10 个几何改善。','12 例、5 个几何，组内先平均；对 ALNS 5/5 个几何改善。'][k],75,590,1120,32,22,C.gray);
}
// 17. Overlap.
{
 const s=add('历史同期消融｜低重叠 XTW 的热图增量缩小','历史十三法中完整方法列第 1；同期热图增量为 +3.42 U',[low]);
 chart(s,['原十例','原低重叠七例','新增三例','低重叠十例'],[{name:'热图 − 同规则距离',values:[29.35,31.04,-61.02,3.42]}],65,116,750,360,{title:'几何等权热图增量 / U',format:'0.00',colors:[C.blue,C.blue,C.orange,C.teal]});
 table(s,[['复核结果','低重叠十例'],['完整 13 项名次','1'],['相对 ALNS','+69.27 U'],['热图增量区间','[−38.76, +44.30]'],['正向种子','2 / 3']],865,139,330,310,[160,170],23);
 text(s,'原三例与历史共享 71–100 个客户位置；补充时保留七例、按官方顺序另取三例。\n新增 117 个终点全部独立复算，低重叠每例至多 8/100 个位置曾出现。',70,510,1120,73,25);
}
// 18. Seeds.
{
 const s=add('历史同期消融｜热图增量随来源与搜索种子变化','三个配对搜索种子与几何簇区间共同描述收益的稳定性',[main,low]);
 chart(s,['丹麦','XTW 主面板','GH'],[{name:'33001',values:[42.41,45.96,44.39],fill:C.blue},{name:'33002',values:[-8.31,33.49,19.74],fill:C.teal},{name:'33003',values:[-36.96,8.59,26.53],fill:C.orange}],80,116,1110,380,{title:'ORDER_SPLIT − 同规则距离 / U',legend:true,format:'0.00'});
 table(s,[['口径','三来源等权增量','95% 几何簇描述区间'],['原预留主面板','+19.54 U','[+5.12, +34.25] U'],['采用低重叠 XTW','+10.90 U','[−6.29, +28.06] U']],65,516,1140,100,[470,280,390],21);
 note(s,'区间固定搜索种子，按来源内几何整簇重采样，是面板波动描述，不等于训练随机性或总体泛化保证。');
}

{
 const a=add('机制记录｜热图参与了多数普通重插时段','原始与校准热图合计被选中约 61%–72%；同一预测在重构中复用',[EXT+'/reserved_validation/results/reserve02/分车机制.md']);
 const usage=JSON.parse(await fs.readFile(DIR+'/build/heatmap_use.json','utf8'));
 drawHeatmapUse(a,ctx,usage);chartOwners.push(P.slides.items.length);
 note(a,JSON.stringify(usage.chart));
 note(a,'完成试选的时段按三类边排序统计，含既定轮换次序处理的平局。regret-2是另一维度，三来源使用比例40.0/35.2/31.5%。热图选择比例不等于净效益贡献比例。');
}
{
 const a=add('机制记录｜经济分车反复更新车队历史最好值','记录实际搜索过程中的直接改进次数，按几何等权汇总',[EXT+'/reserved_validation/results/reserve02/分车机制.md']);
 drawSplitUse(a,ctx);
 note(a,'三来源神经版平均尝试12562/9775/11175条访问序列，前向8.23/8.21/8.24秒。直接刷新纪录是当时提高历史最佳U，不代表所有后续方法差异都来自分车。');
}

// 19. Throughput.
{
 const s=add('消融｜单次重构更好，仍需覆盖神经前向成本','预测复用减少重复前向开销，最终比较采用同一时间预算',[BASE+'/maskco_heatmap_calibration_20261119/DIAGNOSIS.md',total]);
 chart(s,['C2','XTW','GH'],[{name:'同重构次数',values:[81.88,273.35,103.47],fill:C.teal},{name:'同 60 秒',values:[-99.70,-35.96,-33.59],fill:C.orange}],65,116,730,360,{title:'旧 SLOT：热图相对距离的净效益差 / U',legend:true,format:'0.00'});
 stat(s,'86–88%','旧 SLOT 的前向时间占比',860,145,330,C.orange);
 stat(s,'约 8.2 秒','ORDER_SPLIT 外测每分钟前向',860,345,330,C.teal);
 text(s,'旧版纯距离在一分钟内可完成约 9–10 倍重构。\n新版本用一次预测支持多次经济重插和顺序分车。',70,528,1110,72,26);
 note(s,'旧同工作量与同时间为同一SLOT诊断。当前ORDER_SPLIT预留面板前向秒：8.23/8.21/8.24。不同批次时间仅作机制描述，不组成配对性能结论。');
}
// 20. Version matched ablation.
{
 const s=add('消融｜经济分车提高整套方法，热图增量各有变化','方法升级的收益与神经信息的增量分开度量',[main]);
 chart(s,['丹麦','XTW','GH'],[{name:'新神经版 − 旧 HYBRID',values:[6.29,96.04,8.94],fill:C.blue},{name:'新距离版 − 旧 HYBRID_D',values:[29.76,82.24,26.64],fill:C.orange}],65,116,1140,360,{title:'同一预留面板上的版本变化 / U',legend:true,format:'0.00'});
 table(s,[['两版热图增量之差','丹麦','XTW','GH'],['(新神经 − 新距离) − (旧神经 − 旧距离)','−23.46','+13.80','−17.71']],65,510,1140,88,[650,163,163,164],22);
 note(s,'差中差的描述区间分别为[-60.12,+13.19]、[-49.30,+75.64]、[-55.43,+10.60] U。不能把分车总增益全部归因于MASKCO信息。');
}
// 21. Cost.
{
 const s=add('消融｜品质价值、里程与制冷的贡献分解','丹麦的运输节省被品质损失抵消，XTW 与 GH 的主要获益项不同',[main]);
 chart(s,['丹麦','XTW','GH'],[{name:'品质价值改善',values:[-14.05,17.12,3.32],fill:C.blue},{name:'里程成本节省',values:[12.18,10.57,18.89],fill:C.teal},{name:'制冷成本节省',values:[0.92,1.66,8.02],fill:C.orange}],65,116,1140,355,{title:'神经版相对同规则距离版的分项增量 / U',legend:true,format:'0.00'});
 table(s,[['分项合计（原始精度）','丹麦','XTW','GH'],['净效益差 U','−0.95','+29.35','+30.22']],65,510,1140,96,[570,190,190,190],24);
 note(s,'分项显示值四舍五入后可能有0.01 U加和差，合计使用原始总净效益配对差。');
}

// Interpretation of the evaluated implementations.
{
 const a=add('结果讨论｜完整方法性能与神经信息贡献分开解释','近期对比回答冷链实现的整体性能，历史同规则消融回答热图的独立增量',[recent,main,low]);
 table(a,[['维度','结果与解释'],
 ['完整方法','近期六法三来源均第1；相对PyVRP +2,661.58 U，17/20几何获胜'],
 ['热图贡献','历史同期：丹麦 −0.95 U，XTW +29.35 U，GH +30.22 U'],
 ['低重叠','同期六法第1；十八法分批汇总第2；历史同期热图 +3.42 U'],
 ['权重条件','MASKCO使用冷链适配权重；近期四个神经对照用作者公开权重直接迁移'],
 ['PyVRP接入','内层使用品质损失下界代理；候选以完整非线性冷链净效益回评'],
 ['计算条件','同物理核、模型就绪后60秒；搜索前准备与离线训练不计入在线预算']],65,117,1140,441,[180,960],23);
 text(a,'结果对应已测数据映射、检查点和实现。热图增量采用同期配对消融，分批名次单列。',70,583,1120,30,21,C.gray);
}
{
 const a=add('研究结论｜掩码重构与经济分车提升静态冷链配送净效益','冻结预测模型参与重插与跨车顺序搜索，经济分车按严格冷链净效益选择车队',[recent,main,low]);
 stat(a,'3 / 3','主来源同期六法第 1',75,121,340,C.navy);
 stat(a,'+2,661.58 U','对近期最强对照 PyVRP',470,121,340,C.blue);
 stat(a,'17 / 20','主面板胜出几何',865,121,340,C.navy);
 table(a,[['研究问题','实验结论'],
 ['方法整体性能','近期五项对照均被超过；跨来源等权差值的描述区间均为正'],
 ['学习信息作用','真实热图随残缺路线变化，约61%–72%普通重插时段选用神经排序'],
 ['结构与定价协同','候选顺序搜索与品质—里程—制冷联合分车共同优化车队净效益'],
 ['适用范围','热图增量随来源变化；低重叠复核中同规则收益较小']],65,356,1140,248,[250,890],25);
}
// Recent baseline bibliography.
{
 const a=add('参考文献｜近期五项对比方法','正式论文版本与年份对应本轮实验登记；分区与会议等级注明目录年份',[DIR+'/build/recent5_sources.json']);
 table(a,[['方法','作者与正式题名','发表载体'],...recentSources.methods.map(m=>[m.method,m.short_citation+'. '+m.title,m.venue_short+', '+m.publication_year])],65,118,1140,470,[180,700,260],21);
 note(a,JSON.stringify(recentSources));
}
// Method bibliography.
{
 const refs=[
 ['[1] MaskCO','Chen, Li & Yan. MaskCO: Masked Generation Drives Effective\nRepresentation Learning and Exploiting for Combinatorial Optimization','ICLR, 2026'],
 ['[2] ALNS','Ropke & Pisinger. An Adaptive Large Neighborhood Search\nHeuristic for the Pickup and Delivery Problem with Time Windows','Transportation Science, 2006'],
 ['[3] VNS','Mladenović & Hansen. Variable neighborhood search','Computers & Operations\nResearch, 1997'],
 ['[4] NDS','Hottung et al. Neural Deconstruction Search for Vehicle Routing Problems','TMLR, 2025'],
 ['[5] AM','Kool et al. Attention, Learn to Solve Routing Problems!','ICLR, 2019'],
 ['[6] POMO','Kwon et al. POMO: Policy Optimization with Multiple Optima\nfor Reinforcement Learning','NeurIPS, 2020'],
 ['[7] DeepACO','Ye et al. DeepACO: Neural-enhanced Ant Systems\nfor Combinatorial Optimization','NeurIPS, 2023'],
 ['[8] CaR','Bi et al. Towards Efficient Constraint Handling\nin Neural Solvers for Routing Problems','ICLR, 2026']
 ];
 for(let k=0;k<2;k++){
  const a=add(k===0?'参考文献：基础模型与邻域搜索':'参考文献：学习式对比方法','作者、正式题名和发表载体分别列明',[DIR+'/references_academic.md']);
  table(a,[['方法','作者与正式题名','发表载体'],...refs.slice(k*4,k*4+4)],65,132,1140,414,[180,650,310],20);
  text(a,k===0?'MaskCO / ALNS / VNS / NDS':'AttentionModel / POMO / DeepACO / CaR',72,574,1110,31,22,C.gray);
  note(a,refText);
 }
}
// 31. Dataset and split references.
{
 const s=add('参考文献｜数据来源与经济分车依据','文献与数据来源链接保存在备注，正文列示直接来源和固定选取规则',[DIR+'/references_academic.md']);
 table(s,[['主题','文献 / 数据条目','发表载体与年份'],['Split','Beasley. Route First—Cluster Second Methods for Vehicle Routing','Omega，1983'],['Split 算法','Vidal. Technical note: Split algorithm in O(n)\nfor the capacitated vehicle routing problem','Computers & Operations Research，2016'],['VRPTWQ','Hülagü et al. An Exact Algorithm for the Vehicle Routing\nProblem with Time Windows and Perishable Products','Transportation Science，2026'],['XTW','Uchoa et al. Generation of the XTW and XLTW Instances','CVRPLIB 技术说明，2026'],['GH','Homberger & Gehring. Two Evolutionary Metaheuristics…\nA two-phase hybrid metaheuristic…','INFOR，1999；EJOR，2005'],['丹麦易腐品','Nisyrios. Dynamic PDPCDPG with Rolling-Horizon，V2\nWen et al. Vehicle Routing with Cross-Docking','Mendeley Data，2026\nJORS，2009（底座）'],['ALNS 软件','Wouda & Lan. ALNS: a Python implementation…','JOSS，2023']],65,109,1140,490,[180,650,310],20);
 note(s,refText);
}

await fs.mkdir(DIR+'/build/render_recent_v2',{recursive:true});
await fs.writeFile(DIR+'/build/slide_manifest_recent.json',JSON.stringify({slideList,chartOwners:[...new Set(chartOwners)],tableOwners:[...new Set(tableOwners)]},null,2));
await (await PresentationFile.exportPptx(P)).save(DIR+'/build/candidate_recent_v2.pptx');
console.log('exported',P.slides.items.length);
for(let i=0;i<P.slides.items.length;i++){
 const stem='slide-'+String(i+1).padStart(2,'0');
 const b=await P.export({slide:P.slides.getItem(i),format:'png',scale:1});
 await fs.writeFile(DIR+'/build/render_recent_v2/'+stem+'.png',new Uint8Array(await b.arrayBuffer()));
 if(i%5===0)console.log('rendered',i+1);
}
console.log('finished');
