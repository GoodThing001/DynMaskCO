import fs from 'node:fs';
const BASE='D:/PyCharm_/MASKCO-Main/research/paper_preparation_20261023/bottleneck_plan';
const U=BASE+'/unified_external_20261120';
const read=p=>fs.readFileSync(p,'utf8');
const T=JSON.parse(read(U+'/results/three_sources.json'));
const EP=JSON.parse(read(BASE+'/presentation_20261121/build/latest_evidence.json'));
const pros=read(U+'/results/prospective01/RESULTS.md'),retail=read(U+'/results/retail01/RESULTS.md');
const num=s=>Number(String(s).replaceAll(',','').replace('−','-').replaceAll('+','').match(/-?\d+(?:\.\d+)?/)?.[0]);
const sign=(v,n=2)=>(v>=0?'+':'−')+Math.abs(v).toLocaleString('en-US',{minimumFractionDigits:n,maximumFractionDigits:n});
const fmt=v=>v.toLocaleString('en-US',{minimumFractionDigits:2,maximumFractionDigits:2});
const rows=md=>md.split(/\r?\n/).filter(x=>x.startsWith('|')).map(x=>x.split('|').slice(1,-1).map(x=>x.trim()));
function methodTable(md){const lines=md.slice(md.indexOf('| 方法 | 类型 |')).split(/\r?\n/);let out={};for(let i=2;i<lines.length&&lines[i].startsWith('|');i++){const r=lines[i].split('|').slice(1,-1).map(x=>x.trim());out[r[0]]=r.slice(2).map(num)}return out;}
const PM=methodTable(pros),RM=methodTable(retail);
function diff(source,method){const record=EP.forest_by_source.find(r=>r.source===source);const d=method==='ORDER_SPLIT_D'?record.heat:record.strongest;return {mean:d.mean,lo:d.ci95[0],hi:d.ci95[1]};}

