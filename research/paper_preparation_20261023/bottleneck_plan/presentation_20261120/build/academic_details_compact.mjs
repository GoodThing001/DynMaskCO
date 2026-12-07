function kit(s,c){
 const {shape,text,C,FONT,NUM}=c;
 const t=(v,x,y,w,h=32,z=23,col=C.ink,b=false,a='left',f=FONT)=>text(s,v,x,y,w,h,z,col,b,a,f);
 const ln=(x1,y1,x2,y2,col=C.line,width=1.2,dash=false,arrow=false)=>{const a=shape(s,x1,y1,.1,.1,'none'),b=shape(s,x2,y2,.1,.1,'none');const q=s.shapes.connect(a,b,{kind:'straight',line:{fill:col,width,style:dash?'dashed':'solid'},...(arrow?{tail:{type:'triangle',width:'sm',length:'sm'}}:{})});q.bringToFront();return q;};
 const node=(v,x,y,r=17,col=C.blue,fill=C.white)=>{shape(s,x-r,y-r,2*r,2*r,fill,col,'ellipse');t(v,x-r,y-r,2*r,2*r,r+3,col,true,'center',NUM);};
 const panel=(v,x,y,w)=>{t(v,x,y,w,33,24,C.navy,true);ln(x,y+43,x+w,y+43,C.line,.9);};
 const rect=(v,x,y,w,h,col=C.blue)=>{const q=shape(s,x,y,w,h,C.white,col);t(v,x+8,y+4,w-16,h-8,23,col,false,'center');return q;};
 return {t,ln,node,panel,rect,C,shape:(...a)=>shape(s,...a)};
}
function mix(a,b,t){const aa=a.slice(1).match(/../g).map(x=>parseInt(x,16)),bb=b.slice(1).match(/../g).map(x=>parseInt(x,16));return '#'+aa.map((v,i)=>Math.round(v+(bb[i]-v)*Math.max(0,Math.min(1,t))).toString(16).padStart(2,'0')).join('');}

export function drawTask(s,c){
 const {t,ln,node,panel,rect,C,shape}=kit(s,c);
 panel('(a) 单仓、多车与客户归属',70,112,650); panel('(b) 路线约束与决策变量',790,112,410);
 const pts=[[210,367],[325,224],[490,200],[631,283],[645,443],[468,514],[319,467],[361,347],[519,363]];
 const rs=[[0,1,2,3,0],[0,7,8,4,0],[0,6,5,0]],cols=[C.blue,'#477FA8','#B7653A'];
 rs.forEach((r,k)=>r.slice(1).forEach((v,j)=>ln(...pts[r[j]],...pts[v],cols[k],2.2,false,j===r.length-2)));
 pts.slice(1).forEach(([x,y],i)=>node(String(i+1),x,y,20,rs.findIndex(r=>r.includes(i+1))===0?C.blue:rs[1].includes(i+1)?'#477FA8':'#B7653A'));
 shape(pts[0][0]-19,pts[0][1]-19,38,38,C.navy,C.navy,'diamond');t('仓库',115,405,180,30,22,C.navy,true,'center');
 t('客户归属',790,188,170,33,25,C.navy,true);t('xᵢᵣ ∈ {0, 1}',985,188,200,33,25,C.blue,false,'left',c.NUM);
 t('访问顺序',790,243,170,33,25,C.navy,true);t('πᵣ = (i₁, …, iₙ)',985,243,220,33,25,C.blue,false,'left',c.NUM);
 t('到达 / 等待 / 服务',790,298,400,33,25,C.navy,true);
 ln(790,357,1200,357,C.line,1);
 [['容量','Σ mᵢ ≤ 20 t'],['时间窗','aᵢ ≤ tᵢ ≤ bᵢ'],['品质','qᵢ ≥ 0.8'],['覆盖','每个客户恰好服务一次']].forEach((r,i)=>{t(r[0],790,383+i*47,110,32,23,C.gray);t(r[1],925,383+i*47,275,32,23,C.ink,false);});
 t('空间结构示意',72,572,200,30,18,C.gray);t('100 客户，K ≤ 100，全部车辆回到原仓',282,570,440,33,22,C.navy);
}

