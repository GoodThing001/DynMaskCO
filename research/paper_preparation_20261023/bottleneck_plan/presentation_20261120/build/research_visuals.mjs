function canvas(s,c){
 const {shape,text,C,FONT,NUM}=c;
 const label=(v,x,y,w,h=38,size=24,color=C.ink,bold=false,align='left',font=FONT)=>text(s,v,x,y,w,h,size,color,bold,align,font);
 const box=(v,x,y,w,h,{fill=C.white,color=C.ink,stroke=C.navy,size=25,bold=false}={})=>{
  const b=shape(s,x,y,w,h,fill,stroke);
  label(v,x+12,y+6,w-24,h-12,size,color,bold,'center');return b;
 };
 const link=(a,b,{from='right',to='left',color=C.blue,dashed=false,kind='straight'}={})=>{
  const connector=s.shapes.connect(a,b,{
   kind,fromSide:from,toSide:to,line:{fill:color,width:2.1,style:dashed?'dashed':'solid'},
   tail:{type:'triangle',width:'sm',length:'sm'},
  });
  connector.bringToFront();return connector;
 };
 const rule=(x,y,w,color=C.line)=>shape(s,x,y,w,1.5,color);
 const dot=(v,x,y,r=28,color=C.blue)=>{
  const a=shape(s,x-r,y-r,r*2,r*2,C.white,color,'ellipse');
  label(v,x-r,y-r,r*2,r*2,27,color,true,'center',NUM);return a;
 };
 return {label,box,link,rule,dot,shape:(...a)=>shape(s,...a),C,NUM};
}

export function drawProgress(s,c){
 const {label,link,dot,rule,C,NUM}=canvas(s,c);
 label('当前锁版 ORDER_SPLIT',70,106,570,45,31,C.navy,true);
 label('13 法名次  2 / 1 / 1',700,106,490,45,31,C.blue,true,'right');
 const xs=[200,490,780,1070],y=286;
 const nodes=xs.map((x,i)=>dot(String(i+1),x,y,26,i===2?C.orange:i===3?C.gray:C.blue));
 nodes.slice(0,3).forEach((n,i)=>link(n,nodes[i+1],{dashed:i>=1,color:i>=1?C.gray:C.blue}));
 const titles=['主预留验证','低重叠复核','机制与完整开发','下一次锁版确认'];
 const counts=['1,053 终点','117 新终点','候选尚未晋级','1,248 计划终点'];
 const descriptions=['全部独立复算\n18/20 几何超过 ALNS','13 法仍排名第一\n热图收益 +3.42 U','四项最新诊断完成\n继续检验同时间收益','32 例已准入\n当前启动 0'];
 xs.forEach((x,i)=>{
  label(titles[i],x-130,179,260,42,27,i===2?C.orange:C.navy,true,'center');
  label(counts[i],x-135,225,270,38,27,i===3?C.gray:C.blue,true,'center',i<2?NUM:c.FONT);
  label(descriptions[i],x-135,333,270,86,24,C.ink,false,'center');
 });
 rule(70,455,1130,C.line);
 label('当前瓶颈',70,478,180,43,27,C.orange,true);
 label('丹麦：热图均值 −0.95 U，正向种子 1/3',265,476,925,43,25);
 label('低重叠 XTW：改善 5/10 几何，未达严格多数',265,523,925,43,25);
}

export function drawResearchOverview(s,c){
 const {label,box,link,C}=canvas(s,c);
 label('研究任务',70,109,260,43,29,C.navy,true,'center');
 label('两条互补重构路径',420,109,340,43,29,C.navy,true,'center');
 label('统一评价与配对验证',850,109,355,43,29,C.navy,true,'center');
 const task=box('100 客户 · 20 吨\n静态多车配送\n最大化车队净效益',70,223,260,155,{stroke:C.navy,size:27,bold:true});
 const repair=box('MASKCO 经济重插\n边分排序候选插位\n同热图复用多次重构',420,169,340,122,{fill:C.pale,stroke:C.blue,size:26});
 const split=box('顺序生成与经济分车\n跨路线客户访问序列\n动态规划选择分车点',420,350,340,122,{fill:C.pale,stroke:C.teal,size:26});
 const evaluator=box('统一冷链评价\n完整覆盖与硬约束\n30,899 条路线重放',850,239,355,159,{stroke:C.navy,size:27,bold:true});
 link(task,repair,{kind:'elbow'});link(task,split,{kind:'elbow',color:C.teal});
 link(repair,evaluator,{kind:'elbow'});link(split,evaluator,{kind:'elbow',color:C.teal});
 label('共同初解\n冻结 f0_r0 权重',75,406,250,77,25,C.gray,false,'center');
 label('27 案例 × 3 种子\n13 法 · 1,053 终点',70,521,260,79,25,C.navy,true,'center');
 const result=box('三来源完整 13 法名次：2 / 1 / 1\n18/20 个几何超过同批 ALNS',420,515,785,85,{fill:C.white,stroke:C.blue,size:29,bold:true,color:C.blue});
 link(evaluator,result,{from:'bottom',to:'top',kind:'elbow',color:C.navy});
}

