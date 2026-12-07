import fs from 'node:fs/promises';
import path from 'node:path';
import {drawTask,drawObjective,drawEvolution,drawSplit,drawFramework} from './mechanism_visuals.mjs';
import {drawDataFlow,drawProtocol,drawComparators,drawPlan,drawFuture,drawProgress} from './research_visuals.mjs';
import {drawRankHeatmap,drawDiagnostics,drawGaps,drawStoredHeatmap,drawRouteCase,drawPairedAblation} from './result_visuals.mjs';
import {FileBlob, PresentationFile} from 'file:///C:/Program%20Files/WindowsApps/OpenAI.CodexPrimaryRuntime.v26-1119-907-0_26.1119.907.0_x64__3k8sg7r9htsxt/dependencies/node/node_modules/@oai/artifact-tool/dist/artifact_tool.mjs';

const ROOT='D:/PyCharm_/MASKCO-Main';
const BASE=ROOT+'/research/paper_preparation_20261023/bottleneck_plan';
const DIR=BASE+'/presentation_20261120';
const EXT=BASE+'/maskco_perishable_external_20261119';
const REF='C:/Users/mmc/OneDrive/桌面/FAD_FMN/汇报/汇报模板.pptx';
const P=await PresentationFile.importPptx(await FileBlob.load(REF));
P.slides.delete([0,1,2]);
const C={navy:'#293E52',blue:'#007DB7',cyan:'#37AAFF',teal:'#00A583',orange:'#D86600',red:'#BD4B42',ink:'#111111',gray:'#555555',light:'#F2F6F8',pale:'#EAF3F8',line:'#D8E0E6',white:'#FFFFFF'};
const FONT='华文楷体', NUM='Times New Roman';
const chartOwners=[],tableOwners=[],slideList=[];
const main=EXT+'/reserved_validation/RESULTS.md';
const low=EXT+'/xtw_low_overlap/RESULTS.md';
const total=EXT+'/总报告.md';
const refText=await fs.readFile(DIR+'/references.md','utf8');
function shape(s,x,y,w,h,fill,line='none',geom='rect'){return s.shapes.add({geometry:geom,position:{left:x,top:y,width:w,height:h},fill,line:{fill:line,width:line==='none'?0:1}});}
function text(s,str,x,y,w,h,size=24,color=C.ink,bold=false,align='left',family=FONT){
 const a=shape(s,x,y,w,h,'none');a.text=str;a.text.insets=0;
 a.text.style={typeface:family,fontSize:size,color,bold,alignment:align,verticalAlignment:'middle',wrap:'square'};return a;
}
function add(title,conclusion='',sources=[],small=''){
 const s=P.slides.add(); s.background.fill=C.navy;
 shape(s,32,21,1216,679,C.white);
 shape(s,32,21,1216,59,C.white,C.navy,'roundRect');
 text(s,title,45,30,1168,44,32,C.ink,false);
 const n=P.slides.items.length;
 if(conclusion)text(s,conclusion,62,645,1148,39,23,C.ink,true);
 if(small)text(s,small,65,608,1140,31,17,C.gray);
 text(s,String(n-1).padStart(2,'0'),1180,679,44,18,14,C.gray,false,'right',NUM);
 s.speakerNotes.text=sources.map(x=>'来源：'+x).join('\n');
 slideList.push({number:n,title,sources});return s;
}
function note(s,txt){s.speakerNotes.append('\n'+txt);}
function table(s,rows,x=65,y=112,w=1140,h=390,widths=null,size=23,highlight=[]){
 const compact=h/rows.length<42 || size<=20;
 const t=s.tables.add({rows:rows.length,columns:rows[0].length,left:x,top:y,width:w,height:h,values:rows,columnWidths:widths??undefined});
 t.borders.assign({fill:C.line,width:1,style:'solid'});
 t.cells.block({row:0,column:0,rowCount:rows.length,columnCount:rows[0].length}).assign({textStyle:{typeface:FONT,fontSize:size,color:C.ink},margins:{left:10,right:10,top:compact?2:5,bottom:compact?2:5},anchor:'center'});
 for(let r=0;r<rows.length;r++){
  t.rows[r].height=h/rows.length;
  for(let c=0;c<rows[0].length;c++){
   const cell=t.getCell(r,c);cell.fill=r===0?C.navy:highlight.includes(r)?C.pale:r%2?C.white:C.light;
   cell.text.style={typeface:FONT,fontSize:size,color:r===0?C.white:C.ink,bold:r===0||highlight.includes(r),alignment:c===0?'left':'center',verticalAlignment:'middle',...(compact?{lineSpacing:1}: {})};
  }
 }
 tableOwners.push(P.slides.items.length);return t;
}
function chart(s,cats,series,x,y,w,h,{title='',horizontal=false,legend=false,format='0.0',min,max,unit,labels=true,colors=null}={}){
 const ch=s.charts.add('bar',{position:{left:x,top:y,width:w,height:h},categories:cats,
  series:series.map((r,i)=>({name:r.name,values:r.values,fill:r.fill??[C.blue,C.teal,C.orange,C.navy][i%4],...(colors?{points:colors.map((fill,idx)=>({idx,fill}))}:{}),...(horizontal?{dataLabelOverrides:r.values.flatMap((v,idx)=>v<-200?[{idx,position:'inEnd',textStyle:{fill:C.white,typeface:NUM,fontSize:18}}]:[])}:{})})),
  title,titleTextStyle:{typeface:FONT,fontSize:25,bold:true,fill:C.ink},hasLegend:legend,
  legend:{position:'bottom',textStyle:{typeface:FONT,fontSize:18,fill:C.ink}},
  barOptions:{direction:horizontal?'bar':'column',grouping:'clustered',gapWidth:65},
  xAxis:{tickLabelPosition:'low',textStyle:{typeface:FONT,fontSize:19,fill:C.ink},line:{fill:'#9EA9B0',width:1},majorGridlines:null},
  yAxis:{textStyle:{typeface:NUM,fontSize:17,fill:C.gray},numberFormatCode:horizontal?'0':format,...(min!==undefined?{min}:{}),...(max!==undefined?{max}:{}),...(unit?{majorUnit:unit}:{}),majorGridlines:{fill:'#E5EAED',width:0.7},line:{fill:'#9EA9B0',width:0.7}},
  dataLabels:{showValue:labels,position:'outEnd',numberFormatCode:format,textStyle:{typeface:NUM,fontSize:18,fill:C.ink}},
  chartFill:C.white,plotAreaFill:C.white,chartLine:{fill:'none',width:0}});
 chartOwners.push(P.slides.items.length);return ch;
}
function stat(s,val,label,x,y,w,color=C.blue){text(s,val,x,y,w,75,55,color,true,'center',NUM);text(s,label,x,y+83,w,62,24,C.ink,false,'center');}
function para(s,label,body,x,y,w){text(s,label,x,y,w,37,27,C.blue,true);text(s,body,x,y+46,w,100,24);}

