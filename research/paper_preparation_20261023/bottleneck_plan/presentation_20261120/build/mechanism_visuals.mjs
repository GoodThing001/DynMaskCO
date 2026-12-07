function toolkit(s,c){
 const {shape,text,C}=c;
 const label=(v,x,y,w,h=38,size=25,color=C.ink,bold=false,align='center')=>text(s,v,x,y,w,h,size,color,bold,align);
 const box=(v,x,y,w,h,fill=C.pale,color=C.ink,size=26,border=C.line)=>{
  const a=shape(s,x,y,w,h,fill,border,'roundRect');
  label(v,x+10,y+8,w-20,h-16,size,color,true);
  return a;
 };
 const circle=(v,x,y,r=23,fill=C.white,color=C.blue)=>{
  const a=shape(s,x-r,y-r,2*r,2*r,fill,color,'ellipse');
  label(v,x-r,y-r,2*r,2*r,25,color,true);
  return a;
 };
 const link=(a,b,{color=C.blue,width=2.4,from='right',to='left',kind='straight',arrow=true,dash=false}={})=>{
  const connector=s.shapes.connect(a,b,{
   kind,fromSide:from,toSide:to,
   line:{fill:color,width,style:dash?'dashed':'solid'},
   ...(arrow?{tail:{type:'triangle',width:'med',length:'med'}}:{}),
  });
  connector.bringToFront();
  return connector;
 };
 const point=(x,y)=>shape(s,x-.5,y-.5,1,1,'none');
 const path=(xy,{color=C.blue,width=2.4,arrow=true,dash=false}={})=>{
  const p=xy.map(([x,y])=>point(x,y));
  for(let i=1;i<p.length;i++){
   const dx=xy[i][0]-xy[i-1][0],dy=xy[i][1]-xy[i-1][1];
   link(p[i-1],p[i],{color,width,arrow:arrow&&i===p.length-1,dash,
    from:Math.abs(dx)>=Math.abs(dy)?(dx>=0?'right':'left'):(dy>=0?'bottom':'top'),
    to:Math.abs(dx)>=Math.abs(dy)?(dx>=0?'left':'right'):(dy>=0?'top':'bottom')});
  }
 };
 const tag=(x=1060,y=110)=>label('机制示意',x,y,140,32,24,C.gray);
 return {label,box,circle,link,path,tag,shape:(...args)=>shape(s,...args)};
}

export function drawTask(s,c){
 const {C}=c,{label,box,circle,link,path,tag,shape}=toolkit(s,c);
 tag();
 label('单仓多车配送',85,112,670,42,31,C.blue,true);
 const depot=box('仓库\n出库 / 回仓',100,300,145,96,C.navy,C.white,27,C.navy);
 const colors=[C.blue,C.teal,C.orange];
 const yy=[205,348,490];
 for(let i=0;i<3;i++){
  const y=yy[i],color=colors[i];
  const nodes=[circle(String(i*3+1),365,y,25,C.white,color),circle(String(i*3+2),530,y,25,C.white,color),circle(i===2?'…':String(i*3+3),695,y,25,C.white,color)];
  path([[245,330+i*18],[280+i*8,330+i*18],[280+i*8,y],[340,y]],{color,width:3});
  link(nodes[0],nodes[1],{color,width:3});link(nodes[1],nodes[2],{color,width:3});
  path([[720,y],[760+i*14,y],[760+i*14,y+55],[315,y+55],[315,420+i*25],[172,420+i*25],[172,396]],{color,width:2,dash:true});
  label(i===2?'车辆 K':'车辆 '+(i+1),307,y-64,170,36,25,color,true);
 }
 shape(830,164,2,366,C.line);
 label('每条路线都须满足',856,160,335,42,28,C.navy,true);
 box('载重 ≤ 20 吨',868,232,320,64,C.light,C.ink,27);
 box('时间窗与品质 ≥ 0.8',868,318,320,64,C.light,C.ink,27);
 box('唯一覆盖与合法回仓',868,404,320,64,C.light,C.ink,27);
 label('100 客户　K ≤ 100',91,561,690,44,29,C.navy,true);
 label('实线配送　虚线回仓',853,530,343,43,24,C.gray);
}

