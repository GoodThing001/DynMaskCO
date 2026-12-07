function blend(a,b,t){
 const aa=a.replace('#','').match(/../g).map(v=>parseInt(v,16));
 const bb=b.replace('#','').match(/../g).map(v=>parseInt(v,16));
 const q=Math.max(0,Math.min(1,t));
 return '#'+aa.map((v,i)=>Math.round(v+(bb[i]-v)*q).toString(16).padStart(2,'0')).join('');
}

function kit(s,c){
 const {text,shape,C,FONT,NUM}=c;
 const t=(v,x,y,w,h=30,z=22,col=C.ink,bold=false,align='left',font=FONT)=>text(s,v,x,y,w,h,z,col,bold,align,font);
 const box=(x,y,w,h,fill=C.white,stroke='none',geometry='rect')=>shape(s,x,y,w,h,fill,stroke,geometry);
 const line=(x1,y1,x2,y2,color=C.line,width=1,arrow=false)=>{
  const a=box(x1,y1,.1,.1,'none'),b=box(x2,y2,.1,.1,'none');
  return s.shapes.connect(a,b,{kind:'straight',line:{fill:color,width,style:'solid'},...(arrow?{tail:{type:'triangle',width:'sm',length:'sm'}}:{})});
 };
 return {t,box,line,C,FONT,NUM};
}

export function drawRankHeatmap(s,c,methods,ranks){
 const {t,box,line,C,NUM}=kit(s,c);
 const left=370,top=164,cw=205,rh=29.5,n=methods.length;
 const rankColor=r=>blend('#F2F6F8',C.blue,(n-r)/(n-1));
 t('来源内净效益排序',75,110,620,34,25,C.ink,true);
 t('名次越小越优',1008,110,195,34,20,C.gray,false,'right');
 ['丹麦','XTW','GH'].forEach((v,j)=>t(v,left+j*cw,129,cw,32,23,C.ink,true,'center'));
 line(75,162,985,162,C.ink,1.1);
 methods.forEach((method,i)=>{
  const y=top+i*rh;
  const main=method==='ORDER_SPLIT';
  t(method,80,y,280,rh,21,main?C.blue:C.ink,main,'left',NUM);
  ranks[i].forEach((rank,j)=>{
   const cell=box(left+j*cw,y,cw-1,rh-1,rankColor(rank));
   cell.name=`${method}; ${['Denmark','XTW','GH'][j]}; rank ${rank}`;
   t(String(rank),left+j*cw,y,cw-1,rh-1,22,rank<=3?C.white:C.ink,rank<=3,'center',NUM);
  });
 });
 line(75,top+n*rh,985,top+n*rh,C.ink,1.1);
 const scaleX=1084,scaleY=178,scaleW=22,scaleH=338;
 for(let i=0;i<n;i++)box(scaleX,scaleY+i*scaleH/n,scaleW,scaleH/n+.1,rankColor(i+1));
 [1,4,7,10,n].forEach(rank=>{
  const y=scaleY+(rank-.5)*scaleH/n;
  line(scaleX+scaleW,y,scaleX+scaleW+7,y,C.gray,.8);
  t(String(rank),scaleX+scaleW+13,y-13,55,26,19,C.gray,false,'left',NUM);
 });
 t('名次',1052,141,120,27,20,C.gray,false,'center');
 t('共同色标',1028,529,160,29,19,C.gray,false,'center');
 t('各来源内独立排序；同分采用并列末位。',80,574,690,30,21,C.gray);
 t('13 方法 × 3 来源',840,574,360,30,21,C.gray,false,'right');
}

function routeAxes(nodes){
 const coords=nodes.flatMap(n=>[n[1],n[2]]);
 const rawMin=Math.min(...coords),rawMax=Math.max(...coords);
 const span=rawMax-rawMin;
 const decade=10**Math.floor(Math.log10(span));
 const step=decade/10;
 const min=Math.floor((rawMin-.04*span)/step)*step;
 const max=Math.ceil((rawMax+.04*span)/step)*step;
 const target=(max-min)/4;
 const power=10**Math.floor(Math.log10(target));
 const majorUnit=[1,2,2.5,5,10].map(v=>v*power).find(v=>v>=target);
 return {min,max,majorUnit};
}

