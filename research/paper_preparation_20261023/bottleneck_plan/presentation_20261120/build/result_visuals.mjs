function mix(a,b,t){
 const ar=a.replace('#','').match(/../g).map(x=>parseInt(x,16));
 const br=b.replace('#','').match(/../g).map(x=>parseInt(x,16));
 return '#'+ar.map((x,i)=>Math.round(x+(br[i]-x)*Math.max(0,Math.min(1,t))).toString(16).padStart(2,'0')).join('');
}
function line(s,x1,y1,x2,y2,c,width=2){
 return s.shapes.add({geometry:'line',position:{left:Math.min(x1,x2),top:Math.min(y1,y2),width:Math.max(.1,Math.abs(x2-x1)),height:Math.max(.1,Math.abs(y2-y1)),verticalFlip:y2<y1},fill:'none',line:{fill:c,width}});
}
export function drawRankHeatmap(s,c,methods,ranks){
 const {text,shape,C,NUM}=c;
 const x=370,y=155,w=195,h=32;
 text(s,'完整 13 项排名',65,105,315,37,27,C.blue,true);
 ['丹麦','XTW','GH'].forEach((v,k)=>text(s,v,x+k*w,y-45,w-8,33,27,C.ink,true,'center'));
 methods.forEach((m,i)=>{
  text(s,m,70,y+i*h,285,h,21,i===0?C.blue:C.ink,i===0,'left',NUM);
  ranks[i].forEach((rank,k)=>{
   const fill=mix('#EAF3F8','#007DB7',(13-rank)/12);
   shape(s,x+k*w,y+i*h,w-8,h-3,fill);
   text(s,String(rank),x+k*w,y+i*h,w-8,h-3,23,rank<=6?C.white:C.ink,rank<=3,'center',NUM);
  });
 });
 text(s,'名次',995,133,160,34,23,C.ink,true,'center');
 [1,3,5,7,9,11,13].forEach((r,i)=>{
  shape(s,1005,177+i*43,58,30,mix('#EAF3F8','#007DB7',(13-r)/12));
  text(s,String(r),1080,175+i*43,70,33,22,C.ink,false,'left',NUM);
 });
 text(s,'深色靠前',986,490,190,34,23,C.blue,true,'center');
 text(s,'各来源内部排序\n同分并列末位',966,534,235,65,21,C.gray,false,'center');
 text(s,'绝对净效益及完整数值见附录；同规则距离版为 ORDER_SPLIT_D。',70,593,1120,29,21,C.gray);
}
export function drawDiagnostics(s,c){
 const {text,shape,C,NUM}=c;
 const names=['二次遮蔽选客','保留剩余可行邻边','全车队重排分车','实际 20 客掩码对齐'];
 const vals=[[-1.80,-3.96,2.55],[0,1.98,0],[10.42,-22.05,7.59],[-15.31,66.31,48.67]];
 const x=425,y=178,w=215,h=77;
 text(s,'热图减同规则距离 / U',425,108,700,40,28,C.blue,true,'center');
 ['丹麦','XTW','GH'].forEach((v,k)=>text(s,v,x+k*w,144,w-8,31,25,C.ink,true,'center'));
 names.forEach((n,i)=>{
  text(s,n,75,y+i*h,335,h-9,26,C.ink,i===3);
  vals[i].forEach((v,k)=>{
   const fill=v>=0?mix('#F3F6F7','#007DB7',v/70):mix('#F3F6F7','#D86600',-v/70);
   shape(s,x+k*w,y+i*h,w-8,h-9,fill);
   text(s,(v>0?'+':'')+v.toFixed(2),x+k*w,y+i*h,w-8,h-9,34,Math.abs(v)>25?C.white:C.ink,true,'center',NUM);
  });
 });
 const ly=520,lx=450,lw=540;
 for(let i=0;i<60;i++){
  const v=-70+i*140/59;
  shape(s,lx+i*lw/60,ly,lw/60+0.2,16,v>=0?mix('#F3F6F7','#007DB7',v/70):mix('#F3F6F7','#D86600',-v/70));
 }
 text(s,'−70',lx-20,540,90,30,20,C.gray,false,'left',NUM);
 text(s,'0',lx+lw/2-30,540,60,30,20,C.gray,false,'center',NUM);
 text(s,'+70 U',lx+lw-60,540,110,30,20,C.gray,false,'right',NUM);
 text(s,'四项固定工作量诊断；每项保留自己的配对条件，均尚未晋级完整计时开发。',70,590,1120,32,22,C.gray);
}
export function drawGaps(s,c){
 const {text,shape,C,NUM}=c;
 text(s,'丹麦平均增量',75,108,300,42,29,C.blue,true);
 const x=430,w=600,zero=x+w*.5,cy=191;
 line(s,x,cy,x+w,cy,C.line,5);
 line(s,zero,cy-28,zero,cy+28,C.ink,2);
 const current=zero+(-.952049/1.5)*w/2;
 shape(s,current-9,cy-9,18,18,C.orange,'none','ellipse');
 text(s,'−0.952049 U',current-110,cy-65,220,35,27,C.orange,true,'center',NUM);
 text(s,'0 U 门槛',zero-75,cy+33,150,32,23,C.ink,false,'center');
 text(s,'需增加超过 0.952050 U',75,171,315,85,25,C.ink);
 text(s,'丹麦正向种子',75,300,315,42,29,C.blue,true);
 for(let i=0;i<3;i++){
  shape(s,470+i*155,300,62,62,i<1?C.blue:C.light,i===1?C.orange:C.line,'ellipse');
  text(s,String(i+1),470+i*155,300,62,62,25,i<1?C.white:C.gray,true,'center',NUM);
 }
 text(s,'1 / 3 → 至少 2 / 3',75,355,320,38,26,C.ink);
 text(s,'还需 1 个正向种子',930,311,270,65,26,C.orange,true);
 text(s,'低重叠 XTW 几何',75,447,335,42,29,C.blue,true);
 for(let i=0;i<10;i++)shape(s,430+i*58,455,48,48,i<5?C.blue:C.light,i===5?C.orange:C.line);
 text(s,'5 / 10 → 至少 6 / 10',75,500,330,38,26,C.ink);
 text(s,'还需改善\n1 个几何',1018,443,185,80,24,C.orange,true);
 text(s,'已达到：丹麦 3/5 几何改善；低重叠 XTW 均值为正、2/3 种子为正；名次 2/1/1。',75,574,1120,42,23,C.gray);
}
export function drawStoredHeatmap(s,c,data){
 const {text,shape,C,NUM}=c;
 const ids=data.selected_customer_ids;
 const mats=[data.arms.broad.matrix,data.arms.narrow.matrix];
 const all=mats.flat(2).filter(Number.isFinite);
 const lo=Math.min(...all),hi=Math.max(...all),step=33;
 const xs=[155,745],top=207;
 const labels=['区域内遮蔽 28 客','区域内仅遮蔽实际 12 客'];
 mats.forEach((mat,k)=>{
  text(s,labels[k],xs[k]-70,110,470,42,29,C.blue,true,'center');
  text(s,k===0?'区域内条件全部隐藏':'保留区域内其余条件',xs[k]-35,154,400,31,23,C.gray,false,'center');
  ids.forEach((id,j)=>text(s,String(id),xs[k]+j*step,top-28,step,26,17,C.ink,false,'center',NUM));
  ids.forEach((id,i)=>{
   text(s,String(id),xs[k]-37,top+i*step,30,step,17,C.ink,false,'right',NUM);
   mat[i].forEach((v,j)=>{
    const cell=shape(s,xs[k]+j*step,top+i*step,step-1,step-1,v==null?'#E4E6E8':mix('#F5F8FA','#007DB7',(v-lo)/(hi-lo||1)));
    cell.name='logit '+ids[i]+' to '+ids[j]+': '+(v==null?'masked':v);
   });
  });
  text(s,'起点\n客户 i',xs[k]-93,top+125,65,70,22,C.gray,false,'center');
 });
 const bx=400,by=562,bw=480;
 for(let i=0;i<60;i++)shape(s,bx+i*bw/60,by,bw/60+.2,15,mix('#F5F8FA','#007DB7',i/59));
 text(s,lo.toFixed(2),bx-95,by-7,85,31,21,C.ink,false,'right',NUM);
 text(s,hi.toFixed(2),bx+bw+10,by-7,85,31,21,C.ink,false,'left',NUM);
 text(s,'原始边分数；横轴 j / 纵轴 i；灰色为自连接',290,589,700,30,21,C.gray,false,'center');
}