export function drawDataFlow(s,c){
 const {label,box,link,rule,C}=canvas(s,c);
 label('公开来源与固定选取',70,107,340,42,27,C.navy,true);
 label('映射与准入',450,107,300,42,29,C.navy,true,'center');
 label('研究角色',850,107,355,42,29,C.navy,true,'center');
 const rows=[
  ['VRPTWQ-Solomon\n47 可行例 · 4 几何','固定几何 split\n训练与验证','冻结权重\n历史开发',175,C.gray],
  ['丹麦 5 · XTW 10 · GH 12','100 客户冷链投影\n统一净效益模型','27 例预留验证\n20 个评价组',310,C.blue],
  ['XTW 原 7 例 + 新增 3 例','锁版参数\n客户坐标低重叠复核','低重叠 10 例\n新增 117 个终点',445,C.teal],
 ];
 rows.forEach(([sourceText,mappingText,roleText,y,color])=>{
  const source=box(sourceText,70,y,340,104,{stroke:C.line,size:25});
  const mapping=box(mappingText,460,y,300,104,{stroke:color,fill:C.pale,size:25});
  const role=box(roleText,850,y,355,104,{stroke:color,size:27,color,bold:true});
  link(source,mapping,{color});link(mapping,role,{color});
 });
 rule(70,573,1130);
 label('时窗变体先按同几何合并；来源、训练和验证角色分别保留',70,580,1130,30,24,C.gray);
}

export function drawDataSelection(s,c){
 const {label,box,link,rule,C}=canvas(s,c);
 const cols=[
  {x:70,name:'丹麦 · PDPCDPG-D100',why:'易腐配送背景\n较高单客容量占比',source:'a–e 五个母实例\n取预留 100 请求补集',mapping:'米转公里；保留配送窗\n33 托盘容量映射 20 吨\n原配送服务时间为 0',group:'5 例 / 5 个母实例组',stat:'平均单客需求占容量 30.9%',color:C.blue},
  {x:460,name:'XTW-p100',why:'不同空间布局\n检验跨几何的重构能力',source:'固定官方编号十例\n原仓与前 100 客户',mapping:'按原容量比例映射 20 吨\n沿用固定 1,440 分钟映射\n保留客户时窗与服务',group:'10 例 / 10 个几何',stat:'平均单客需求占容量 4.9%',color:C.teal},
  {x:850,name:'GH800-p100',why:'较紧客户时窗\n包含同几何的窗口变体',source:'六类各前两个实例\n原仓与前 100 客户',mapping:'按原容量比例映射 20 吨\n沿用固定 1,440 分钟映射\n相同几何先均时窗',group:'12 例 / 5 个几何',stat:'客户时窗宽度中位数 35.7 min',color:C.orange},
 ];
 cols.forEach(d=>{
  label(d.name,d.x,108,355,44,28,d.color,true,'center');
  label(d.why,d.x+5,164,345,77,25,C.ink,false,'center');
  const source=box(d.source,d.x,263,355,85,{stroke:C.line,size:25});
  const mapped=box(d.mapping,d.x,393,355,113,{fill:C.pale,stroke:d.color,size:24});
  link(source,mapped,{from:'bottom',to:'top',color:d.color});
  label(d.group,d.x,526,355,40,26,d.color,true,'center');
  label(d.stat,d.x,576,355,32,24,C.gray,false,'center');
 });
}

export function drawProtocol(s,c){
 const {label,box,link,dot,C}=canvas(s,c);
 const weights=box('固定 f0_r0 权重\n种子 2000 · 1,440 更新',70,132,315,88,{stroke:C.gray,size:24});
 const initial=box('共同严格可行初解\n案例、种子、物理核配对',70,257,315,88,{stroke:C.gray,size:24});
 const matrix=box('27 × 3 × 13 = 1,053\n单物理核 · 每格 60 秒',445,174,315,143,{fill:C.pale,stroke:C.blue,size:28,bold:true});
 const audit=box('独立路线重放\n30,899 条路线\n覆盖、硬约束、净效益',890,165,310,160,{stroke:C.teal,size:26});
 link(weights,matrix,{kind:'elbow',color:C.gray});link(initial,matrix,{kind:'elbow',color:C.gray});link(matrix,audit);
 label('前向与重构计入时间，加载单列',405,347,440,38,24,C.gray,false,'center');
 const x=[195,485,775,1065],y=477;
 const nodes=x.map((v,i)=>dot(String(i+1),v,y,25,C.blue));
 link(audit,nodes[0],{from:'bottom',to:'top',kind:'elbow',color:C.teal});
 nodes.slice(0,3).forEach((n,i)=>link(n,nodes[i+1]));
 ['同例均种子','同几何均时窗','来源内几何等权','各来源分别报告'].forEach((v,i)=>label(v,x[i]-130,523,260,42,26,C.navy,true,'center'));
 label('种子 33001 / 33002 / 33003；训练量差异和在线成本分别记录',70,581,1130,30,24,C.gray);
}