const ctx={shape,text,table,chart,C,FONT,NUM};

// 1. Reference cover composition.
{
 const s=P.slides.add();s.background.fill=C.navy;shape(s,32,21,1216,679,C.white);
 text(s,'MASKCO 静态冷链路径优化',85,204,1110,90,63,C.ink,true,'center');
 text(s,'研究进展汇报',220,310,840,72,51,C.ink,false,'center');
 text(s,'基线与任务适配　跨来源比较　消融与后续计划',170,458,940,45,26,C.gray,false,'center');
 text(s,'2026 年 11 月 20 日',300,531,680,45,30,C.ink,false,'center');
 s.speakerNotes.text='资料截至2026年11月20日12:43，北京时间。研究目标是静态多车冷链总净效益最大化。最新完整锁版为ORDER_SPLIT。'+main;
 slideList.push({number:1,title:'MASKCO 静态冷链路径优化研究进展汇报'});
}
// 2. Overview.
{
 const s=add('进展｜完整方法已有竞争力，神经收益仍需稳定','当前重点：把神经预测的信息优势转为稳定的车队净收益',[main,low]);
 drawProgress(s,ctx);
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
 const s=add('基线｜MaskCO 通过遮蔽与恢复学习组合结构','本项目继承掩码生成骨干，冷链可行性与净效益由任务评价器处理',[ROOT+'/MASKCO_code/overview.jpg','https://proceedings.iclr.cc/paper_files/paper/2026/hash/d85816bf41e54d9b0847e02249f4fcc6-Abstract-Conference.html'], 'Chen、Li、Yan，MaskCO，ICLR 2026（会议）；图为作者原始框架');
 s.images.add({blob:new Uint8Array(await fs.readFile(ROOT+'/MASKCO_code/overview.jpg')),contentType:'image/jpeg',fit:'contain',position:{left:75,top:105,width:1130,height:330},alt:'MaskCO作者掩码生成框架'});
 table(s,[['原始机制','本项目接入'],['残缺解与遮蔽节点作为条件','读取当前可行车队及被遮客户'],['Transformer 预测连接分数','热图排序插位与跨路线客户顺序'],['多次遮蔽、恢复并搜索','严格冷链净效益评价、保存最佳可行车队']],65,450,1140,145,[460,680],23);
}
// 6. Complete framework and learned scores.
{
 const s=add('整体框架｜冻结预测、经济重构与分车形成搜索闭环','同规则距离消融保留相同搜索结构，只替换排序信息',[total,main]);
 drawFramework(s,ctx);
}
{
 const data=JSON.parse(await fs.readFile(DIR+'/build/heatmap_case.json','utf8'));
 const s=add('真实热图｜遮蔽上下文改变同一批客户的边分数','丹麦初解诊断：总预测掩码均为 40 客，展示实际移动客户中的前 10 客',[data.source_npz,data.source_config,data.source_metadata]);
 drawStoredHeatmap(s,ctx,data);
 note(s,JSON.stringify(data));
 note(s,'两图是同一冻结网络与父状态的原始对称边logits，不是概率、可行性或净效益。共同色标取展示子矩阵的实际范围。该诊断与后面的XTW终点路线案例分属不同记录。');
}
{
 const s=add('方法演进｜从插位保护到预测复用与经济分车','四个阶段保持统一冷链评价，当前完整锁版为 ORDER_SPLIT',[total,main]);
 drawEvolution(s,ctx);
 note(s,'基础适配705单元相对ALNS几何宏平均−119.0165 U；不同开发阶段保留原批次身份。');
}
// 7. Split.
{
 const s=add('经济分车｜给定访问顺序上的可行连续分段图','动态规划求给定顺序内的最优分车，客户访问顺序由外层搜索提出',[total,'https://doi.org/10.1016/0305-0483(83)90033-6','https://www.sciencedirect.com/science/article/pii/S0305054815002798']);
 drawSplit(s,ctx);
 note(s,'经典Split依据：Beasley, Omega 1983；Vidal, Computers & Operations Research 2016。本项目按严格冷链路线定价，不继承普通CVRP的线性复杂度结论。');
}
// 8. Dataset selection.
{
 const s=add('数据流程｜固定来源与映射，分开训练和验证角色','全部使用公开原始输入的固定配送映射，并以几何分组汇总',[DIR+'/references.md',main,low]);
 drawDataFlow(s,ctx);
 note(s,refText);
}
// 9. Actual spatial charts.
{
 const s=add('数据集｜真实输入的空间布局与需求结构','坐标展示源输入；统一目标下仍保留各来源的空间与货量差异',[EXT+'/reserved_validation/inputs',EXT+'/来源输入对照.md']);
 const names=['dk_complement_a','xtw_n351_p100','gh_c1_8_1_p100'];
 const labels=['丹麦补集 a','XTW n351-p100','GH C1_8_1-p100'];
 for(let k=0;k<3;k++){
  const d=JSON.parse(await fs.readFile(EXT+'/reserved_validation/inputs/'+names[k]+'.json','utf8'));
  const n=d.nodes, x=n.slice(1).map(v=>Number((v[1]-n[0][1]).toFixed(6))),y=n.slice(1).map(v=>Number((v[2]-n[0][2]).toFixed(6)));
  s.charts.add('scatter',{position:{left:65+390*k,top:100,width:360,height:380},title:labels[k],titleTextStyle:{typeface:FONT,fontSize:25,bold:true},series:[{name:'客户',xValues:x,values:y,marker:{symbol:'circle',size:4,fill:[C.blue,C.teal,C.orange][k]},line:{fill:'none',width:0}},{name:'仓库',xValues:[0],values:[0],marker:{symbol:'diamond',size:11,fill:C.red},line:{fill:'none',width:0}}],scatterOptions:{style:'marker'},hasLegend:false,xAxis:{min:-300,max:300,majorUnit:100,tickLabelPosition:'low',textStyle:{typeface:NUM,fontSize:16}},yAxis:{min:-300,max:300,majorUnit:100,tickLabelPosition:'low',textStyle:{typeface:NUM,fontSize:16},majorGridlines:{fill:C.line,width:0.5}},chartFill:C.white});chartOwners.push(P.slides.items.length);
 }
 text(s,'坐标为相对仓库的 x、y（km）；红色菱形为仓库，三图采用共同坐标范围',72,484,1120,25,19,C.gray);
 table(s,[['输入统计（预留）','丹麦','XTW','GH'],['平均单客需求 / 车容量','30.9%','4.9%','5.7%'],['最近客户距离中位数','2.9 km','15.9 km','7.6 km']],65,521,1140,85,[480,220,220,220],22);
}
// 10. Protocol.
{
 const s=add('实验流程｜共同起点、同核限时与独立路线复算','主面板 27 例 × 3 种子 × 13 项，得到 1,053 个配对终点',[main]);
 drawProtocol(s,ctx);
 note(s,'MASKCO f0_r0，训练种子2000，1440更新。搜索33001/33002/33003。AM/POMO/DeepACO/CaR均为11400更新冷链适配权重；NDS为作者VRPTW100权重。在线60秒包含前向重构，加载单列；离线训练量各不相同。');
}
// 11. Comparator architecture.
{
 const s=add('对比方法｜不同搜索机制接入同一冷链任务','七项外部参比与六项内部方法共同组成完整 13 项阵容',[DIR+'/references.md',main]);
 drawComparators(s,ctx);
 note(s,refText);
 note(s,'ALNS框架软件：Wouda & Lan, JOSS 2023。NDS-Econ是本项目适配名，正式方法为NDS。四项构造式神经参比使用epoch50/11400更新的冷链权重。');
}
// 12. Matched neural attribution.
{
 const s=add('消融设计｜排序信息分叉，其余搜索条件对齐','以配对净效益差衡量神经信息增量，DIST 与 DIST_SLOT 另作物理参照',[main,DIR+'/references.md']);
 drawPairedAblation(s,ctx);
}
const methods=['ORDER_SPLIT','ORDER_SPLIT_D','HYBRID','HYBRID_D','ALNS','NDS-Econ','DIST','DIST_SLOT','VNS','DeepACO','CaR','POMO','AttentionModel'];
const values=[[989574.94,144963.45,173650.84],[989575.89,144934.10,173620.62],[989568.65,144867.41,173641.91],[989546.14,144851.86,173593.98],[989387.02,144882.10,173607.83],[989227.45,144876.36,173523.63],[989403.91,144464.68,173386.83],[989379.17,144580.18,173402.38],[988898.86,144142.34,173286.34],[987170.62,139486.94,169867.40],[987170.62,139208.97,169232.13],[987170.62,139085.42,169056.07],[987170.62,137715.88,166195.37]];
const ranks=[[2,1,1],[1,2,3],[3,5,2],[4,6,5],[6,3,4],[8,4,6],[5,8,8],[7,7,7],[9,9,9],[13,10,10],[13,11,11],[13,12,12],[13,13,13]];
// 13. Complete ranking heatmap.
{
 const s=add('主结果｜13 项方法在三来源的排名热力图','ORDER_SPLIT 三来源均进前三；丹麦同规则距离版略高',[main]);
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
 const s=add('分来源结果｜'+label,summary,[main]);
 const indices=[0,1,2,3,4,5,8];
 chart(s,indices.map(i=>methods[i]),[{name:'相对 ALNS 净效益差 U',values:indices.map(i=>Math.round((values[i][k]-values[4][k])*100)/100)}],70,112,780,461,{title:'相对同批 ALNS 的净效益差 / U',horizontal:true,format:'0.00',unit:200,colors:indices.map(i=>i===0?C.teal:i===1?C.orange:i===4?C.gray:C.blue)});
 stat(s,['2 / 13','1 / 13','1 / 13'][k],'完整阵容名次',900,135,270);
 table(s,[['热图对同规则距离','结果'],['平均增量 U',['−0.95','+29.35','+30.22'][k]],['改善几何',['3 / 5','6 / 10','4 / 5'][k]],['正向种子',['1 / 3','3 / 3','3 / 3'][k]]],870,350,320,219,[210,110],22);
 text(s,['5 个母实例补集，3 个种子；四项构造式神经参比均沿用共同初解。','10 个预定几何，3 个种子；另有低重叠补充复核。','12 个时窗实例对应 5 个客户几何，先组内平均。'][k],75,590,1120,32,22,C.gray);
}
// 17. Overlap.
{
 const s=add('稳健性｜低重叠 XTW 仍排名第一，热图增量缩小','低重叠十例改善 5/10 个几何，尚未达到严格多数门槛',[low]);
 chart(s,['原十例','原低重叠七例','新增三例','低重叠十例'],[{name:'热图 − 同规则距离',values:[29.35,31.04,-61.02,3.42]}],65,116,750,360,{title:'几何等权热图增量 / U',format:'0.00',colors:[C.blue,C.blue,C.orange,C.teal]});
 table(s,[['复核结果','低重叠十例'],['完整 13 项名次','1'],['相对 ALNS','+69.27 U'],['热图增量区间','[−38.76, +44.30]'],['正向种子','2 / 3']],865,139,330,310,[160,170],23);
 text(s,'原三例与历史共享 71–100 个客户位置；补充时保留七例、按官方顺序另取三例。\n新增 117 个终点全部独立复算，低重叠每例至多 8/100 个位置曾出现。',70,510,1120,73,25);
}
// 18. Seeds.
{
 const s=add('稳健性｜丹麦来源的热图收益随种子改变方向','均值与重复稳定性同时判定，三个固定搜索种子均保留',[main,low]);
 chart(s,['丹麦','XTW 主面板','GH'],[{name:'33001',values:[42.41,45.96,44.39],fill:C.blue},{name:'33002',values:[-8.31,33.49,19.74],fill:C.teal},{name:'33003',values:[-36.96,8.59,26.53],fill:C.orange}],80,116,1110,380,{title:'ORDER_SPLIT − 同规则距离 / U',legend:true,format:'0.00'});
 table(s,[['口径','三来源等权增量','95% 几何簇描述区间'],['原预留主面板','+19.54 U','[+5.12, +34.25] U'],['采用低重叠 XTW','+10.90 U','[−6.29, +28.06] U']],65,520,1140,85,[470,280,390],23);
 note(s,'区间固定搜索种子，按来源内几何整簇重采样，是面板波动描述，不等于训练随机性或总体泛化保证。');
}
// 19. Throughput.
{
 const s=add('消融｜单次重构更好，仍需覆盖神经前向成本','热图复用针对在线吞吐量，但净收益仍由同时间终点决定',[BASE+'/maskco_heatmap_calibration_20261119/DIAGNOSIS.md',total]);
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
 table(s,[['分项合计（原始精度）','丹麦','XTW','GH'],['净效益差 U','−0.95','+29.35','+30.22']],65,510,1140,88,[570,190,190,190],24);
 note(s,'分项显示值四舍五入后可能有0.01 U加和差，合计使用原始总净效益配对差。');
}
// 22. Neural attribution.
{
 const s=add('消融｜客户边对应关系含有可用信息','开发归因显示热图有信息，外部验证继续检验信息能否带来稳定净收益',[total,EXT+'/results/placebodev01/RESULTS.md']);
 chart(s,['C2','XTW','GH'],[{name:'真热图 − 分层置乱',values:[2.16,25.00,8.75],fill:C.teal},{name:'置乱 − 同规则距离',values:[17.09,6.92,10.03],fill:C.gray}],65,116,750,370,{title:'相同前向成本与距离分层下的归因 / U',legend:true,format:'0.00'});
 para(s,'控制内容','相同掩码、前向成本、插位规则及距离分层。',865,140,325);
 para(s,'比较内容','只打乱客户边与分数的对应关系，保留分数结构。',865,340,325);
 text(s,'这组 234 个终点来自旧开发面板，用于解释机制。\n预留三来源和低重叠复核单独承担确认角色。',70,530,1110,70,25);
}
// 23. Input distribution.
{
 const s=add('瓶颈｜高载重、密集客户下，局部排序空间缩小','输入分布同时改变，当前证据尚不能把收益差异归于单一物理因素',[EXT+'/来源输入对照.md',total]);
 chart(s,['VRPTWQ 训练','丹麦预留','XTW 预留','GH 预留'],[{name:'平均单客需求 / 容量',values:[8.0,30.9,4.9,5.7]}],65,116,680,340,{title:'平均单客需求占车容量 / %',format:'0.0',colors:[C.blue,C.orange,C.blue,C.blue]});
 stat(s,'0.078 U','丹麦单客短名单平均剩余空间',810,145,385,C.orange);
 text(s,'六个额外物理插位：0.996 U\n全部剩余插位：1.074 U',830,325,355,80,25);
 table(s,[['已知联合改进','需要同步移动的客户','原随机掩码'],['三个丹麦强终态改进','9、6、10 客','均遗漏必要变动集合']],65,505,1140,95,[350,430,360],24);
}
// 24. Latest work.
{
 const s=add('诊断热力图｜局部改善尚未形成跨来源一致收益','11 月 20 日四项诊断均完成，下一步仍须取得完整计时开发资格',[EXT+'/results/selectprobe01/RESULTS.md',EXT+'/results/remaining_edges01/RESULTS.md',EXT+'/results/global_split01/RESULTS.md',EXT+'/results/contextprobe01/RESULTS.md']);
 drawDiagnostics(s,ctx);
 note(s,'独立复算车队数分别为1620/540/540/1620。实际20客掩码相对额外遮蔽20客变化为丹麦+2.26、XTW−0.54、GH−0.71 U。');
}
// 25. Gap.
{
 const s=add('当前差距｜均值、种子稳定性与改善覆盖面','当前缺口集中于丹麦热图收益，以及低重叠 XTW 的改善几何数',[main,low,EXT+'/future_validation/comparison_design.json']);
 drawGaps(s,ctx);
}
// 26. Research plan.
{
 const s=add('后续流程｜联合改动机制、完整开发与锁版确认','先形成一个统一候选，再按完成条件进入新样本确认',[total,EXT+'/future_validation/comparison_design.json']);
 drawPlan(s,ctx);
 note(s,'计划是基于当前瓶颈的后续建议。新训练、新数值批次需另行登记预算与停止条件。当前四项诊断尚未晋级完整计时开发。');
}
// 27. Future validation.
{
 const s=add('下一批验证｜32 例输入已准入，求解仍为 0','只有统一候选完成开发并锁定后，才开启 1,248 个新终点',[EXT+'/下一次验证样本.md',EXT+'/future_validation/comparison_design.json']);
 drawFuture(s,ctx);
 note(s,'32案例/25评价组；种子56101/56102/56103，60秒每格，74880单核秒。荷比日期来自同一物流商，日期组不自动代表独立客户群，另列两国均值。每来源须超过同规则距离、DIST、DIST_SLOT，严格多数几何和至少2/3种子增量为正，且完整13法前三。');
}
// 28. Limitations.
{
 const s=add('证据范围｜当前结论适用于哪些条件','整体方法的条件性优势成立，神经增量与更广泛泛化仍需确认',[main,low,EXT+'/来源输入对照.md']);
 table(s,[['范围','已具备的证据','尚待确认'],['在线比较','共同初解、同一物理核、60 秒\n逐路线独立审计','不同时间预算和更多设备上的表现'],['学习贡献','同规则距离、置乱、版本配对\n部分来源为正','各来源均稳定正收益及训练重复'],['数据角色','公开原件固定映射、几何聚合\nXTW 低重叠补充','更多业务背景和真实冷链部署'],['任务身份','统一容量、品质、里程与制冷模型','原作者取送、跨仓、动态任务完整复现'],['训练比较','权重来源与更新数明确记录','相同离线训练预算的比较']],65,116,1140,410,[215,470,455],24);
 text(s,'丹麦原数据的取送与跨仓流程另有约束。本报告比较统一冷链配送投影。',70,560,1120,40,24,C.gray);
}
// 29. Final conclusion.
{
 const s=add('阶段结论｜完整方法已有竞争力，神经贡献仍是重点','后续目标：稳定超过同规则距离，并在新面板保留当前整体优势',[main,low,total]);
 stat(s,'2 / 1 / 1','主面板完整 13 项名次',65,119,350,C.blue);
 stat(s,'+187.92 / +81.35 / +43.01','相对同批 ALNS，单位 U',457,133,740,C.teal);
 table(s,[['当前进展','核心瓶颈','下一项里程碑'],['1,053 主验证与 117 补充终点\n均完成独立复算','丹麦均值 −0.95 U\n低重叠 XTW 仅 5/10 改善','统一候选通过完整开发'],['经济重构与分车具备整体收益','神经信息与联合车队收益\n尚未稳定对应','冻结实现、参数和统计口径'],['32 例下一批输入已准入','单一训练检查点的证据范围','开启 1,248 项新样本确认']],65,338,1140,248,[380,380,380],24);
}