export function drawRouteCase(s,c,data){
 const {text,C,FONT,NUM}=c;
 const colors=['#007DB7','#00A583','#D86600','#7953A0','#A03D59','#657A81'];
 const keys=['ORDER_SPLIT_D','ORDER_SPLIT'];
 const xs=[70,760];
 keys.forEach((key,k)=>{
  const a=data.arms[key];
  const series=a.routes.map((route,i)=>{
   const ids=[0,...route,0],color=colors[i%colors.length];
   return {name:'车 '+(i+1),xValues:ids.map(id=>Number(data.nodes[id][1].toFixed(6))),values:ids.map(id=>Number(data.nodes[id][2].toFixed(6))),line:{fill:color,width:1.5},marker:{symbol:'circle',size:3,fill:color}};
  });
  series.push({name:'仓库',xValues:[0],values:[0],line:{fill:'none',width:0},marker:{symbol:'diamond',size:10,fill:C.red}});
  s.charts.add('scatter',{position:{left:xs[k],top:103,width:440,height:460},title:k===0?'同规则距离版 · 6 车':'ORDER_SPLIT · 5 车',titleTextStyle:{typeface:FONT,fontSize:27,bold:true},series,scatterOptions:{style:'lineWithMarkers'},hasLegend:false,xAxis:{min:0,max:140,majorUnit:35,textStyle:{typeface:NUM,fontSize:17}},yAxis:{min:0,max:140,majorUnit:35,textStyle:{typeface:NUM,fontSize:17},majorGridlines:{fill:'#E6EBEE',width:.5}},chartFill:C.white});
  text(s,'U = '+a.U.toFixed(2),xs[k],567,440,40,29,k===0?C.gray:C.blue,true,'center',NUM);
 });
 text(s,'+112.36 U',525,242,225,54,38,C.teal,true,'center',NUM);
 text(s,'同一初解\n相同种子\n单核 60 秒',552,317,170,120,25,C.ink,false,'center');
 text(s,'XTW n376-p100 / 33002；路线颜色区分车辆，坐标单位 km。',75,612,1120,25,20,C.gray);
}

