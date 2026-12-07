function kit(s,c){
  const {C}=c;
  const t=(str,x,y,w,h=32,size=24,color=C.ink,bold=false,align='center',family=c.FONT)=>c.text(s,str,x,y,w,h,size,color,bold,align,family);
  const sh=(x,y,w,h,fill='none',line='none',geom='rect')=>c.shape(s,x,y,w,h,fill,line,geom);
  const point=(x,y)=>sh(x-.4,y-.4,.8,.8);
  const path=(pts,color=C.navy,width=2,arrow=true,dash=false)=>{
    for(let i=1;i<pts.length;i++){
      const a=pts[i-1],b=pts[i],dx=b[0]-a[0],dy=b[1]-a[1];
      const horizontal=Math.abs(dx)>=Math.abs(dy);
      const edge=s.shapes.connect(point(...a),point(...b),{
        kind:'straight',fromSide:horizontal?(dx>=0?'right':'left'):(dy>=0?'bottom':'top'),
        toSide:horizontal?(dx>=0?'left':'right'):(dy>=0?'top':'bottom'),
        line:{fill:color,width,style:dash?'dashed':'solid'},
        ...(arrow&&i===pts.length-1?{tail:{type:'triangle',width:'med',length:'med'}}:{})
      });
      edge.bringToFront();
    }
  };
  const dot=(id,x,y,r=12,color=C.blue,fill=C.white)=>{
    sh(x-r,y-r,r*2,r*2,fill,color,'ellipse');
    if(id!==null)t(String(id),x-r-2,y-r-2,2*r+4,2*r+4,19,color,true,'center',c.NUM);
  };
  const coords=[[.5,.50],[.08,.13],[.40,.04],[.92,.15],[.88,.73],[.48,.95],[.08,.80]];
  const graph=(x,y,w,h,{variant=0,masked=false,selected=false,muted=false,labels=true}={})=>{
    const p=coords.map(([a,b])=>[x+a*w,y+b*h]);
    const routes=variant===1?[[0,1,6,0],[0,2,3,0],[0,4,5,0]]:
      variant===2?[[0,1,2,3,0],[0,6,5,4,0]]:[[0,1,2,0],[0,3,4,0],[0,5,6,0]];
    const cs=[C.blue,'#477FA8','#B7653A'];
    routes.forEach((route,j)=>{
      for(let i=1;i<route.length;i++){
        const a=route[i-1],b=route[i];
        const missing=masked&&(a===2||b===2||a===4||b===4);
        path([p[a],p[b]],muted?'#CBD5DE':missing?'#A9B8C5':cs[j],missing?1.5:2.1,false,missing);
      }
    });
    p.forEach(([xx,yy],i)=>{
      if(i===0){sh(xx-9,yy-9,18,18,C.navy,C.white);}
      else dot(labels?i:null,xx,yy,labels?12:8,masked&&(i===2||i===4)?C.gray:muted?'#8D9EAC':C.navy,masked&&(i===2||i===4)?'#F3F6F8':C.white);
    });
    if(selected){
      path([[x-7,y-7],[x+w+8,y-7],[x+w+8,y+h+8],[x-7,y+h+8],[x-7,y-7]],'#BCCBD6',1,false,true);
    }
    return p;
  };
  const heat=(x,y,cell=17,n=6)=>{
    const palette=['#F2F6FA','#DCEAF3','#BDD9E9','#7AB5D3','#3A91BE','#096A9C'];
    const v=[[0,5,2,1,0,3],[5,0,4,1,2,1],[2,4,0,5,1,0],[1,1,5,0,4,2],[0,2,1,4,0,5],[3,1,0,2,5,0]];
    for(let i=0;i<n;i++)for(let j=0;j<n;j++)sh(x+j*cell,y+i*cell,cell-.8,cell-.8,palette[v[i%6][j%6]]);
    return [x+n*cell/2,y+n*cell/2];
  };
  const net=(x,y,w=54,h=64)=>{
    const columns=[[0,.25,.5,.75,1],[.12,.38,.62,.88],[.25,.5,.75]];
    const ps=columns.map((ys,i)=>ys.map(v=>[x+w*i/2,y+v*h]));
    for(let i=1;i<ps.length;i++)for(const a of ps[i-1])for(const b of ps[i])path([a,b],'#A5BED0',.9,false);
    ps.flat().forEach(([a,b])=>dot(null,a,b,3.6,C.blue,C.white));
  };
  const sequence=(ids,x,y,step=41,colors=null,r=12)=>{
    for(let i=1;i<ids.length;i++)path([[x+(i-1)*step+r,y],[x+i*step-r,y]],'#A5B5C2',1.4,true);
    ids.forEach((id,i)=>dot(id,x+i*step,y,r,colors?.[i]||C.navy));
  };
  const panel=(str,x,y,w,color=C.navy)=>{t(str,x,y,w,34,25,color,true,'left');};
  return {t,sh,path,dot,graph,heat,net,sequence,panel};
}