export function drawObjective(s,c){
 const {t,ln,panel,C,shape}=kit(s,c);
 s.images.add({svg:c.formulas.objective,alt:'冷链车队总净效益目标函数',fit:'contain',position:{left:95,top:105,width:1090,height:78}});
 const xx=[240,638,1015],label=['品质折算交付价值','运输费用','制冷费用'],cols=[C.blue,'#477FA8','#B7653A'];
 xx.forEach((x,i)=>{ln(x-115,188,x+115,188,cols[i],3);t(label[i],x-160,202,320,35,24,cols[i],true,'center');});
 panel('(a) 品质随出库后历时下降',70,274,510);panel('(b) 等待同时影响品质与制冷',670,274,530);
 ln(140,522,540,522,C.gray,1.4,false,true);ln(140,522,140,354,C.gray,1.4,false,true);
 ln(145,368,525,488,C.blue,3);ln(140,488,535,488,C.gray,1,true);
 t('1.0',83,351,46,30,20,C.gray,false,'right',c.NUM);t('0.8',83,472,46,30,20,C.gray,false,'right',c.NUM);
 t('qᵢ',95,320,46,30,24,C.navy,false,'center',c.NUM);t('服务完成前历时',272,538,270,33,23,C.gray);
 t('qᵢ = 1 − k(T) · (tᵢˢ − tᵣᴰ)',190,334,360,32,23,C.blue,false,'left',c.NUM);
 const y=410,segs=[['行驶',150,C.blue],['等待',100,'#AFC3CF'],['服务',100,'#477FA8'],['回仓',135,'#B7653A']];
 let x=680;segs.forEach(([v,w,col])=>{shape(x,y,w,30,col);t(v,x,y+42,w,32,22,C.gray,false,'center');x+=w;});
 ln(680,514,1165,514,'#B7653A',1.4);ln(680,505,680,523,'#B7653A',1.4);ln(1165,505,1165,523,'#B7653A',1.4);
 t('车辆在途的全部时间计入制冷',685,540,490,33,23,'#B7653A',false,'center');
 t('T = 275 K，零阶衰减',182,579,370,30,21,C.gray);t('无固定车辆启用费',705,579,430,30,21,C.gray,false,'center');
}

export function drawModel(s,c){
 const {t,ln,panel,C,shape}=kit(s,c);
 panel('固定 MASKCO 编码器、解码器与边读出（结构示意）',70,111,1130);
 t('输入节点特征',70,175,235,32,24,C.navy,true);
 t('X ∈ ℝ¹⁰¹×¹⁶',70,216,235,40,28,C.blue,false,'center',c.NUM);
 for(let i=0;i<5;i++)for(let j=0;j<16;j++)shape(105+j*8.5,278+i*15,7.5,13,j<11?'#B9D4E2':'#EDF1F4');
 t('前11维任务与可见信息\n后5维恒零',65,373,240,61,21,C.gray,false,'center');
 const stacks=[{x:345,name:'编码器 ×16',sub:'Linear 16 → 256',color:C.blue},{x:675,name:'解码器 ×6',sub:'时步 + 残缺邻接偏置',color:'#477FA8'}];
 stacks.forEach(v=>{t(v.sub,v.x-42,184,270,38,21,C.gray,false,'center');for(let i=2;i>=0;i--)shape(v.x+i*7,258-i*7,186,102,C.white,v.color);t(v.name,v.x+9,270,168,40,25,v.color,true,'center');t('8 heads / d = 256',v.x+2,317,182,32,18,C.gray,false,'center',c.NUM);});
 ln(278,309,337,309,C.navy,1.7,false,true);ln(554,309,666,309,C.navy,1.7,false,true);ln(881,309,978,309,C.navy,1.7,false,true);
 t('MLP + RMSNorm',955,184,250,38,23,C.navy,true,'center');
 for(let i=0;i<7;i++)for(let j=0;j<7;j++)shape(1007+j*20,257+i*20,19,19,i===j?'#DCE3E8':mix('#EAF2F7','#0072B2',1-Math.abs(i-j)/7));
 t('S ∈ ℝ¹⁰¹×¹⁰¹',978,405,220,34,25,C.blue,false,'center',c.NUM);
 t('SwiGLU 隐层 768，冻结参数 19.13 M',330,392,610,36,22,C.gray,false,'center');
 ln(70,455,1200,455,C.line,1);
 s.images.add({svg:c.formulas.ce,alt:'训练目标为全体客户行的平均交叉熵',fit:'contain',position:{left:65,top:478,width:525,height:84}});
 s.images.add({svg:c.formulas.score,alt:'归一化嵌入内积与行softmax边概率',fit:'contain',position:{left:670,top:484,width:530,height:69}});
 t('每步遮20客，CE覆盖全部100个客户行',75,573,580,33,23,C.navy);
 t('对称 logits，在线使用行 log-softmax',670,573,530,33,23,C.navy);
}