export function drawObjective(s,c){
 const {C}=c,{label,box,circle,link,path,tag}=toolkit(s,c);
 tag();
 label('最大化全车队净效益 U',70,110,930,43,31,C.navy,true);
 const value=box('品质折算交付价值\nΣ mᵢ P qᵢ',79,181,350,110,C.pale,C.blue,29,C.blue);
 label('−',441,203,54,62,49,C.gray,true);
 box('里程成本\nc_d Σ Dᵣ',507,181,284,110,C.light,C.navy,29,C.navy);
 label('−',802,203,54,62,49,C.gray,true);
 box('制冷成本\nc_f Σ 持续时间',866,181,330,110,'#FFF3E9',C.orange,29,C.orange);
 label('时间同时影响品质和制冷费用',80,320,1110,42,29,C.navy,true);
 const a=circle('',150,408,13,C.blue,C.blue),b=circle('',645,408,13,C.teal,C.teal),d=circle('',1120,408,13,C.orange,C.orange);
 link(a,b,{color:C.blue,width:3});link(b,d,{color:C.orange,width:3});
 label('出库',95,358,110,35,27,C.blue,true);
 label('客户服务完成',530,358,230,35,27,C.teal,true);
 label('回仓',1060,358,120,35,27,C.orange,true);
 path([[150,430],[150,478],[645,478],[645,430]],{color:C.teal,width:2,arrow:false});
 label('品质随出库后时间下降',230,435,370,35,26,C.teal,true);
 box('qᵢ = 1 − k(T) × 服务完成前历时',211,503,615,63,C.pale,C.teal,28,C.teal);
 path([[150,584],[1120,584]],{color:C.orange,width:3,arrow:false});
 path([[150,575],[150,593]],{color:C.orange,arrow:false});path([[1120,575],[1120,593]],{color:C.orange,arrow:false});
 label('全程制冷：行驶、等待、服务',520,594,510,32,25,C.orange,true);
 path([[211,535],[67,535],[67,236],[79,236]],{color:C.teal,width:2,dash:true});
 label('qᵢ ≥ 0.8',913,494,260,62,30,C.ink,true);
}

export function drawEvolution(s,c){
 const {C}=c,{label,box,circle,link,path,tag,shape}=toolkit(s,c);
 tag();
 const xs=[75,365,655,945],colors=[C.gray,C.blue,C.teal,C.orange];
 const names=['基础适配','SLOT','HYBRID','ORDER_SPLIT'];
 for(let i=0;i<4;i++){
  shape(xs[i],162,255,394,i===3?'#FFF7EF':C.light,C.line,'roundRect');
  box(names[i],xs[i],162,255,60,colors[i],C.white,28,colors[i]);
  if(i<3)path([[xs[i]+255,343],[xs[i+1],343]],{color:C.navy,width:3});
 }
 label('残缺路线',88,245,230,38,25,C.gray,true);
 const bnodes=[circle('1',119,313,21),circle('?',204,313,23,C.pale),circle('3',289,313,21)];
 link(bnodes[0],bnodes[1],{dash:true});link(bnodes[1],bnodes[2],{dash:true});
 path([[204,340],[204,380]],{color:C.gray});
 box('预测连接分数',95,387,215,58,C.white,C.gray,25);
 label('热图引导插位\n严格冷链评价',89,470,230,66,25);

 label('神经前 8 个插位',380,245,225,38,25,C.blue,true);
 for(let j=0;j<8;j++){
  const x=387+(j%4)*51,y=301+Math.floor(j/4)*55;
  box(j===7?'近':String(j+1),x,y,43,43,j===7?C.teal:C.white,j===7?C.white:C.blue,24,j===7?C.teal:C.line);
 }
 label('最短可行绕行\n补足末位',380,424,225,72,25,C.blue,true);
 label('遮 10 客',381,506,224,35,25);

 box('一次预测',683,246,200,54,C.white,C.teal,26);
 path([[783,301],[783,328]],{color:C.teal});
 for(let r=0;r<2;r++)for(let j=0;j<3;j++){
  const words=[['距','原','校'],['距','原','校']];
  box(words[r][j],678+j*72,342+r*57,64,47,C.white,C.teal,25);
 }
 label('3 类排序 × 2 种插位',668,463,229,35,24,C.teal,true);
 label('热图复用多次重构',670,505,225,35,24);

 label('跨路线访问顺序',959,246,227,38,25,C.orange,true);
 const ns=[];
 for(let j=0;j<6;j++)ns.push(circle(String(j+1),971+j*40,318,16,C.white,C.orange));
 for(let j=1;j<ns.length;j++)link(ns[j-1],ns[j],{color:C.orange,width:1.6,arrow:false});
 path([[1011,341],[1011,383]],{color:C.blue});path([[1091,341],[1091,383]],{color:C.teal});path([[1171,341],[1171,383]],{color:C.orange});
 box('车 1',957,393,70,47,C.pale,C.blue,24);box('车 2',1035,393,70,47,C.pale,C.teal,24);box('车 3',1113,393,74,47,'#FFF3E9',C.orange,24);
 label('经济最优分车\n每 3 轮处理路线组',956,468,233,70,25,C.orange,true);
 label('固定网络 f0_r0：种子 2000，1,440 次更新',130,568,1010,38,26,C.navy,true);
}

