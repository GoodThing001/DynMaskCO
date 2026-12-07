import {addEvidenceSlides} from './updated_content.mjs';
import fs from 'node:fs/promises';
import {drawTaskObjective,drawReconstructionCombined,drawRecentEffects,drawComponentEffects} from '../../presentation_20261120/build/compact_visuals.mjs';
import {drawSyncComparison,drawSyncAblation,drawProcessTime,drawCompactConclusion} from '../../presentation_20261120/build/compact_sync_visuals.mjs';
import {drawRecentDelta,drawRecentCI,drawCostProtocol,drawExtendedRank} from '../../presentation_20261120/build/recent5_visuals.mjs';
import path from 'node:path';
import {drawFramework,drawHybridReconstruction,drawSplitSearch} from '../../presentation_20261120/build/academic_frameworks_compact.mjs';
import {drawTask,drawObjective,drawModel,drawSplit,drawDataFlow,drawDataSelection,drawProtocol,drawComparators,drawStoredHeatmap} from '../../presentation_20261120/build/academic_details_compact.mjs';

import {drawHeatmapUse,drawSplitUse,drawPaperConclusion} from '../../presentation_20261120/build/paper_visuals_blue.mjs';
import {drawRankHeatmap,drawRouteCase,drawPairedAblation} from '../../presentation_20261120/build/academic_results_compact.mjs';
import {FileBlob, PresentationFile} from 'file:///C:/Program%20Files/WindowsApps/OpenAI.CodexPrimaryRuntime.v26-1119-907-0_26.1119.907.0_x64__3k8sg7r9htsxt/dependencies/node/node_modules/@oai/artifact-tool/dist/artifact_tool.mjs';

const ROOT='D:/PyCharm_/MASKCO-Main';
const BASE=ROOT+'/research/paper_preparation_20261023/bottleneck_plan';
const DIR=BASE+'/presentation_20261120';
const NEXT=BASE+'/presentation_20261121';
const E=JSON.parse(await fs.readFile(NEXT+'/build/latest_evidence.json','utf8'));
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
 text(a,'模型设计与统一前瞻实验',150,432,980,48,32,C.navy,false,'center');
 text(a,'2026年11月21日',150,530,980,42,27,C.navy,false,'center');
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


await addEvidenceSlides({...ctx,add,note,stat,chartOwners,tableOwners,P},E);
if(P.slides.items.length!==20)throw new Error('Expected 20 slides, got '+P.slides.items.length);
const script=await fs.readFile(BASE+'/model_documentation_20261121/build/presentation_script.md','utf8');
const speeches=[...script.matchAll(/^## 第 (\d+) 页[^\n]*\n([\s\S]*?)(?=^## |$(?![\s\S]))/gm)];
if(speeches.length!==20)throw new Error('Expected 20 corresponding speech sections');
for(const m of speeches)P.slides.getItem(Number(m[1])-1).speakerNotes.append('\n\n'+m[2].replaceAll('**','').trim());
await fs.writeFile(NEXT+'/build/slide_manifest.json',JSON.stringify({slideList,chartOwners:[...new Set(chartOwners)],tableOwners:[...new Set(tableOwners)]},null,2));
await (await PresentationFile.exportPptx(P)).save(NEXT+'/build/candidate.pptx');
console.log('Exported',P.slides.items.length);