export function drawPairedAblation(s,c){
 const {text,shape,C}=c;
 text(s,'固定案例、初解、掩码、搜索种子与物理 CPU 核',70,108,1130,44,29,C.blue,true,'center');
 const xs=[70,355,640,925],ys=[218,402],width=210,height=92;
 const labels=[['MASKCO\n原始 / 校准边分数','相同候选与\n插位保护规则','相同经济重构\n与顺序分车','严格评价\n60 秒终点 Uₕ'],['纯物理距离\n排序分数','相同候选与\n插位保护规则','相同经济重构\n与顺序分车','严格评价\n60 秒终点 Uᴅ']];
 labels.forEach((row,k)=>{
  const nodes=row.map((label,j)=>{
   const n=shape(s,xs[j],ys[k],width,height,j===0?(k===0?C.blue:C.orange):C.pale,C.line,'roundRect');
   text(s,label,xs[j]+8,ys[k]+4,width-16,height-8,25,j===0?C.white:C.ink,j===0,'center');
   return n;
  });
  for(let j=0;j<3;j++){
   const edge=s.shapes.connect(nodes[j],nodes[j+1],{kind:'straight',fromSide:'right',toSide:'left',line:{fill:C.gray,width:2.5},tail:{type:'triangle',width:'med',length:'med'}});
   edge.bringToFront();
  }
 });
 text(s,'神经版',75,170,205,35,27,C.blue,true,'center');
 text(s,'同规则距离版',70,353,215,35,27,C.orange,true,'center');
 text(s,'ΔU = Uₕ − Uᴅ',660,544,470,48,35,C.blue,true,'center');
 text(s,'HYBRID / HYBRID_D\nORDER_SPLIT / ORDER_SPLIT_D',80,544,550,63,25,C.ink);
}