export function drawSplit(s,c){
 const {C}=c,{label,box,circle,link,path,tag}=toolkit(s,c);
 tag();
 label('给定访问顺序',65,118,230,40,28,C.navy,true);
 const customerX=[330,470,610,750,890,1030],customerColors=[C.blue,C.blue,C.teal,C.teal,C.orange,C.orange];
 const customers=customerX.map((x,i)=>circle(String(i+1),x,165,25,C.white,customerColors[i]));
 for(let i=1;i<customers.length;i++)link(customers[i-1],customers[i],{color:C.gray,width:1.8});
 label('枚举满足冷链硬约束的连续路线段',238,211,795,38,27,C.navy,true);
 const xx=[130,300,470,640,810,980,1150],nodes=xx.map((x,i)=>circle(String(i),x,364,27,C.white,C.navy));
 for(let i=1;i<nodes.length;i++)link(nodes[i-1],nodes[i],{color:C.line,width:2});
 const col=[C.blue,C.teal,C.orange];
 for(let i=0;i<3;i++){
  const a=xx[i*2],b=xx[i*2+2];
  path([[a,337],[a,294],[b,294],[b,337]],{color:col[i],width:3.2});
  label('路线 '+(i+1)+'：U('+(i*2+1)+','+(i*2+2)+')',a+7,254,b-a-14,34,25,col[i],true);
 }
 path([[130,392],[130,437],[640,437],[640,392]],{color:C.gray,width:1.6,dash:true});
 path([[300,392],[300,465],[980,465],[980,392]],{color:C.gray,width:1.6,dash:true});
 label('其他可行连续段',75,475,250,30,24,C.gray);
 label('下方节点 j 表示前 j 位客户的分车状态',329,475,700,30,24,C.gray);
 box('F(j) = maxᵢ { F(i) + U(i+1,…,j) }',177,510,925,64,C.pale,C.blue,34,C.blue);
 label('F(0) = 0　仅对可行路线取最大值',245,575,790,34,26,C.ink);
}

export function drawFramework(s,c){
 const {C}=c,{label,box,link,path,tag,shape}=toolkit(s,c);
 tag(1044,108);
 const fleet=box('当前\n可行车队',75,153,180,87,C.navy,C.white,27,C.navy);
 const masked=box('遮住 40 客\n保留其余邻接',301,146,190,101,C.pale,C.blue,26,C.blue);
 const net=box('冻结 MASKCO\n一次前向',536,146,206,101,C.pale,C.blue,26,C.blue);
 link(fleet,masked,{width:3});link(masked,net,{width:3});
 const ranks=box('距离 / 原热图 / 校准热图',792,153,400,87,C.light,C.teal,25,C.teal);
 link(net,ranks,{width:3,color:C.teal});

 const control=box('同规则距离版\n全部排序用距离',75,351,215,105,C.light,C.gray,25,C.gray);
 path([[396,247],[396,279],[183,279],[183,351]],{color:C.gray,dash:true});
 label('同掩码、同算子\n同时间',93,474,197,62,24,C.gray);

 const split=box('每 3 轮选择路线组\n2–4 条路线，≤24 客',337,350,371,87,'#FFF3E9',C.orange,27,C.orange);
 const splitSolve=box('候选访问顺序\n严格经济 Split（≤0.30秒）',337,461,371,89,'#FFF3E9',C.orange,25,C.orange);
 path([[396,247],[396,310],[522,310],[522,350]],{color:C.orange,width:2.8});
 link(split,splitSolve,{from:'bottom',to:'top',color:C.orange,width:2.8});
 path([[640,247],[640,279],[728,279],[728,505],[708,505]],{color:C.orange,width:2.3});
 label('原边分数',610,280,126,29,23,C.orange);

 shape(789,296,407,158,C.light,C.line,'roundRect');
 label('六种经济试选',800,298,385,38,28,C.teal,true);
 const names=[['距＋贪心','原＋贪心','校＋贪心'],['距＋R2','原＋R2','校＋R2']];
 for(let r=0;r<2;r++)for(let j=0;j<3;j++)box(names[r][j],803+j*130,341+r*51,120,42,C.white,C.teal,24,C.line);
 path([[992,240],[992,296]],{color:C.teal,width:3});
 label('复用热图重构（R2=regret-2）',794,454,397,35,24,C.teal,true);

 const accept=box('严格冷链评价\n保存 60 秒内最佳 U',790,502,405,80,C.navy,C.white,27,C.navy);
 path([[992,489],[992,502]],{color:C.teal,width:3});
 link(splitSolve,accept,{from:'right',to:'left',kind:'elbow',color:C.orange,width:2.8});
 path([[790,548],[756,548],[756,601],[62,601],[62,264],[165,264],[165,240]],{color:C.navy,width:2.8});
 label('未到 60 秒，继续更新当前车队',171,565,536,36,26,C.navy,true);
}

