const C={bg:'#F4F2EA',ink:'#203C39',dark:'#123C38',green:'#1F7367',mint:'#D4E7DE',rust:'#A45537',gray:'#64736D',line:'#CBD4CC',white:'#FFFFFF'};
function text(s,t,x,y,w,h,size=22,color=C.ink,bold=false){return s.shapes.add({geometry:'textbox',position:{left:x,top:y,width:w,height:h},fill:'none',line:{fill:'none',width:0},text:{text:t,style:{typeface:'Microsoft YaHei',fontSize:size,color,bold,insets:0,verticalAlignment:'top'}}});}
function rect(s,x,y,w,h,fill){return s.shapes.add({geometry:'rect',position:{left:x,top:y,width:w,height:h},fill,line:{fill:'none',width:0}});}
function line(s,x,y,w,h,color=C.line,width=2){return s.shapes.add({geometry:'line',position:{left:x,top:y,width:w,height:h},fill:'none',line:{fill:color,width,style:'solid'}});}
function dot(s,x,y,label,color=C.green){let a=s.shapes.add({geometry:'ellipse',position:{left:x,top:y,width:36,height:36},fill:color,line:{fill:'none',width:0}});text(s,label,x,y+5,36,26,17,C.white,true).text.alignment='center';return a;}
function base(p,title,n,note){let s=p.slides.add();s.background.fill=C.bg;text(s,title,52,35,1170,62,36,C.dark,true);text(s,note,52,676,1090,25,14,C.gray);text(s,String(n).padStart(2,'0')+' / 10',1145,676,90,24,15,C.gray);return s;}
function table(s,values,x,y,width,height,widths,size=20){const t=s.tables.add({rows:values.length,columns:values[0].length,left:x,top:y,width,height,values,columnWidths:widths});t.borders.assign({fill:C.line,width:1,style:'solid'});for(let i=0;i<values.length;i++){for(let j=0;j<values[0].length;j++){const c=t.getCell(i,j);c.fill=i===0?C.dark:(i%2?C.white:'#EAF0E9');c.text.style={fontSize:size,typeface:'Microsoft YaHei',bold:i===0,color:i===0?C.white:C.ink,insets:9,verticalAlignment:'middle'};}}return t;}
function chart(s,cats,series,x,y,w,h,opts={}){return s.charts.add('bar',{position:{left:x,top:y,width:w,height:h},categories:cats,series,barOptions:{direction:'column',grouping:'clustered',gapWidth:70},hasLegend:series.length>1,legend:{position:'bottom',textStyle:{fontSize:17,fill:C.ink}},chartFill:C.bg,plotAreaFill:C.bg,xAxis:{tickLabelPosition:'low',textStyle:{fontSize:17,fill:C.ink},line:{fill:C.line,width:1}},yAxis:{textStyle:{fontSize:16,fill:C.gray},majorGridlines:{fill:C.line,width:1},numberFormatCode:'0'},dataLabels:{showValue:true,numberFormatCode:'0.0',position:'outEnd',textStyle:{fontSize:17,fill:C.ink,bold:true}},...opts});}
const root='D:/PyCharm_/MASKCO-Main/';
const bp=root+'research/paper_preparation_20261023/bottleneck_plan/';
export async function build({presentation,input}){
for(const n of input.numbers){
if(n===2){const s=base(presentation,'业务模型：最大化全部车辆的交付净效益',2,'冻结模型 publication_model_v1 · U为归一化费用单位；品质阈值为研究条件。');
rect(s,52,117,1176,102,C.mint);text(s,'max  N(R) = Σᵢ P mᵢ qᵢ − c_d Σᵣ Dᵣ − c_r Σᵣ(tᵣ_return − dᵣ)',72,137,1130,42,28,C.dark,true);text(s,'等价最小化  品质折损 ＋ 距离费 ＋ 制冷费；同一批全覆盖下满品质价值为常数。',72,182,1120,30,21,C.ink);
text(s,'品质与时间口径',52,248,560,34,26,C.green,true);text(s,'qᵢ = 1 − κ(T) × (客户完成服务时刻 − 本车出库时刻)\n温度固定275 K；κ = 1.848×10⁻⁴ min⁻¹；qᵢ ≥ 0.8。\n规范出库取给定有向路线的最晚可行出库时刻。\n连续等待、服务及空载回仓均计入制冷时间。',52,295,550,155,22);
table(s,[['参数','冻结取值'],['客户／容量','100人／20,000 kg'],['时域／速度','1,440 min／1 km·min⁻¹'],['价值／距离费','P = 5/3 U·kg⁻¹；c_d = 1 U·km⁻¹'],['制冷／启用费','c_r = 0.0972 U·车⁻¹·min⁻¹；启用费0']],637,247,590,249,[175,415],19);
text(s,'硬约束',52,471,540,32,26,C.green,true);text(s,'每客恰好一次；不拆单；容量、服务开始时窗、\n最低品质、按时回仓；K≤100，每车一趟。',52,515,555,67,22);
line(s,680,566,490,0,C.green,3);dot(s,665,548,'出');dot(s,867,548,'客');dot(s,1150,548,'仓');text(s,'dᵣ',670,594,80,30,19);text(s,'完成服务',840,594,130,30,19);text(s,'回仓',1143,594,70,30,19);text(s,'本车出库后的年龄',790,518,290,28,21,C.green,true);
s.speakerNotes.text='冻结定义与数值来源：'+root+'C-VRP_Cold-chainVehicleRoutingProblem/configs/static_delivery/publication_model_v1.json。品质量为运输保持率，年龄起于各自路线出库，不能用绝对服务时刻代替。U是相对经济校准单位，不是实测人民币利润。不单独再扣已在q中反映的品质损失。示意时间线不表示实际路线记录。';}
if(n===3){const s=base(presentation,'基础MASKCO：学习连接偏好，严格评价决定收益',3,'基础检查点 f0_r0 · 训练种子2000 · 1440步终点；本次TAIL_LABELLED新增训练0次。');
const xs=[52,357,662,967],titles=['部分解与客户特征','冻结MASKCO热图','候选重建与Split','严格评价＋独立审计'];titles.forEach((t,i)=>{rect(s,xs[i],130,260,86,i%2?C.mint:C.dark);text(s,t,xs[i]+13,152,234,48,23,i%2?C.dark:C.white,true);if(i<3)text(s,'→',xs[i]+270,151,30,45,30,C.green,true);});
text(s,'训练损失：客户行交叉熵',52,252,580,36,27,C.green,true);rect(s,52,303,564,110,C.white);text(s,'L_CE = − Σᵢ wᵢ Σⱼ yᵢⱼ log pθ(j|i) / Σᵢ wᵢ',68,326,535,50,25,C.dark,true);text(s,'y来自同折已审计教师解；客户行有权重，\n学习被遮蔽结构的连接分布。',52,440,560,64,22);text(s,'模型规模  16＋6层／256维／8头\n优化器  AdamW，lr=wd=10⁻⁴，梯度裁剪1\n训练配方  batch1、mask20、1,440次更新',52,538,560,94,21);
text(s,'在线搜索：以真实净效益择优',665,252,560,36,27,C.green,true);text(s,'基础搜索使用随机remove10、热图top8和\n严格遗憾重建，C执行规范顺序的经济Split。\n\n只有完整可行解严格改善超过10⁻⁷ U，\n且在截止前完成独立审计，才更新incumbent。',665,307,560,185,23);rect(s,665,532,562,99,C.mint);text(s,'训练CE下降 ≠ 净效益提高\nTAIL_LABELLED是冻结主干上的组合优化模块，\n本批证据不证明新增学习贡献。',681,548,530,76,21,C.dark,true);
s.speakerNotes.text='源码：'+root+'C-VRP_Cold-chainVehicleRoutingProblem/scripts/static_profit/profit_neural.py，第93—97行实现加权客户行交叉熵；训练和推理配方见scripts/static_profit/README.md与锁定检查点目录。交叉熵是训练代理损失，主要实验指标是60秒净效益。原模型作者算法和本项目适配分开陈述。';}
if(n===4){const s=base(presentation,'数据与公平比较：独立几何和重复种子分开计数',4,'两批采用相同冻结业务评价；跨批只解释差异，不拼接分数或当作同批配对。');
table(s,[['批次','数据身份','规模与种子','统计单位'],['原R／RC开发批','fold0/train；R 23例、RC 15例','38×2种子×5臂＝380','38时窗实例；仅2套空间'],['XTW-n101迁移','公开XTW派生；一个新空间','1×10种子×5臂＝50','1个空间；10次搜索重复'],['XTW多几何派生','10个源空间，固定100客户投影','10×5种子×5臂＝250','10个新派生空间']],52,117,1176,200,[210,360,330,276],20);
text(s,'XTW的固定映射',52,329,560,34,26,C.green,true);text(s,'mᵢ = 原始需求ᵢ × 20000/Q\n坐标、窗口、服务时长 × 1440/H\nn101：Q=634，H=3498；新批用各源Q/H。\n采用精确欧氏距离；物理单位为派生标定，\n并非实测冷链或原XTW标准成绩。',52,375,565,165,22);
text(s,'同时间与硬件合同',671,329,560,34,26,C.green,true);text(s,'所有臂同机、同一逻辑CPU、单线程。\n神经臂使用共享RTX 5090，ALNS禁GPU。\n加载/JIT单列；初始化、前向、修复、审计\n均在搜索时钟内，每单元独立随机流和缓存。',671,375,550,146,22);
rect(s,52,571,1176,62,C.mint);text(s,'统计顺序  种子内配对 → 每实例平均 → 几何内等权；R/RC再两几何等权。',70,587,1140,34,24,C.dark,true);
s.speakerNotes.text='数据来源：冻结publication_model_v1.json；https://github.com/SelinHulagu/vrptwq-solomon-instances；https://galgos.inf.puc-rio.br/cvrplib/index.php/en/vrptw。原R/RC批种子8801、8802；XTW种子8900—8909。原XTW距离逐边取整、目标车辆数优先，与本派生冷链目标不同。许可和原件证据：'+bp+'tail_labelled_geometry_confirmation_20261111/source_file_review01/REPORT.md。';}
if(n===5){const s=base(presentation,'TAIL_LABELLED：把局部客户分配与有向顺序联合求解',5,'锁定域：每组≤13客，新路线≤10客；保留原可行路线，不为车辆数另加惩罚。');
const xs=[52,357,662,967],labels=['已审计C55完整解','选相邻2／3条原路线','保序交织＋路线覆盖','严格评价并审计接受'];labels.forEach((t,i)=>{rect(s,xs[i],122,260,92,i===2?C.dark:C.mint);text(s,t,xs[i]+14,144,232,56,22,i===2?C.white:C.dark,true);if(i<3)text(s,'→',xs[i]+270,145,30,40,28,C.green,true);});
text(s,'保持各原路线内部相对次序，允许跨路线交织；两路线组可重组为1—3车，三路线组为2—4车。',52,236,1174,54,22);
table(s,[['方法','60秒内的实际安排','所隔离的作用'],['C60','MASKCO＋规范经济Split，60秒','基础搜索参照'],['PAIR','本臂C55＋两路线保序联合覆盖尾段','限制局部来源为两条'],['TRIPLE','本臂C55＋两／三路线联合覆盖，无支配','三路线候选域'],['LABELLED','与TRIPLE同域，增加规范出库前缀支配','支配规则与枚举尝试'],['ALNS','冻结自适应大邻域搜索60秒','非神经同批强基线']],52,309,1176,272,[175,615,386],20);
text(s,'55 s',1091,587,70,24,18,C.gray);text(s,'60 s',1178,587,60,24,18,C.gray);rect(s,52,614,1078,14,C.green);rect(s,1130,614,98,14,C.rust);text(s,'本单元独立基础轨迹',55,636,800,25,18,C.gray);text(s,'尾段≤5秒',1128,636,102,24,18,C.rust,true);
s.speakerNotes.text='实际执行来源：'+bp+'fixed_count_regroup_20261110/round13_native_online/plan.json、native_tail.py、round12_native/regroup.cpp；XTW实际入口复用相同算法。尾段500,000原生前缀/单元，最多8次接受。55秒后提前结束自然返回，不睡眠凑满60秒；C60/ALNS仍使用完整60秒计分上限。各臂前缀轨迹独立，不免费复用其他臂结果。';}
if(n===6){const s=base(presentation,'开发结果：R与RC均有稳定的60秒净效益改善',6,'主表为LABELLED减各同批对照，单位U；先每实例平均两个种子。');
chart(s,['C60','PAIR','TRIPLE','ALNS'],[{name:'RC',values:[49.07872,15.35027,.42928,198.71],fill:C.green},{name:'R',values:[41.54,8.83,3.98,145.84],fill:C.rust}],52,127,730,348,{yAxis:{min:0,max:240,majorUnit:60,textStyle:{fontSize:16,fill:C.gray},majorGridlines:{fill:C.line,width:1}}});
text(s,'38 / 38',848,146,350,72,54,C.green,true);text(s,'相对C60，所有实例平均改善',850,221,348,65,23);text(s,'两几何等权\n相对C60  +45.31 U\n相对ALNS  +172.28 U',850,326,350,119,27,C.dark,true);
table(s,[['几何','相对C60均值','改善实例','最差实例','两种子均值'],['RC','+49.08','15 / 15','+5.23','+59.17 / +38.99'],['R','+41.54','23 / 23','+5.11','+47.02 / +36.05']],52,506,1176,135,[130,220,210,210,406],21);
s.speakerNotes.text='精确值与各实例见'+bp+'fixed_count_regroup_20261110/round13_native_online/summary.json、by_instance.csv、by_seed.csv。完整性与预定开发门槛通过，DEVELOPMENT_CANDIDATE。两个几何都是原开发数据，不能把38个时窗变体解释为38个独立空间。TAIL_LABELLED相对TRIPLE效应较小，不能过度归因于支配。';}
if(n===7){const s=base(presentation,'机制解释：少损品质带来收益，支配减少枚举但未提速',7,'正柱表示对净效益的贡献，负柱表示额外费用；金额变化相对C60。');
chart(s,['品质折损减少','距离费变化','制冷费变化','最终净增益'],[{name:'RC',values:[141.76386,-84.19974,-8.4854,49.07872],fill:C.green},{name:'R',values:[68.08,-23.27,-3.28,41.54],fill:C.rust}],52,128,741,330,{yAxis:{min:-120,max:180,majorUnit:60,textStyle:{fontSize:16,fill:C.gray},majorGridlines:{fill:C.line,width:1}}});
text(s,'改变路线结构',846,136,360,34,27,C.green,true);text(s,'RC平均增加0.50辆，R增加0.28辆。\n更早交付的品质收益抵消额外运输费。\n\n三条原路线改变组贡献已接受尾段收益\nRC 61.0% ／ R 55.6%。',846,184,363,185,22);
table(s,[['固定同状态支配消融','关闭支配','开启支配','解释'],['304组同域目标','完全一致','完全一致','结果等价'],['原生前缀尝试','5,268,135','4,105,320','减少22.07%'],['核函数累计实耗','2.280 s','3.685 s','增加至1.62倍']],52,495,1176,150,[338,225,225,388],20);
s.speakerNotes.text='来源：'+bp+'fixed_count_regroup_20261110/PAPER_EVIDENCE.md、round13_native_online/accepted_components.csv、round14_mechanism/ROUND.md。接受组局部增益不能相加当60秒相对独立C60端点差。304组目标一致支持已核查固定域，不能宣称全VRP最优。前缀支配利用相同客户集合和末站下的T、H、L及加权年龄折线Q(d)共同判断，条件见CANONICAL_PREFIX_DOMINANCE.md。';}
if(n===8){const s=base(presentation,'XTW新几何：优于C60，但PAIR与ALNS更好',8,'单新几何、10种子、50/50审计完成；结论 COMPLETE / STOP_FIXED_RECIPE_THIS_CASE。');
chart(s,['C60','PAIR','TRIPLE','ALNS'],[{name:'LABELLED−对照',values:[193.57432,-138.42285,6.75285,-98.82070],fill:C.green,points:[{idx:1,fill:C.rust},{idx:3,fill:C.rust}]}],52,132,710,337,{yAxis:{min:-200,max:250,majorUnit:50,textStyle:{fontSize:16,fill:C.gray},majorGridlines:{fill:C.line,width:1}}});
text(s,'相对C60的正向收益仍成立',812,137,410,35,25,C.green,true);text(s,'均值 +193.57 U，9/10种子改善。\n少1.2辆、往返仓减少479.66 km；\n距离＋制冷节省378.54 U，\n抵消品质损失增加184.96 U。',812,185,406,133,22);
text(s,'完整门槛未通过',812,350,405,34,25,C.rust,true);text(s,'最差C60配对 −26.66 U，低于−25。\nPAIR在10/10种子领先LABELLED。\n相对ALNS仅2/10种子改善。',812,395,405,110,22);
table(s,[['LABELLED相对','净效益ΔU','品质损失ΔU','距离费ΔU','制冷费ΔU'],['C60','+193.57','+184.96','−345.00','−33.53'],['ALNS','−98.82','−473.25','+523.44','+48.64']],52,535,1176,112,[280,224,224,224,224],20);
s.speakerNotes.text='来源：'+bp+'xtw_n101_tail_labelled_case_20261111/attempt02/summary.json、paired_by_seed.csv、RESULTS.md。XTW中PAIR尾段自身均值增益345.447 U，LABELLED214.418 U；各臂自己的55秒状态不同，不能当同输入速度比较。原开发通过身份保留；该迁移案例停止身份保留，不能以PAIR事后替换锁定主方法。';}
if(n===9){const s=base(presentation,'现有证据能支持什么：方法机制明确，迁移范围待确认',9,'通过开发门槛不等同统计显著性；新增学习贡献、广泛泛化及全局最优尚未建立。');
table(s,[['证据层','已得到的结果','可支持的表述'],['数学与固定状态','规范出库支配条件；304组目标一致','限定条件与有限候选域中的机制'],['60秒开发比较','380/380，R/RC 38例全部改善','两套既有空间上的同时间增益'],['单新几何迁移','50/50；胜C60，负于PAIR与ALNS','有效性依赖几何与成本权衡'],['审计与复现','完整原件、费用分池、逐记录对账','结果可追溯，不构成跨几何性能证明']],52,128,1176,245,[220,470,486],20);
text(s,'可写的核心贡献',52,410,560,36,27,C.green,true);text(s,'规范出库＋等待释放＋线性品质折损下的\n前缀支配，嵌入多路线保序分配与覆盖。\n\n跨路线交换、Split、局部覆盖已有研究基础；\n创新需落在本模型的状态、证明及受控证据。',52,455,558,163,22);
text(s,'执行与费用摘要',683,410,545,36,27,C.green,true);text(s,'R/RC完整批  22,939.007 s\n后审计  18,382状态／675,717路线复算\nXTW最终累计借记  5,781.434 / 12,600 s\n含有依据的保守扣账，累计实耗仍UNKNOWN。',683,455,545,146,22);
s.speakerNotes.text='方法来源与审计：'+bp+'fixed_count_regroup_20261110/PAPER_EVIDENCE.md；XTW最终费用以attempt02/delivery_close.json为准，而非早期summary中未含最终报告的值。先验工作包括Taillard等跨路线交换https://doi.org/10.1287/trsc.31.2.170，Toffolo等分配与顺序联合优化https://arxiv.org/abs/1803.06062，Hülagü等易腐品路线精确求解https://doi.org/10.1287/trsc.2025.0262。';}
if(n===10){const s=base(presentation,'下一步：固定方法，补充多个未用空间的同批证据',10,'新多几何协议已获授权；最终状态与本页需按本次执行原件更新。');
rect(s,52,128,1176,89,C.dark);text(s,'10个公开XTW源空间 × 5个种子 × 5臂 = 250项',72,149,1130,43,31,C.white,true);
table(s,[['环节','预先固定的内容'],['数据派生','未用XTW空间；保留仓库及最小ID的100客；20000/Q与1440/H映射'],['同批比较','C60、PAIR、TRIPLE、LABELLED、ALNS；同机、独立60秒'],['统计与门槛','每几何先平均种子，再几何等权；报告稳定性与完整费用构成'],['保护与交付','独立25,200秒；不调参、不补跑；失败停止并回收已有原件']],52,248,1176,242,[190,986],21);
text(s,'多几何准入',60,540,220,34,25,C.green,true);text(s,'→',291,540,34,34,27,C.green,true);text(s,'单次配对执行',345,540,240,34,25,C.green,true);text(s,'→',590,540,34,34,27,C.green,true);text(s,'独立审计回收',645,540,240,34,25,C.green,true);text(s,'→',889,540,34,34,27,C.green,true);text(s,'按锁定门槛结论',949,540,280,34,25,C.green,true);
text(s,'论文主线以“可解释的品质—运输权衡及适用边界”为中心；正负结果保留，正式测试保持关闭。',52,609,1170,45,23,C.dark,true);
s.speakerNotes.text='本页计划源：'+bp+'tail_labelled_xtw_multigeometry_20261111/README.md和PROTOCOL.md。用户在2026-11-11明确批准公开多几何派生任务。未用几何不含已暴露XTW-n101；对源客户投影、单位映射、随机种子、方法和门槛须先于数值访问锁定。实际后续结果需在完成或停止后更新状态，不能预写正向结论。';}
}
return {slides:presentation.slides.items.length};
}