// Appendix: full reported values.
{
 const s=add('附录｜完整 13 项净效益与名次','U 越高越好；同分采用并列末位，各来源内部比较',[main]);
 table(s,[['方法','丹麦补集 / U（名次）','XTW / U（名次）','GH800 / U（名次）'],...methods.map((m,i)=>[m,...values[i].map((v,k)=>v.toLocaleString('en-US',{minimumFractionDigits:2,maximumFractionDigits:2})+'（'+ranks[i][k]+'）')])],65,108,1140,490,[280,300,280,280],21,[1]);
}

// 30. Method references.
{
 const s=add('参考文献｜基础模型与对比方法','会议与期刊分别标注；本项目适配版本保留原方法来源',[DIR+'/references.md']);
 table(s,[['编号 / 方法','作者与正式题名','发表载体'],['[1] MaskCO','Chen, Li & Yan. MaskCO: Masked Generation Drives Effective\nRepresentation Learning and Exploiting for Combinatorial Optimization','ICLR，2026（会议）'],['[2] ALNS','Ropke & Pisinger. An Adaptive Large Neighborhood Search\nHeuristic for the Pickup and Delivery Problem with Time Windows','Transportation Science，2006'],['[3] VNS','Mladenović & Hansen. Variable neighborhood search','Computers & Operations Research，1997'],['[4] NDS','Hottung et al. Neural Deconstruction Search for Vehicle Routing Problems','TMLR，2025'],['[5] AttentionModel','Kool et al. Attention, Learn to Solve Routing Problems!','ICLR，2019（会议）'],['[6] POMO','Kwon et al. POMO: Policy Optimization with Multiple Optima\nfor Reinforcement Learning','NeurIPS，2020（会议）'],['[7] DeepACO','Ye et al. DeepACO: Neural-enhanced Ant Systems\nfor Combinatorial Optimization','NeurIPS，2023（会议）'],['[8] CaR','Bi et al. Towards Efficient Constraint Handling in\nNeural Solvers for Routing Problems','ICLR，2026（会议）']],65,109,1140,490,[180,650,310],19);
 note(s,refText);
}
// 31. Dataset and split references.
{
 const s=add('参考文献｜数据来源与经济分车依据','具体来源链接与本地报告位置见各页备注',[DIR+'/references.md']);
 table(s,[['主题','文献 / 数据条目','发表载体与年份'],['Split','Beasley. Route First—Cluster Second Methods for Vehicle Routing','Omega，1983'],['Split 算法','Vidal. Technical note: Split algorithm in O(n)\nfor the capacitated vehicle routing problem','Computers & Operations Research，2016'],['VRPTWQ','Hülagü et al. An Exact Algorithm for the Vehicle Routing\nProblem with Time Windows and Perishable Products','Transportation Science，2026'],['XTW','Uchoa et al. Generation of the XTW and XLTW Instances','CVRPLIB 技术说明，2026'],['GH','Homberger & Gehring. Two Evolutionary Metaheuristics…\nA two-phase hybrid metaheuristic…','INFOR，1999；EJOR，2005'],['丹麦易腐品','Nisyrios. Dynamic PDPCDPG with Rolling-Horizon，V2\nWen et al. Vehicle Routing with Cross-Docking','Mendeley Data，2026\nJORS，2009（底座）'],['荷比订单','Bazelmans et al. The Vehicle Routing Problem with\nPickups, Deliveries, and Scheduled Linehauls','EJOR，2026\n2025 年提前在线'],['ALNS 软件','Wouda & Lan. ALNS: a Python implementation…','JOSS，2023']],65,109,1140,490,[180,650,310],20);
 note(s,refText);
}

await fs.mkdir(DIR+'/build/render_visual',{recursive:true});
await fs.writeFile(DIR+'/build/slide_manifest_visual.json',JSON.stringify({slideList,chartOwners:[...new Set(chartOwners)],tableOwners:[...new Set(tableOwners)]},null,2));
await (await PresentationFile.exportPptx(P)).save(DIR+'/build/candidate_visual.pptx');
console.log('exported',P.slides.items.length);
for(let i=0;i<P.slides.items.length;i++){
 const stem='slide-'+String(i+1).padStart(2,'0');
 const b=await P.export({slide:P.slides.getItem(i),format:'png',scale:1});
 await fs.writeFile(DIR+'/build/render_visual/'+stem+'.png',new Uint8Array(await b.arrayBuffer()));
 if(i%5===0)console.log('rendered',i+1);
}
console.log('finished');