export function drawHybridReconstruction(s,c){
 const {C}=c,{label,box,link,path}=toolkit(s,c);
 label('每个重构时段最多 1.6 秒',70,104,450,38,27,C.navy,true,'left');
 label('三类排序 × 两类插位算子',710,104,490,38,27,C.blue,true,'right');
 const shared=box('同一车队副本、试选种子与客户池',375,157,530,60,C.pale,C.navy,27,C.blue);
 const centers=[245,640,1035],fills=[C.gray,C.blue,C.teal];
 const bottoms=[];
 centers.forEach((x,i)=>{
  const rank=box(['距离排序','原始热图排序','校准热图排序'][i],x-170,252,340,57,C.light,fills[i],26,C.line);
  path([[640,217],[640,234],[x,234],[x,252]],{color:fills[i],width:2});
  const greedy=box('贪心重插\n0.04 秒',x-170,347,154,68,C.white,fills[i],24,C.line);
  const regret=box('regret-2\n0.04 秒',x+16,347,154,68,C.white,fills[i],24,C.line);
  link(rank,greedy,{from:'bottom',to:'top',kind:'elbow',color:fills[i],width:2});
  link(rank,regret,{from:'bottom',to:'top',kind:'elbow',color:fills[i],width:2});
  bottoms.push(x-93,x+93);
 });
 const choice=box('按试选最高净效益 U 选择组合',375,465,530,59,C.pale,C.blue,28,C.blue);
 bottoms.forEach(x=>path([[x,415],[x,440],[640,440],[640,465]],{color:C.gray,width:1.6}));
 const reuse=box('保留所选状态、排序与算子，复用预测运行余下时段',125,561,1030,51,C.white,C.navy,26,C.line);
 link(choice,reuse,{from:'bottom',to:'top',color:C.blue,width:2.5});
 label('余时 >0.30 秒时执行试选',75,527,495,30,23,C.gray);
 label('平局按既定轮换顺序处理',710,527,490,30,23,C.gray);
}

export function drawSplitSearch(s,c){
 const {C}=c,{label,box,link}=toolkit(s,c);
 const xs=[70,487,904],w=295;
 const a=box('选相近完整路线\n2–4 条，合计 ≤24 客\n每三轮触发',xs[0],143,w,120,C.pale,C.blue,25,C.blue);
 const b=box('保留区域外条件\n预测掩码补齐至 40 客\n冻结 MASKCO 前向',xs[1],143,w,120,C.pale,C.blue,25,C.blue);
 const d=box('候选访问序列\n路线拼接与反向\n边分引导反转 / 搬移',xs[2],143,w,120,C.pale,C.teal,24,C.teal);
 link(a,b,{width:2.8});link(b,d,{width:2.8,color:C.teal});
 const e=box('可行连续段严格定价\n容量、时窗、品质、回仓\n求每一段的净效益 U',xs[2],374,w,122,'#FFF3E9',C.orange,24,C.orange);
 const f=box('动态规划决定分车点\n最大化整组净效益\n回溯得到新路线组合',xs[1],374,w,122,'#FFF3E9',C.orange,25,C.orange);
 const g=box('回填完整车队\n严格评价并保存改进\n保留其余路线',xs[0],374,w,122,C.navy,C.white,25,C.navy);
 link(d,e,{from:'bottom',to:'top',color:C.teal,width:2.8});
 link(e,f,{from:'left',to:'right',color:C.orange,width:2.8});
 link(f,g,{from:'left',to:'right',color:C.orange,width:2.8});
 label('原边分数决定候选邻接偏好，冷链经济评价决定访问顺序和分车结果',70,298,1125,42,25,C.navy);
 label('每组限时 0.30 秒，尝试多个访问顺序；本步骤位于普通重插试选之前',75,554,1125,55,25,C.gray);
}
