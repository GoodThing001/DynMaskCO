import fs from 'node:fs/promises';
import path from 'node:path';
import {drawFramework,drawHybridReconstruction,drawSplitSearch} from './academic_frameworks.mjs';
import {drawTask,drawObjective,drawModel,drawSplit,drawDataFlow,drawDataSelection,drawProtocol,drawComparators,drawStoredHeatmap} from './academic_details.mjs';

import {drawHeatmapUse,drawSplitUse,drawPaperConclusion} from './paper_visuals.mjs';
import {drawRankHeatmap,drawRouteCase,drawPairedAblation} from './academic_results.mjs';
import {FileBlob, PresentationFile} from 'file:///C:/Program%20Files/WindowsApps/OpenAI.CodexPrimaryRuntime.v26-1119-907-0_26.1119.907.0_x64__3k8sg7r9htsxt/dependencies/node/node_modules/@oai/artifact-tool/dist/artifact_tool.mjs';

const ROOT='D:/PyCharm_/MASKCO-Main';
const BASE=ROOT+'/research/paper_preparation_20261023/bottleneck_plan';
const DIR=BASE+'/presentation_20261120';
const EXT=BASE+'/maskco_perishable_external_20261119';
const REF='C:/Users/mmc/OneDrive/桌面/FAD_FMN/汇报/汇报模板.pptx';
const P=await PresentationFile.importPptx(await FileBlob.load(REF));
P.slides.delete([0,1,2]);
const C={navy:'#18334B',blue:'#0072B2',cyan:'#56B4E9',teal:'#009E73',orange:'#D55E00',red:'#B24A4A',ink:'#202C34',gray:'#64727C',light:'#F5F7F8',pale:'#EBF3F7',line:'#DCE3E8',white:'#FFFFFF'};
const FONT='华文楷体', NUM='Times New Roman';
const chartOwners=[],tableOwners=[],slideList=[];
const main=EXT+'/reserved_validation/RESULTS.md';
const low=EXT+'/xtw_low_overlap/RESULTS.md';
const total=EXT+'/总报告.md';
const refText=await fs.readFile(DIR+'/references_academic.md','utf8');
function shape(s,x,y,w,h,fill,line='none',geom='rect'){return s.shapes.add({geometry:geom,position:{left:x,top:y,width:w,height:h},fill,line:{fill:line,width:line==='none'?0:1}});}
function text(s,str,x,y,w,h,size=24,color=C.ink,bold=false,align='left',family=FONT){
 const a=shape(s,x,y,w,h,'none');a.text=str;a.text.insets=0;
 a.text.style={typeface:family,fontSize:size,color,bold,alignment:align,verticalAlignment:'middle',wrap:'square'};return a;
}
function add(title,conclusion='',sources=[],small=''){
 const s=P.slides.add(); s.background.fill=C.white;
 shape(s,58,37,4,42,C.blue);
 text(s,title.replace(/^[^｜]+｜/,''),77,32,1123,53,31,C.navy,true);
 shape(s,65,89,1140,1,C.line);
 const n=P.slides.items.length;
 if(conclusion){shape(s,65,636,1140,1,C.line);text(s,conclusion,68,647,1132,37,21,C.navy,false);}
 if(small)text(s,small,65,607,1140,28,16,C.gray);
 text(s,'MASKCO · STATIC COLD-CHAIN ROUTING',65,694,650,16,11,C.gray,false,'left',NUM);
 text(s,String(n).padStart(2,'0'),1160,691,45,23,13,C.gray,false,'right',NUM);
 s.speakerNotes.text=sources.map(x=>'来源：'+x).join('\n');
 slideList.push({number:n,title,sources});return s;
}
function note(s,txt){s.speakerNotes.append('\n'+txt);}
function table(s,rows,x=65,y=112,w=1140,h=390,widths=null,size=23,highlight=[]){
 const compact=h/rows.length<42 || size<=20;
 const t=s.tables.add({rows:rows.length,columns:rows[0].length,left:x,top:y,width:w,height:h,values:rows,columnWidths:widths??undefined});
 t.borders.assign({fill:C.white,width:0,style:'solid'});
 shape(s,x,y,w,1.5,C.navy);shape(s,x,y+h/rows.length,w,1,C.navy);shape(s,x,y+h,w,1.5,C.navy);
 t.cells.block({row:0,column:0,rowCount:rows.length,columnCount:rows[0].length}).assign({textStyle:{typeface:FONT,fontSize:size,color:C.ink},margins:{left:10,right:10,top:compact?2:5,bottom:compact?2:5},anchor:'center'});
 for(let r=0;r<rows.length;r++){
  t.rows[r].height=h/rows.length;
  for(let c=0;c<rows[0].length;c++){
   const cell=t.getCell(r,c);cell.fill=highlight.includes(r)?C.pale:C.white;
   cell.text.style={typeface:FONT,fontSize:size,color:r===0?C.navy:C.ink,bold:r===0||highlight.includes(r),alignment:c===0?'left':'center',verticalAlignment:'middle',...(compact?{lineSpacing:1}: {})};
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


import {drawRecentDelta,drawRecentCI,drawCostProtocol,drawExtendedRank} from './recent5_visuals.mjs';
await fs.mkdir(DIR+'/build/recent5_preview',{recursive:true});
for(const [i,fn] of [drawRecentDelta,drawRecentCI,drawCostProtocol,drawExtendedRank].entries()){
 const sl=add(['近期五法配对结果','几何区间','计算预算口径','十八法分批汇总'][i]);fn(sl,ctx);
 const blob=await P.export({slide:sl,format:'png',scale:1});
 await fs.writeFile(DIR+'/build/recent5_preview/'+(i+1)+'.png',new Uint8Array(await blob.arrayBuffer()));
}