export function drawRouteCase(s,c,data){
 const {t,box,C,NUM}=kit(s,c);
 const nodes=new Map(data.nodes.map(n=>[n[0],n]));
 const depot=nodes.get(0);
 const axes=routeAxes(data.nodes);
 const routeColors=['#1B65A0','#B65748','#D28C53','#5A626B','#80AAC9','#8B879D','#B8C3CB'];
 const keys=['ORDER_SPLIT_D','ORDER_SPLIT'];
 const chartLeft=[99,719],chartTop=170,chartWidth=432,chartHeight=421;
 keys.forEach((key,k)=>{
  const arm=data.arms[key];
  const panelX=75+k*620;
  t(`(${k===0?'a':'b'}) ${key}`,panelX,108,510,32,25,C.ink,true,'left',NUM);
  t(`${arm.routes.length} 辆车`,panelX,137,130,27,21,C.gray);
  t('U = '+arm.U.toFixed(2),panelX+260,137,245,27,21,k===0?C.ink:C.blue,true,'right',NUM);
  const series=arm.routes.map((route,i)=>{
   const ids=[depot[0],...route,depot[0]],color=routeColors[i%routeColors.length];
   return {name:'车辆 '+(i+1),xValues:ids.map(id=>Number(nodes.get(id)[1].toFixed(6))),values:ids.map(id=>Number(nodes.get(id)[2].toFixed(6))),line:{fill:color,width:1.4,style:'solid'},marker:{symbol:'circle',size:3,fill:color,line:{fill:color,width:.3,style:'solid'}}};
  });
  series.push({name:'仓库',xValues:[depot[1]],values:[depot[2]],line:{fill:'none',width:0,style:'solid'},marker:{symbol:'diamond',size:9,fill:C.ink,line:{fill:C.white,width:.7,style:'solid'}}});
  const axis={...axes,visible:true,numberFormatCode:'0',tickLabelPosition:'low',textStyle:{typeface:NUM,fontSize:16,fill:C.gray},line:{fill:'#7E858C',width:.7,style:'solid'},majorGridlines:{fill:'#E4E7EB',width:.6,style:'solid'}};
  const chart=s.charts.add('scatter',{position:{left:chartLeft[k],top:chartTop,width:chartWidth,height:chartHeight},series,scatterOptions:{style:'lineWithMarkers'},hasLegend:false,xAxis:{...axis},yAxis:{...axis},chartFill:C.white,plotAreaFill:C.white,chartLine:{fill:'none',width:0,style:'solid'},plotAreaLine:{fill:'#AAB0B7',width:.7,style:'solid'}});
  chart.name=`${key}; ${data.case}; seed ${data.seed}; equal coordinate limits`;
  t('y/km',panelX,198,50,24,17,C.gray,false,'left',NUM);
  t('x/km',chartLeft[k]+435,551,50,24,17,C.gray,false,'left',NUM);
 });
 const delta=data.arms.ORDER_SPLIT.U-data.arms.ORDER_SPLIT_D.U;
 box(78,594,10,10,C.ink,'none','diamond');
 t('仓库',96,585,70,24,18,C.gray);
 t(`${data.case}  ·  seed ${data.seed}  ·  ${data.budget_seconds} s`,190,585,415,24,18,C.gray,false,'left',NUM);
 t('颜色区分车辆',625,585,260,24,18,C.gray);
 t(`ΔU = ${delta>=0?'+':''}${delta.toFixed(2)} U`,950,585,250,24,21,C.blue,true,'right',NUM);
}

function scoreMatrix(s,c,x,y,symbol,color){
 const {t,box,C,NUM}=kit(s,c),cell=36;
 const idx=['i','j','k'];
 idx.forEach((v,j)=>t(v,x+j*cell,y-28,cell,25,18,C.gray,false,'center',NUM));
 idx.forEach((v,i)=>{
  t(v,x-30,y+i*cell,24,cell,18,C.gray,false,'center',NUM);
  idx.forEach((w,j)=>{
   box(x+j*cell,y+i*cell,cell-1,cell-1,i===j?'#F0F1F2':blend(C.white,color,.12));
   const suffix={ij:'ᵢⱼ',ik:'ᵢₖ',ji:'ⱼᵢ',jk:'ⱼₖ',ki:'ₖᵢ',kj:'ₖⱼ'}[v+w];
   t(i===j?'—':symbol+suffix,x+j*cell,y+i*cell,cell-1,cell-1,18,i===j?C.gray:color,false,'center',NUM);
  });
 });
}

export function drawPairedAblation(s,c){
 const {t,line,C,NUM}=kit(s,c);
 const lefts=[75,695],colors=[C.blue,'#697988'];
 t('同一案例、初解、掩码、随机种子与物理 CPU 核',75,109,1125,34,24,C.ink,true,'center');
 lefts.forEach((x,k)=>{
  const color=colors[k];
  t(k===0?'(a) MASKCO 排序信息':'(b) 物理距离排序信息',x,165,510,35,24,color,true);
  scoreMatrix(s,c,x+50,245,k===0?'h':'d',color);
  line(x+186,298,x+250,298,color,1.5,true);
  t(k===0?'原始 / 校准边分数':'客户间物理距离',x+271,233,238,31,23,C.ink,true);
  t(k===0?'优先考察高分候选':'优先考察近邻候选',x+271,274,238,31,22,C.gray);
  t(k===0?'πₕ = argsort(−h)':'πᴅ = argsort(d)',x+257,316,253,34,23,color,false,'left',NUM);
  t('排序分数矩阵示意',x+12,365,210,29,18,C.gray,false,'center');
 });
 line(635,170,635,393,C.line,.8);
 line(75,417,1200,417,C.ink,1);
 t('两条分支分别执行相同后续流程',75,431,1125,31,23,C.ink,true,'center');
 const xs=[80,377,674,971];
 const steps=[['候选与保护','相同候选规模、插位规则'],['经济重构','相同可行性与净效益规则'],['顺序分车','相同可行段与动态规划'],['终点评价','同核 60 秒，独立重放']];
 steps.forEach(([title,detail],j)=>{
  t(title,xs[j],477,225,32,23,C.ink,true,'center');
  t(detail,xs[j]-5,515,235,30,19,C.gray,false,'center');
  if(j<3)line(xs[j]+232,493,xs[j]+281,493,C.gray,1.2,true);
 });
 line(75,565,1200,565,C.line,.9);
 t('ORDER_SPLIT  ↔  ORDER_SPLIT_D',80,578,680,29,23,C.ink,false,'left',NUM);
 t('ΔU = Uₕ − Uᴅ',800,575,395,32,26,C.blue,true,'right',NUM);
}