export function drawComparators(s,c){
 const {label,box,link,C}=canvas(s,c);
 label('方法提出候选',70,106,350,43,29,C.navy,true);
 label('冷链任务接入',465,106,335,43,29,C.navy,true,'center');
 label('共同评分与验收',890,106,310,43,29,C.navy,true,'center');
 const classical=box('ALNS · 2006\nVNS · 1997',70,174,320,86,{stroke:C.line,size:26});
 const classicOps=box('破坏、修复与邻域移动\n评价全车队净效益',465,174,335,86,{stroke:C.gray,size:24});
 const nds=box('NDS · TMLR 2025\n作者 VRPTW100 权重',70,296,320,86,{stroke:C.line,size:25});
 const ndsOps=box('学习移除客户集合\n经济重建 + 退火接受',465,296,335,86,{stroke:C.gray,size:24});
 const neural=box('AttentionModel · 2019\nPOMO · 2020\nDeepACO · 2023\nCaR · 2026',70,418,320,148,{stroke:C.line,size:24});
 const neuralOps=box('构造、蚁群或细化\n既有冷链适配权重\n11,400 次更新',465,429,335,126,{stroke:C.gray,size:24});
 const evaluator=box('统一经济评价器\n\n容量 · 时窗 · 品质\n回仓 · 完整覆盖\n\n可行车队净效益 U',890,199,310,261,{fill:C.pale,stroke:C.blue,size:25,bold:true});
 [[classical,classicOps],[nds,ndsOps],[neural,neuralOps]].forEach(([a,b])=>{link(a,b);link(b,evaluator,{kind:'elbow',color:C.gray});});
 const final=box('同核 60 秒终点\n独立重放后比较',890,503,310,89,{stroke:C.teal,size:25});
 link(evaluator,final,{from:'bottom',to:'top',color:C.teal});
 label('NDS-Econ 是本项目适配名；离线训练量分别报告',70,579,730,30,24,C.gray);
}

export function drawPlan(s,c){
 const {label,box,link,rule,C}=canvas(s,c);
 label('同一候选按登记顺序推进',70,108,1130,44,31,C.navy,true);
 const xs=[70,370,670,970],w=230;
 const stages=[
  ['机制诊断','固定工作量\n检验可用信息'],
  ['完整计时开发','三来源共同方法\n60 秒车队终值'],
  ['冻结一个版本','实现 · 参数 · 权重\n同规则距离消融'],
  ['新面板确认','32 例 · 13 法\n1,248 个终点'],
 ];
 const nodes=stages.map(([title,body],i)=>{
  label(String(i+1).padStart(2,'0'),xs[i],172,w,52,40,i===0?C.blue:C.gray,true,'center',c.NUM);
  const a=box(title,xs[i],237,w,66,{fill:i===0?C.pale:C.white,stroke:i===0?C.blue:C.gray,size:27,bold:true});
  label(body,xs[i]-5,331,w+10,83,24,C.ink,false,'center');return a;
 });
 nodes.slice(0,3).forEach((n,i)=>link(n,nodes[i+1],{color:i===0?C.orange:C.gray,dashed:true}));
 label('通过才进入下一步',805,114,395,36,24,C.orange,true,'right');
 rule(70,447,1130);
 label('当前位置',70,468,180,43,27,C.orange,true);
 label('四项最新诊断完成；尚无候选取得晋级资格',265,468,935,43,26,C.ink,true);
 label('下一决策',70,524,180,43,27,C.blue,true);
 label('先建立三来源同时间增量，再冻结并开启新样本',265,524,935,43,26);
}

export function drawFuture(s,c){
 const {label,box,link,dot,C}=canvas(s,c);
 const groups=[['荷兰 / 比利时','VRPPDL：10 配送日 / 10 组',250,10],['XTW','10 例 / 10 几何',635,10],['GH1000-p100','12 例 / 5 几何',1020,12]];
 const input=groups.map(([title,sub,x,n])=>{
  label(title,x-180,110,360,40,28,C.navy,true,'center');
  dot(String(n),x,195,33,C.blue);
  return label(sub,x-185,243,370,37,24,C.ink,false,'center');
 });
 const design=box('32 例 × 3 种子 × 13 方法 = 1,248',230,323,810,66,{fill:C.pale,stroke:C.blue,size:29,bold:true});
 input.forEach(a=>link(a,design,{from:'bottom',to:'top',kind:'elbow',color:C.gray}));
 label('25 评价组 · 74,880 核秒 · 当前启动 0',145,404,980,42,29,C.blue,true,'center');
 label('每来源联合标准',70,462,1130,35,26,C.navy,true);
 box('',70,509,1130,91,{stroke:C.navy});
 c.shape(s,445,509,1.5,91,C.line);c.shape(s,825,509,1.5,91,C.line);
 label('均值超过三个距离对照\n同规则距离、DIST、DIST_SLOT',80,517,355,75,24,C.ink,false,'center');
 label('严格多数评价组改善\n至少 2/3 搜索种子为正',460,517,350,75,24,C.ink,false,'center');
 label('完整 13 法排名\n进入前三',840,517,345,75,24,C.ink,false,'center');
}