export async function addEvidenceSlides(c,E){
 const {add,text,shape,table,chart,C,FONT,NUM,note,chartOwners,P}=c;
 const src=[U+'/论文实验总览.md',U+'/results/三来源前瞻结果.md'];
 const hline=(s,x,y,w,col=C.line,th=1)=>shape(s,x,y,w,th,col);
 const label=(s,t,x,y,w,size=23,col=C.ink,bold=false)=>text(s,t,x,y,w,36,size,col,bold);
 function forest(s,data,{x=80,y=170,w=1100,rowH=95,min=-30,max=250,ticks=[0,50,100,150,200,250],left=225,right=245,title='配对净效益差 ΔU',color=C.blue}={}){
  const px=x+left,pw=w-left-right,scale=v=>px+(v-min)/(max-min)*pw;
  label(s,title,px,y-65,pw,23,C.navy,true);
  for(const tick of ticks){const xx=scale(tick);shape(s,xx,y-8,1,rowH*data.length+8,tick===0?'#687C8B':C.line);text(s,String(tick),xx-35,y+rowH*data.length+12,70,25,18,C.gray,false,'center',NUM)}
  data.forEach((d,i)=>{const yy=y+i*rowH+24;label(s,d.name,x,yy-19,left-10,24,C.navy,d.bold);const col=d.color||color;hline(s,scale(d.lo),yy,scale(d.hi)-scale(d.lo),col,3);shape(s,scale(d.lo),yy-7,2,16,col);shape(s,scale(d.hi),yy-7,2,16,col);shape(s,scale(d.mean)-5,yy-5,11,11,col,'none','ellipse');text(s,sign(d.mean)+'  ['+sign(d.lo)+', '+sign(d.hi)+']',px+pw+18,yy-18,right-15,34,20,col,d.bold,'left',NUM);if(d.detail)text(s,d.detail,x,yy+20,left-5,28,18,C.gray);});
 }
 function intervalRange(s,data,{x,y,w=535,min=-10,max=80,title}={}){
  const left=80,right=185,px=x+left,pw=w-left-right,scale=v=>px+(v-min)/(max-min)*pw;
  label(s,title,x,y-45,w,25,C.navy,true);
  [0,max].forEach(t=>{shape(s,scale(t),y-5,1,220,t===0?'#7B8792':C.line);text(s,String(t),scale(t)-24,y+222,48,24,18,C.gray,false,'center',NUM)});
  data.forEach((d,i)=>{const yy=y+i*74+20;label(s,d[0],x,yy-17,left-5,22);hline(s,scale(d[1]),yy,scale(d[2])-scale(d[1]),C.blue,7);text(s,sign(d[1])+' — '+sign(d[2]),px+pw+13,yy-18,right-12,36,19,C.blue,false,'left',NUM)});
 }
 function trajectory(s,series,x,y,w,h,min,max,title){
  label(s,title,x,y-40,w,25,C.navy,true);
  s.charts.add('scatter',{position:{left:x,top:y,width:w,height:h},series:series.map((r,i)=>({name:r.name,xValues:[5,15,30,60],values:r.values,fill:[C.blue,C.orange,C.navy][i],line:{fill:[C.blue,C.orange,C.navy][i],width:2.6},marker:{symbol:['circle','square','diamond'][i],size:6,fill:[C.blue,C.orange,C.navy][i]}})),scatterOptions:{style:'lineWithMarkers'},hasLegend:true,legend:{position:'bottom',textStyle:{typeface:FONT,fontSize:18,fill:C.ink}},xAxis:{min:0,max:60,majorUnit:15,textStyle:{typeface:NUM,fontSize:18,fill:C.ink},line:{fill:C.gray,width:1},title:'在线时间（秒）',titleTextStyle:{typeface:FONT,fontSize:20}},yAxis:{min,max,textStyle:{typeface:NUM,fontSize:18,fill:C.ink},numberFormatCode:'0',majorGridlines:{fill:C.line,width:1},title:'ΔU',titleTextStyle:{typeface:NUM,fontSize:20}},chartFill:C.white,plotAreaFill:C.white,chartLine:{fill:'none',width:0},dataLabels:{showValue:false}});
  chartOwners.push(P.slides.items.length);
 }

 // 9. Data provenance and experimental roles.
 {
  const s=add('数据来源：训练、前瞻迁移与压力测试','所有实验均为100客户；真实订单、真实位置与基准投影分别说明',[U+'/new_panel/准入.md',U+'/retail_source/准入.md',BASE+'/presentation_20261120/build/dataset_sources.md','https://doi.org/10.1016/j.ejor.2025.07.070','https://github.com/siemterbraake/vrppdl-algorithms-instances','https://github.com/unizg-fer-lares/RWVRP_benchmark','https://www.lares.fer.hr/lares/about_lares/news?%40=33uop']);
  table(s,[['来源 / 角色','直接来源','本项目输入与证据范围'],
   ['VRPTWQ–Solomon · 训练','Hülagü 作者数据；Transp. Sci. 2026','f0_r0训练38例 / 2几何；同一1440步权重'],
   ['丹麦 / XTW / GH · 复测','Mendeley V2 / CVRPLIB / SINTEF','30个已测案例；统一16法重新配对运行'],
   ['VRPPDL · 前瞻','Bazelmans等，EJOR 2026；作者实例','荷比各5个新配送日；一般货运冷链投影'],
   ['新 XTW · 前瞻','CVRPLIB XTW，2026','8个新几何；与登记及入选客户坐标重叠≤10/100'],
   ['RWVRP · 前瞻','FER–LARES，ITSC 2026；作者库','8城OpenStreetMap门店；作者建模需求与时窗'],
   ['GH block2 · 压力测试','SINTEF Gehring–Homberger','6例 / 5组；同母例第101–200客，单列解释']],65,115,1140,430,[285,375,480],21,[3,4,5]);
  text(s,'容量均映射至20吨；荷比经纬度作公里投影，RWVRP预留仓库两端各30分钟作业。',75,566,1120,35,22,C.navy);
  note(s,JSON.stringify(E.datasets||E.sources||{}));
 }

 // 10. Shared protocol and non-overlapping accounting.
 {
  const s=add('统一评价：62例、16法与配对60秒','同机器、同物理核、同初解、同种子；每个方法在线搜索60秒',[U+'/统一比较与分析口径.md',U+'/实例与方法覆盖.md',...src]);
  table(s,[['统一批次','不同案例','方法 × 种子','已完成终点'],['既有来源复测','30','16 × 3','1,440'],['新配送日、新XTW及GH压力','24 = 10 + 8 + 6','16 × 3','1,152'],['商超八城','8','16 × 3','384'],['合计','62','12外部 + MASKCO + 3内参照','2,976']],65,115,1140,270,[420,210,300,210],23,[4]);
  text(s,'30',105,414,200,60,44,C.navy,true,'center',NUM);text(s,'已测复测案例',90,477,230,35,24,C.ink,false,'center');
  text(s,'26',490,414,200,60,44,C.blue,true,'center',NUM);text(s,'前瞻日 / 几何 / 城市',430,477,320,35,24,C.ink,false,'center');
  text(s,'6',895,414,200,60,44,C.navy,true,'center',NUM);text(s,'GH压力测试案例',865,477,260,35,24,C.ink,false,'center');
  text(s,'81,251条路线独立复算通过；新三来源采用65001 / 65002 / 65003三颗种子。',75,550,1130,35,24,C.navy);
  text(s,'MASKCO与部分对照经过冷链训练；四项近期神经法使用作者权重直接迁移。',75,592,1130,28,20,C.gray);
 }

 // 11. Venues and grades precede all numerical results.
 {
  const s=add('三来源主结果：十二个外部方法同场比较','MASKCO在三个前瞻来源的外部对比中均列第1；数值为平均净效益U',[...src,BASE+'/presentation_20261120/references_academic.md',BASE+'/presentation_20261120/build/recent5_sources.md']);
  const meta=[['ORDER_SPLIT','MASKCO','本项目','—'],['ALNS','ALNS','Transp. Science 2006','2区*'],['VNS','VNS','Comput. Oper. Res. 1997','2区*'],['NDS-Econ','NDS-Econ','TMLR 2025','未核实'],['CaR','CaR','ICLR 2026','CCF A'],['DeepACO','DeepACO','NeurIPS 2023','CCF A'],['POMO','POMO','NeurIPS 2020','CCF A'],['AttentionModel','AM','ICLR 2019','CCF A'],['RouteFinder','RouteFinder','TMLR 2025','未核实'],['CaDA','CaDA','ICML 2025','CCF A'],['MVMoE','MVMoE','ICML 2024','CCF A'],['RRNCO','RRNCO','ICLR 2026','CCF A'],['PyVRP','PyVRP-HGS','INFORMS J. Comput. 2024','3区*']];
  const values=[['方法名称','期刊 / 会议（年份）','等级','荷比新配送日','新 XTW','RWVRP八城'],...meta.map(([id,name,venue,grade])=>[name,venue,grade,fmt(PM[id][0]),fmt(PM[id][1]),fmt(RM[id][0])])];
  table(s,values,65,108,1140,476,[160,288,110,194,194,194],19,[1]);
  text(s,'会议：CCF 2026；期刊：中科院2025大类。*公开逐刊资料支持，官方原表未直核。',68,596,1140,30,18,C.gray);
  note(s,'原始MaskCO基础论文为ICLR2026；本项目完整方法不借用基础论文作为自身发表等级。三项内部参照为ORDER_SPLIT_D、DIST、DIST_SLOT，包含在16法实验中，未占本页12个外部方法名额。');
 }

 // 12. Prospective effect sizes.
 {
  const s=add('前瞻结果：三来源平均第1，26个单位均进前三','三个来源等权：相对ALNS +75.37 U，95%描述区间 [43.76, 109.44] U',src);
  const d=[['荷比新配送日','VRPPDL-p100','ALNS','10/10日获胜'],['新 XTW','XTW-p100','NDS-Econ','8/8几何获胜'],['RWVRP八城','RWVRP-p100','ALNS','4/8城市获胜']].map(([name,id,method,detail])=>({name,...diff(id,method),detail:method+' · '+detail}));
  forest(s,d,{x:70,y:200,rowH:107,min:-25,max:250,ticks:[0,50,100,150,200,250],title:'MASKCO − 各来源最强外部方法（U）',left:250,right:270});
  text(s,'26/26',88,540,250,54,43,C.blue,true,'center',NUM);text(s,'逐日 / 几何 / 城市进入前三',340,546,395,40,26,C.navy);
  text(s,'19/26',800,540,195,54,43,C.blue,true,'center',NUM);text(s,'排名第一',1000,546,180,40,26,C.navy);
  note(s,'名次分母为MASKCO加12个外部法。加入3项内部参照后，荷比/XTW/RWVRP为2/16、1/16、1/16。各来源最强外部法按来源汇总均值选择，区间为固定三种子的单位整簇重采样描述区间。');
 }

 // 13. Unit-level results and city heterogeneity.
 {
  const s=add('逐城市表现：商超八城的收益与差异','RWVRP平均 +9.24 U；旧金山湾区 +78.25 U，其余七城平均 −0.62 U',[U+'/results/retail01/CITY_RESULTS.md',...src]);
  const cities=['巴西利亚','大开罗','大哥本哈根','墨尔本','鲁尔区','旧金山湾区','新加坡','萨格勒布'],v=[5.85,4.45,-.27,-13.61,4.57,78.25,-.91,-4.45];
  chart(s,cities,[{name:'MASKCO − ALNS',values:v,fill:C.blue}],60,120,760,470,{horizontal:true,min:-40,max:100,unit:20,title:'逐城市配对净效益差（U）',format:'+0.00;-0.00',colors:v.map(x=>x<0?C.orange:C.blue)});
  table(s,[['前瞻单位','第1','前三'],['荷比10日','10/10','10/10'],['XTW 8几何','5/8','8/8'],['商超8城','4/8','8/8'],['合计','19/26','26/26']],850,156,355,255,[155,100,100],23,[4]);
  text(s,'真实门店位置\n作者建模货量与时窗',855,445,345,75,24,C.navy,false,'center');
  text(s,'八城对ALNS：4胜4负\n来源均值由城市等权得到',855,536,345,64,21,C.gray,false,'center');
 }

 // 14. Direct original-model comparison.
 {
  const s=add('直接消融：锁版方法相对原始MASKCO的改进','同权重、同核、同初解、同种子；7/7开发几何优于原始冷链适配版',[U+'/原始MASKCO与机制消融.md',U+'/results/origin01/RESULTS.md']);
  table(s,[['版本','候选与重构机制'],['原版 MASK','遮10客；神经前8插位；逐轮预测与经济重插'],['SLOT','原版短名单加入最短可行绕行位置'],['ORDER_SPLIT','40客热图复用、多算子试选、跨车访问顺序与经济分车'],['ORDER_SPLIT_D','同一重构与分车规则，距离替代热图']],65,112,1140,226,[255,885],22,[3]);
  chart(s,['VRPTWQ-C2','XTW','GH'],[{name:'锁版 − 原版 MASK',values:[129.24,437.23,334.84],fill:C.blue}],70,365,730,230,{title:'相对原版的配对增量（U）',min:0,max:500,unit:100,format:'0.00'});
  text(s,'8例 × 2种子 × 4臂',850,385,340,47,29,C.navy,true,'center');
  text(s,'64 / 64终点\n1,727条路线复算通过',850,450,340,85,25,C.navy,false,'center');
  text(s,'C2仅1个几何；XTW、GH各3个。\n属于已测开发实例的直接配对。',825,555,390,55,19,C.gray,false,'center');
 }

 // 15. Matched heatmap ablation.
 {
  const s=add('同规则消融：热图贡献的大小与来源差异','总体热图增量 +12.11 U；95%描述区间 [−3.04, 32.74] U',src);
  const d=[['荷比新配送日','VRPPDL-p100','6/10单位 · 2/3种子'],['新 XTW','XTW-p100','6/8单位 · 3/3种子'],['RWVRP八城','RWVRP-p100','4/8单位 · 1/3种子']].map(([name,id,detail])=>({name,...diff(id,'ORDER_SPLIT_D'),detail}));
  d.push({name:'三来源等权',mean:T.equal_source.ORDER_SPLIT_D.mean_U,lo:T.equal_source.ORDER_SPLIT_D.interval_U[0],hi:T.equal_source.ORDER_SPLIT_D.interval_U[1],bold:true,color:C.orange});
  forest(s,d,{x:70,y:163,rowH:82,min:-20,max:110,ticks:[-20,0,20,40,60,80,100],left:245,right:270,title:'MASKCO − ORDER_SPLIT_D（U）'});
  text(s,'预设稳定门槛：均值为正、严格多数单位改善、至少2/3种子为正。',75,556,1130,33,23,C.navy);
  text(s,'仅新XTW通过此门槛；该来源区间也跨零，门槛通过不等于统计显著。',75,594,1130,28,21,C.gray);
 }

 // 16. Actual budget checkpoints, with numerical x-values.
 {
  const s=add('十种子轨迹：计算预算如何影响配对收益','既有来源各取3个代表几何、每几何10种子；轨迹不替代前瞻主实验',[U+'/results/trajectory01/RESULTS.md']);
  trajectory(s,[{name:'丹麦',values:[-102.03,36.87,160.66,201.43]},{name:'XTW',values:[-1524.39,-249.91,-12.84,40]},{name:'GH',values:[-1925.32,-213.08,1.31,32.72]}],70,170,550,370,-2000,300,'MASKCO − ALNS');
  trajectory(s,[{name:'丹麦',values:[19.84,-53.80,-16.26,20.29]},{name:'XTW',values:[65.07,-73.24,-5.76,-4.86]},{name:'GH',values:[245.27,-6.46,53.38,51.09]}],675,170,530,370,-100,300,'MASKCO − 同规则距离');
  text(s,'60秒相对ALNS的正向种子：丹麦10/10、XTW 5/10、GH 8/10。',75,558,1120,34,24,C.navy);
  text(s,'360个终点；5 / 15 / 30 / 60秒共1,440个已接受车队独立复算。',75,596,1120,28,20,C.gray);
 }

 // 17. Fixed-route repricing, not a reoptimized policy comparison.
 {
  const s=add('价格敏感性：固定车队的品质与成本取舍','固定路线与时刻，三个单价各改变±20%；横段表示8种组合的极值范围',[U+'/economic_sensitivity/RESULTS.md']);
  text(s,'ΔU ＝ 品质价值改善 ＋ 里程费用节省 ＋ 制冷费用节省',95,118,1090,45,30,C.navy,true,'center');
  intervalRange(s,[['丹麦',5.20,12.86],['XTW',25.44,47.39],['GH',13.02,47.12]],{x:75,y:265,w:535,min:0,max:60,title:'MASKCO − 同规则距离（U）'});
  intervalRange(s,[['丹麦',128.52,192.78],['XTW',39.41,109.90],['GH',-4.35,66.23]],{x:670,y:265,w:535,min:-10,max:200,title:'MASKCO − ALNS（U）'});
  text(s,'热图对距离：三个旧来源的8种定价组合均为正。GH对ALNS的范围跨零。',75,548,1130,38,24,C.navy);
  text(s,'基于早先同期四法的360个终点重新计价；未按新价格重新优化，横段不是置信区间。',75,590,1130,32,20,C.gray);
 }

 // 18. Economic bounds distinguish feasibility and profitability.
 {
  const s=add('经济上界：相对节约与绝对净效益','62例中58例的平均净效益为正；强制全覆盖可使某些实例必然亏损',[U+'/bounds/RESULTS.md']);
  text(s,'已实现可行净效益  ≤  全局最优净效益  ≤  乐观松弛上界',100,117,1080,44,29,C.navy,true,'center');
  table(s,[['前瞻来源','距当批最佳可行 U','距乐观上界 U'],['荷比配送日','25.86','1,711.21'],['新 XTW','125.57','4,989.10'],['RWVRP八城','6.34','676.31']],85,190,1100,210,[420,340,340],25);
  text(s,'XTW-n716',80,437,310,50,34,C.navy,true);
  text(s,'名义货值：4,135.29 U；损失与费用下界：10,007.53 U',80,494,1125,40,27,C.ink);
  text(s,'最优净效益也至多为 −5,872.24 U',80,546,1110,52,35,C.orange,true);
  note(s,'上界使用允许子圈的乐观最小费用指派松弛。距上界是可能改进空间的上限，不是已知最优差距；当批最佳可行值取同例16法三种子最高实际U。上表先按几何/日/城汇总。');
 }

 // 19. Deployment result is separate from the locked scientific ranking.
 {
  const s=add('首次调用：编译复用缩短准备时间','缓存复用保持逐边热图分数一致；主16法排名仍采用原锁版流程',[BASE+'/maskco_followup_dev_20261120/startup/RESULTS.md']);
  chart(s,['原加载','编译缓存复用'],[{name:'首次进程至两张热图',values:[61.45,13.02],fill:C.blue}],70,140,655,350,{title:'训练例r101 · 中位墙钟时间（秒）',min:0,max:70,unit:10,format:'0.00',colors:[C.gray,C.blue]});
  text(s,'−78.81%',805,153,370,70,52,C.blue,true,'center',NUM);
  text(s,'首次热图中位耗时',800,229,375,43,25,C.navy,false,'center');
  table(s,[['首次60秒可交付','原流程','缓存复用'],['可行车队','3/6','6/6'],['启动至搜索中位秒','59.88','12.36']],760,308,445,170,[215,115,115],23,[1]);
  text(s,'一次性预编译65.05秒；两个固定掩码、六次进程测量，边分最大偏差为0。',75,531,1130,39,23,C.navy);
  text(s,'独立开发复核24终点：缓存版首60秒较ALNS +37.33 U，较免加载距离版 −3.53 U。',75,586,1130,31,20,C.gray);
 }

 // 20. Scientific conclusion.
 {
  const s=add('研究结论：完整方法的竞争力与机制证据','MASKCO掩码重构与经济分车在固定百客静态冷链任务上形成有效组合',src);
  text(s,'3 / 3',90,115,450,85,66,C.blue,true,'center',NUM);text(s,'前瞻来源平均外部排名第1',80,205,470,48,29,C.navy,true,'center');
  text(s,'26 / 26',690,115,470,85,66,C.blue,true,'center',NUM);text(s,'配送日、几何或城市进入前三',650,205,550,48,29,C.navy,true,'center');
  hline(s,85,286,1110,C.line,1);
  label(s,'完整方法',85,315,195,28,C.navy,true);text(s,'较ALNS三来源等权 +75.37 U  [43.76, 109.44]',300,310,890,46,29,C.ink);
  label(s,'原版消融',85,390,195,28,C.navy,true);text(s,'同权重直接比较：7/7开发几何改善',300,386,890,46,29,C.ink);
  label(s,'热图贡献',85,465,195,28,C.navy,true);text(s,'总体 +12.11 U，区间跨零；稳定门槛仅新XTW通过',300,461,900,46,27,C.ink);
  text(s,'适用范围：100客户、统一恒温与经济参数、固定在线预算；各对照训练条件分别报告。',85,560,1110,50,23,C.gray);
 }
}