export function drawSplit(s,c){
 const {t,ln,node,panel,C,shape}=kit(s,c);
 panel('(a) 给定访问序列与可行连续路线段',70,110,1130);
 const xs=[160,320,480,640,800,960,1120],y=340;
 const cols=[C.blue,'#477FA8','#B7653A'];
 for(let i=0;i<6;i++){t(String(i+1),220+i*160,179,50,40,25,cols[Math.floor(i/2)],true,'center',c.NUM);if(i<5)ln(280+i*160,199,365+i*160,199,C.gray,1.3,false,true);}
 t('客户',75,184,90,30,22,C.gray);
 const paths=[[0,1,406],[1,3,438],[2,5,406],[3,6,465],[0,3,495]];
 paths.forEach(([i,j,yy])=>{ln(xs[i],y+24,xs[i],yy,C.line,1);ln(xs[i],yy,xs[j],yy,C.line,1);ln(xs[j],yy,xs[j],y+24,C.line,1,false,true);});
 for(let i=0;i<3;i++){const a=xs[i*2],b=xs[i*2+2],yy=276;ln(a,y-24,a,yy,cols[i],2);ln(a,yy,b,yy,cols[i],2);ln(b,yy,b,y-24,cols[i],2,false,true);t(`U(${i*2+1},${i*2+2})`,a+60,235,200,33,25,cols[i],false,'center',c.NUM);}
 xs.forEach((x,i)=>node(String(i),x,y,24,C.navy));
 t('分车状态',70,369,128,34,21,C.gray);t('j = 已完成分车的前 j 位客户',750,504,450,31,21,C.gray,false,'right');
 shape(70,552,1130,1,C.navy);
 t('F(j) = maxᵢ { F(i) + U(i+1,…,j) }',80,568,740,43,32,C.blue,false,'left',c.NUM);
 t('F(0) = 0，仅枚举可行段',835,572,360,37,23,C.ink,false,'right');
}

export function drawDataFlow(s,c){
 const {t,ln,panel,C,shape}=kit(s,c);
 const cols=[70,460,850];
 ['(a) 学习与历史开发','(b) 锁版主验证','(c) 低重叠复核'].forEach((v,i)=>panel(v,cols[i],112,350));
 const lines=[['VRPTWQ–Solomon','Hülagü et al., Transp. Sci., 2026','56 原始 → 47 可行 / 4 几何','f0 训练 38 例 / 2 几何','冻结 f0_r0 / 1,440 更新'],['丹麦 + XTW + GH','公开原件，固定配送映射','5 + 10 + 12 = 27 例','5 + 10 + 5 = 20 个几何','13 法 × 3 种子 = 1,053 终点'],['XTW 低重叠十例','CVRPLIB, XTW release 2026','保留原 7 例 + 新增 3 例','至多 8/100 客户位置曾出现','新增 117 个配对终点']];
 lines.forEach((ls,k)=>{t(ls[0],cols[k],179,350,40,27,C.blue,true);t(ls[1],cols[k],223,350,52,19,C.gray);ln(cols[k],298,cols[k]+350,298,C.line,1);for(let i=2;i<5;i++)t(ls[i],cols[k],324+(i-2)*66,350,46,23,i===4?C.navy:C.ink,i===4);});
 ln(70,555,1200,555,C.navy,1);
 t('按“种子 → 同几何时窗变体 → 来源内几何”等权汇总',70,571,1130,38,26,C.navy,false,'center');
}

export function drawDataSelection(s,c){
 const {t,ln,panel,C}=kit(s,c);
 const data=[['丹麦 PDPCDPG-D100','Nisyrios, Mendeley Data V2 (2026)','底座：Wen et al., JORS (2009)','a–e 五个母实例的100请求补集','m → km，33托盘映射20吨','5 例 / 5 几何'],['XTW-p100','CVRPLIB / Uchoa et al. (2026)','底座：X系列，EJOR (2017)','官方固定十例，原仓与前100客','按容量比例映射20吨','10 例 / 10 几何'],['GH800-p100','SINTEF / Homberger–Gehring','INFOR (1999), EJOR (2005)','六类各前两例，原仓与前100客','保留几何、时窗与服务信息','12 例 / 5 几何']];
 data.forEach((d,k)=>{const x=70+k*390;panel(`(${String.fromCharCode(97+k)}) ${d[0]}`,x,111,350);t(d[1],x,181,350,48,20,C.blue,true);t(d[2],x,234,350,44,19,C.gray);ln(x,300,x+350,300,C.line,1);t('固定选取',x,322,350,31,22,C.navy,true);t(d[3],x,365,350,70,22,C.ink);t(d[4],x,444,350,57,22,C.ink);t(d[5],x,533,350,41,30,C.blue,true);});
 t('统一100客户、20吨和静态配送评价，来源、版本与选取规则保留可追溯性',70,586,1130,30,22,C.gray);
}