export function drawFramework(s,c){
  const {C}=c,{t,sh,path,graph,heat,net,sequence,panel}=kit(s,c);
  t('当前可行车队 Sₜ',76,119,210,37,25,C.navy,true);
  t('局部掩码 S̃ₜ',314,119,210,37,25,C.navy,true);
  t('冻结 MASKCO',561,119,200,37,25,C.navy,true);
  t('保留最佳可行车队',995,119,205,37,24,C.navy,true);
  graph(84,180,190,132);
  graph(326,180,190,132,{masked:true});
  net(558,197,48,65);heat(639,177,20);
  graph(996,180,190,132,{variant:1});
  path([[285,247],[314,247]],C.navy,2.4);
  path([[527,247],[547,247]],C.navy,2.4);
  path([[611,228],[628,228]],C.blue,2.1);
  t('遮蔽 40 客，保留其余邻接',291,326,268,32,21,C.gray);
  t('一次预测得到边分数 H',557,306,215,32,21,C.blue);
  t('■ 仓库　○ 客户',78,326,206,32,20,C.gray);
  t('机制示意',811,121,140,30,20,C.gray);
  path([[760,236],[790,236],[790,363],[279,363],[279,376]],C.blue,2.1);
  path([[790,363],[760,363],[760,376]],C.blue,2.1);
  panel('(a) 多候选经济重插',83,382,390,'#477FA8');
  panel('(b) 访问顺序与经济分车',545,382,410,'#B7653A');
  sh(82,421,384,1,C.line);sh(545,421,384,1,C.line);
  const xs=[111,240,369];
  ['距离','原热图','校准热图'].forEach((name,j)=>{
    t(name,xs[j]-15,435,116,29,21,j===0?C.gray:'#477FA8',true);
    for(let r=0;r<2;r++){
      const yy=477+r*36;
      path([[xs[j],yy],[xs[j]+26,yy-7],[xs[j]+55,yy+5],[xs[j]+81,yy]],r===0?C.blue:'#477FA8',1.9,false);
      [0,26,55,81].forEach((v,k)=>sh(xs[j]+v-2.5,yy+(k===1?-7:k===2?5:0)-2.5,5,5,C.white,r===0?C.blue:'#477FA8','ellipse'));
    }
  });
  t('贪心 / regret-2：6 种组合试选',85,535,381,31,21,'#477FA8');
  sequence([1,2,3,4,5,6],563,469,55,[C.blue,C.blue,'#477FA8','#477FA8','#B7653A','#B7653A']);
  path([[645,451],[645,490]],C.blue,1.5,false,true);
  path([[755,451],[755,490]],'#477FA8',1.5,false,true);
  t('车 1',554,495,102,28,20,C.blue,true);
  t('车 2',664,495,102,28,20,'#477FA8',true);
  t('车 3',774,495,102,28,20,'#B7653A',true);
  t('每 3 轮；2–4 条路线，≤24 客',544,535,384,31,21,'#B7653A');
  path([[280,567],[280,592],[940,592],[940,398],[988,398]],C.navy,2.1);
  path([[759,567],[759,592]],C.navy,2.1,false);
  t('严格冷链评价',1004,374,190,35,24,C.navy,true);
  t('容量、时窗、品质\n回仓、完整覆盖',1004,422,190,70,21,C.gray);
  path([[1094,369],[1094,332]],C.navy,2.3);
  t('60 秒内持续更新',1000,515,195,35,22,C.navy,true);
}

