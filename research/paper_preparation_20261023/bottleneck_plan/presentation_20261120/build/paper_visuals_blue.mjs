export function drawHeatmapUse(s,c,data){
 const {text,C,FONT,NUM}=c;
 s.charts.add('bar',{
  position:{left:70,top:124,width:820,height:425},
  categories:[...data.chart.categories].reverse(),
  series:data.chart.series.map((v,i)=>({name:v.name,values:[...v.values].reverse().map(x=>Number(x.toFixed(6))),fill:['#7A8D99',C.blue,'#234F78'][i]})),
  title:'普通重插中被选中的排序类型 / %',titleTextStyle:{typeface:FONT,fontSize:28,bold:true},
  hasLegend:true,legend:{position:'bottom',textStyle:{typeface:FONT,fontSize:23}},
  barOptions:{direction:'bar',grouping:'stacked',gapWidth:90,overlap:100},
  xAxis:{textStyle:{typeface:FONT,fontSize:25},tickLabelPosition:'low'},
  yAxis:{min:0,max:100,majorUnit:20,numberFormatCode:'0',textStyle:{typeface:NUM,fontSize:20},majorGridlines:{fill:'#E6EBEE',width:.5}},
  dataLabels:{showValue:true,position:'center',numberFormatCode:'0.0',textStyle:{typeface:NUM,fontSize:24,fill:C.white,bold:true}},
  chartFill:C.white,plotAreaFill:C.white,
 });
 text(s,'热图合计',925,150,260,45,29,C.blue,true,'center');
 data.chart.heatmap_total_labels.forEach((v,i)=>{
  text(s,v,925,222+i*83,260,51,40,C.blue,true,'center',NUM);
  text(s,['丹麦','XTW','GH'][i],925,267+i*83,260,30,23,C.gray,false,'center');
 });
 text(s,'按完成试选的重构时段统计，含既定轮换处理的平局；显示值经过四舍五入。',75,580,1120,38,23,C.gray);
}

export function drawSplitUse(s,c){
 const {chart,text,table,C}=c;
 chart(s,['丹麦','XTW','GH'],[
  {name:'MASKCO 排序',values:[2.40,2.70,3.27],fill:C.blue},
  {name:'同规则距离排序',values:[1.67,2.83,3.42],fill:'#A6B3BC'}
 ],70,112,1120,360,{title:'每次 60 秒搜索中，分车直接刷新纪录的平均次数',legend:true,format:'0.00',max:4,unit:1});
 table(s,[['MASKCO 分车记录','丹麦','XTW','GH'],['每次求解分车组数','13.0','12.4','13.0'],['至少一次刷新纪录','100%','100%','100%']],70,512,1130,104,[440,230,230,230],23);
}

export function drawPaperConclusion(s,c){
 const {shape,text,C,NUM}=c;
 const xs=[80,480,880];
 [['1,053','主验证终点'],['18 / 20','超过 ALNS 的几何'],['2 / 1 / 1','三来源完整 13 法名次']].forEach(([v,l],i)=>{
  text(s,v,xs[i],120,320,74,48,C.blue,true,'center',NUM);
  text(s,l,xs[i]-20,200,360,42,26,C.ink,false,'center');
 });
 const rows=[
  ['方法','MASKCO 反复读取残缺路线，参与普通重插与跨车访问顺序选择。'],
  ['目标','品质折算价值减里程与制冷费用，经济分车与严格可行性评价统一。'],
  ['结果','同核 60 秒下三来源均进入前三，低重叠 XTW 复核仍为第 1。'],
  ['解释','完整方法具备竞争力；热图独立增量随来源变化。'],
 ];
 rows.forEach(([l,v],i)=>{
  shape(s,80,289+i*77,1115,1.2,C.line);
  text(s,l,90,300+i*77,130,50,29,i===3?'#6389AD':C.blue,true);
  text(s,v,240,300+i*77,945,50,26,C.ink);
 });
}