export function drawProtocol(s,c){
 const {t,ln,panel,C,shape}=kit(s,c);
 panel('(a) 配对实验矩阵',70,111,595);panel('(b) 统一计算与独立评价',745,111,455);
 const x=155,y=217,sw=17,sh=18;
 for(let i=0;i<13;i++)for(let j=0;j<27;j++)shape(x+j*sw,y+i*sh,sw-2,sh-2,i===0?C.blue:i<4?'#BFD7E5':'#E4EBEF');
 t('13 方法 × 27 案例 × 3 种子',70,487,595,40,30,C.navy,true,'center');
 t('1,053 个终点',70,544,595,54,43,C.blue,true,'center',c.NUM);
 t('每格均从共同可行初解开始',70,173,595,33,22,C.gray);
 ['单物理核，60 秒在线预算','前向、重构、搜索均计时','权重加载单列','30,899 条路线独立复算'].forEach((v,i)=>{t(String(i+1).padStart(2,'0'),745,199+i*83,53,36,25,C.blue,true,'left',c.NUM);t(v,815,197+i*83,385,40,24,C.ink);ln(815,249+i*83,1200,249+i*83,C.line,.7);});
 t('搜索种子 33001 / 33002 / 33003',745,558,455,37,22,C.gray);
}

export function drawComparators(s,c){
 const {t,ln,panel,C,shape}=kit(s,c);
 panel('(a) 候选解生成机制',70,112,620);panel('(b) 冷链接入与一致评价',790,112,410);
 const rows=[['ALNS / VNS','破坏修复、邻域移动'],['NDS-Econ','学习移除 + 经济重建'],['AM / POMO','自回归构造与多起点搜索'],['DeepACO / CaR','学习启发式与约束处理']];
 rows.forEach((r,i)=>{t(r[0],70,196+i*94,260,38,26,C.blue,true);t(r[1],350,196+i*94,340,38,23,C.ink);ln(70,251+i*94,690,251+i*94,C.line,.8);});
 t('共同目标',790,194,410,37,25,C.navy,true);t('品质价值 − 里程费用\n− 制冷费用',790,237,410,74,25,C.blue);
 t('硬约束',790,325,410,37,25,C.navy,true);t('容量 / 时窗 / 品质\n覆盖 / 回仓 / 合法时刻',790,372,410,83,24,C.ink);
 ln(790,484,1200,484,C.navy,1);t('同核 60 秒终点 + 独立路线重放',790,512,410,78,25,C.navy,true);
}

export function drawStoredHeatmap(s,c,data){
 const {t,ln,C,shape}=kit(s,c),ids=data.selected_customer_ids;
 const a=data.arms.broad.matrix,b=data.arms.narrow.matrix,delta=a.map((r,i)=>r.map((v,j)=>v==null?null:b[i][j]-v));
 const finite=[...a.flat(),...b.flat()].filter(Number.isFinite),lo=Math.min(...finite),hi=Math.max(...finite),dm=Math.max(...delta.flat().filter(Number.isFinite).map(Math.abs));
 const xs=[108,500,892],y=234,d=26;
 const titles=['(a) 区域内遮蔽 28 客','(b) 区域内遮蔽 12 客','(c) 上下文引起的分数差'];
 [a,b,delta].forEach((m,k)=>{t(titles[k],xs[k]-40,115,355,42,24,C.navy,true,'center');t(k<2?'同一网络、同一客户子集':'Δ logit = (b) − (a)',xs[k]-25,163,325,34,21,C.gray,false,'center');ids.forEach((id,j)=>t(String(id),xs[k]+j*d,y-31,d,26,15,C.gray,false,'center',c.NUM));ids.forEach((id,i)=>{t(String(id),xs[k]-35,y+i*d,28,d,15,C.gray,false,'right',c.NUM);m[i].forEach((v,j)=>{let fill='#E6E8EB';if(v!==null)fill=k===2?(v>0?mix('#FAFAFA','#B94F43',v/dm):mix('#FAFAFA','#2B69A0',-v/dm)):mix('#F4F8FC','#1D5E94',(v-lo)/(hi-lo));shape(xs[k]+j*d,y+i*d,d,d,fill);});});});
 const bars=[{x:265,w:385,l:lo,h:hi,diff:false},{x:914,w:218,l:-dm,h:dm,diff:true}];
 bars.forEach(v=>{for(let i=0;i<80;i++){const q=i/79,fill=v.diff?(q<.5?mix('#2B69A0','#FAFAFA',q*2):mix('#FAFAFA','#B94F43',(q-.5)*2)):mix('#F4F8FC','#1D5E94',q);shape(v.x+i*v.w/80,541,v.w/80+.1,13,fill);}t(v.l.toFixed(2),v.x-60,561,110,30,18,C.gray,false,'center',c.NUM);t(v.h.toFixed(2),v.x+v.w-50,561,110,30,18,C.gray,false,'center',c.NUM);if(v.diff){const mid=v.x+v.w/2;ln(mid,539,mid,557,C.gray,.8);t('0',mid-20,561,40,30,18,C.gray,false,'center',c.NUM);}});
 t('原始对称边 logit（共同色标）',255,591,450,30,21,C.gray,false,'center');t('蓝负白零朱红正；灰格自连接',868,591,330,30,21,C.gray,false,'center');
}