export function drawHybridReconstruction(s,c){
  const {C}=c,{t,sh,path,graph,heat,panel}=kit(s,c);
  panel('(a) 同一残缺车队与预测',76,119,320);
  panel('(b) 六种组合的经济试选',430,119,710);
  graph(101,207,220,150,{masked:true});
  t('相同客户池、状态副本、试选种子',76,376,292,58,22,C.gray);
  heat(164,455,17);
  t('共享边分数 H（示意）',81,566,280,32,22,C.blue,true);
  path([[218,438],[218,449]],C.blue,2);
  sh(390,166,1,433,C.line);
  const xs=[442,696,950],w=226;
  ['距离排序','原始热图排序','校准热图排序'].forEach((str,i)=>t(str,xs[i],171,w,35,24,i===0?C.gray:C.blue,true));
  t('贪心',408,249,45,64,22,C.navy,true);
  t('R2',408,404,45,43,22,C.navy,true);
  for(let row=0;row<2;row++)for(let col=0;col<3;col++){
    graph(xs[col]+22,230+row*158,180,101,{variant:(col+row)%3});
  }
  sh(454,359,724,1,C.line);
  sh(684,215,1,290,C.line);sh(938,215,1,290,C.line);
  path([[276,516],[379,516],[379,214],[808,214],[808,224]],C.blue,1.8);
  path([[808,214],[1062,214],[1062,224]],C.blue,1.8);
  [554,808,1062].forEach(x=>path([[x,506],[x,523]],C.gray,1.5,false));
  path([[554,523],[1062,523]],C.gray,1.5,false);
  path([[808,523],[808,531]],C.navy,1.8);
  t('arg max U(s) 选择组合',520,532,575,34,26,C.navy,true);
  t('各试选 0.04 秒；其余时段复用所选状态、排序与算子',439,570,744,29,21,C.gray);
  t('每个重构时段 ≤1.6 秒',76,165,290,32,22,C.gray);
  t('R2 = regret-2',1037,120,151,31,20,C.gray);
}

export function drawSplitSearch(s,c){
  const {C}=c,{t,sh,path,graph,heat,sequence,dot,panel}=kit(s,c);
  panel('(a) 路线组与候选访问顺序',76,116,1080);
  graph(85,188,204,139,{selected:true});
  t('相近完整路线',79,153,220,32,23,C.navy,true);
  t('2–4 条，≤24 客',80,339,224,31,21,C.gray);
  path([[302,258],[334,258]],C.navy,2.1);
  heat(354,215,17);
  t('掩码补齐至 40 客',322,172,169,30,20,C.gray);
  t('冻结网络边分数',323,330,168,30,20,C.blue);
  path([[467,258],[513,258]],C.blue,2.1);
  t('拼接与反向',538,165,276,30,22,C.navy,true);
  t('边分引导反转 / 搬移',868,165,321,30,22,C.navy,true);
  sequence([1,2,3,4,5,6],552,232,45);
  sequence([1,2,5,6,3,4],885,232,45);
  path([[800,232],[855,232]],C.blue,1.9);
  t('多个候选序列分别进行经济分车',571,294,564,34,24,C.navy);
  sh(78,378,1119,1,C.line);
  panel('(b) 可行连续段 DAG 与最优路线恢复',77,390,860,'#B7653A');
  const xx=[105,220,335,450,565,680,795],yy=498;
  for(let i=1;i<xx.length;i++)path([[xx[i-1]+15,yy],[xx[i]-15,yy]],'#C4CED6',1.25,true);
  path([[xx[0],yy+15],[xx[0],541],[xx[3],541],[xx[3],yy+15]],'#C2CDD5',1.2,true,true);
  path([[xx[1],yy+15],[xx[1],559],[xx[5],559],[xx[5],yy+15]],'#C2CDD5',1.2,true,true);
  [C.blue,'#477FA8','#B7653A'].forEach((color,j)=>{
    const a=xx[j*2],b=xx[j*2+2];
    path([[a,yy-15],[a,454],[b,454],[b,yy-15]],color,2.8);
    t(`U(${j*2+1},${j*2+2})`,a+32,429,b-a-64,24,21,color,true,'center',c.NUM);
  });
  xx.forEach((x,j)=>dot(j,x,yy,15,C.navy));
  t('位置 j 表示前 j 位客户',97,570,326,30,21,C.gray);
  t('F(j) = maxᵢ {F(i) + U(i+1,…,j)}',431,565,416,35,24,C.navy,true);
  path([[822,498],[909,498]],C.navy,2.4);
  graph(960,441,190,127);
  t('回填完整车队',937,397,252,32,25,C.navy,true);
  t('严格评价并保存改进',926,570,270,30,22,C.gray);
  t('每 3 轮先执行，单组 ≤0.30 秒',793,343,405,30,21,C.gray);
}
