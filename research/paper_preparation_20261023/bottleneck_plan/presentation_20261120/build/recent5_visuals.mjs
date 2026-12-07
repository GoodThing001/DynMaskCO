import fs from 'node:fs';

const source=new URL('../../recent5_20261120/results/benchmark01/recent_summary.json',import.meta.url);
const summary=JSON.parse(fs.readFileSync(source,'utf8'));
const mainPanels=['PDPCDPG-D100','XTW-p100','GH-p100'];
const methods=['PyVRP','MVMoE','CaDA','RouteFinder','RRNCO'];
const names={PyVRP:'PyVRP-HGS',MVMoE:'MVMoE',CaDA:'CaDA',RouteFinder:'RouteFinder',RRNCO:'RRNCO'};
const blues=['#174A78','#508BB8','#A9C9E1'];
const round=v=>Number(v.toFixed(2));
const format=v=>v.toLocaleString('en-US',{minimumFractionDigits:2,maximumFractionDigits:2});

function mix(a,b,t){
 const aa=a.slice(1).match(/../g).map(v=>parseInt(v,16));
 const bb=b.slice(1).match(/../g).map(v=>parseInt(v,16));
 return '#'+aa.map((v,i)=>Math.round(v+(bb[i]-v)*t).toString(16).padStart(2,'0')).join('');
}
function kit(s,c){
 const {shape,text,C,FONT,NUM}=c;
 const t=(v,x,y,w,h=30,z=23,col=C.ink,b=false,a='left',font=FONT)=>text(s,v,x,y,w,h,z,col,b,a,font);
 const box=(x,y,w,h,fill=C.white,stroke='none',geom='rect')=>shape(s,x,y,w,h,fill,stroke,geom);
 const ln=(x1,y1,x2,y2,col=C.line,width=1.1,dash=false,arrow=false)=>{
  const a=box(x1,y1,.1,.1,'none'),b=box(x2,y2,.1,.1,'none');
  const line=s.shapes.connect(a,b,{kind:'straight',line:{fill:col,width,style:dash?'dashed':'solid'},...(arrow?{tail:{type:'triangle',width:'sm',length:'sm'}}:{})});
  line.bringToFront();return line;
 };
 return {t,box,ln,C,NUM};
}
function notes(s,message){
 s.speakerNotes.append('\n'+message+'\n数据来源：'+source.pathname+'\n报告：recent5_20261120/results/benchmark01/RESULTS.md');
}

export function drawRecentDelta(s,c){
 c.chart(s,methods.map(m=>names[m]),mainPanels.map((key,i)=>({
  name:['丹麦','XTW','GH'][i],fill:blues[i],values:methods.map(m=>round(summary.panels[key].paired[m].mean))
 })),65,112,1140,426,{title:'MASKCO 减近期对照的净效益 / U',legend:true,format:'0',labels:false,min:0,max:8000,unit:2000});
 c.text(s,'27 个案例，3 个搜索种子，单物理核 60 秒；每例先均种子，再按来源内几何等权。',75,560,1120,37,23,c.C.gray);
 notes(s,'五项同期对照；正值表示MASKCO较高。数据由各来源原始配对均值取两位小数，非跨批排名。');
}

export function drawRecentCI(s,c){
 const {t,box,ln,C,NUM}=kit(s,c);
 const x0=286,x1=846,y0=215,dy=71,max=6500;
 const xx=v=>x0+(x1-x0)*v/max;
 t('三来源等权的配对差及 95% 几何整簇区间',75,112,1125,40,27,C.navy,true);
 t('同期对照',75,167,195,30,22,C.gray);
 t('MASKCO − 对照 / U',x0,167,x1-x0,30,22,C.gray,false,'center');
 t('均值 [95% 描述区间]',870,167,330,30,22,C.gray,false,'center');
 ln(x0,202,x0,534,'#CAD7E1',1.1,true);
 methods.forEach((m,i)=>{
  const y=y0+i*dy,d=summary.equal_source[m],color=i===0?blues[0]:blues[1];
  t(names[m],75,y-14,200,32,25,i===0?blues[0]:C.ink,i===0,'left',NUM);
  ln(xx(d.ci95[0]),y,xx(d.ci95[1]),y,color,2.3);
  ln(xx(d.ci95[0]),y-8,xx(d.ci95[0]),y+8,color,1.5);
  ln(xx(d.ci95[1]),y-8,xx(d.ci95[1]),y+8,color,1.5);
  box(xx(d.mean)-6,y-6,12,12,color,color,'ellipse');
  t('+'+format(d.mean),878,y-26,312,28,25,color,true,'center',NUM);
  t('['+format(d.ci95[0])+', '+format(d.ci95[1])+']',878,y+5,312,26,21,C.gray,false,'center',NUM);
 });
 ln(x0,538,x1,538,C.gray,1);
 [0,2000,4000,6000].forEach(v=>{const x=xx(v);ln(x,538,x,544,C.gray,1);t(String(v),x-40,546,80,27,20,C.gray,false,'center',NUM);});
 t('PyVRP 为最接近的同期对照；MASKCO 在 17/20 个主面板几何上获胜。',75,574,1120,26,24,C.navy);
 notes(s,'固定三种子，每来源按整个几何有放回重采样20000次；三个主来源各占1/3。区间描述面板内几何变异，不是训练随机性区间。');
}

export function drawCostProtocol(s,c){
 const {t,box,ln,C,NUM}=kit(s,c);
 const zero=650,scale=4,ys=[226,308],keys=['ORDER_SPLIT','PyVRP'];
 t('(a) 搜索前准备与 60 秒在线预算',75,111,690,38,27,C.navy,true);
 box(830,120,24,14,'#C5D8E7');t('准备均值',864,110,150,33,22,C.gray);
 box(1030,120,24,14,blues[0]);t('在线搜索',1064,110,135,33,22,C.gray);
 t('准备计时仅覆盖已记录阶段，未包含全部启动成本；图中不表示完整端到端时延。',75,171,1120,31,22,C.gray);
 ln(zero,212,zero,367,'#9FB4C5',1.2,true);
 keys.forEach((key,i)=>{
  const setup=summary.costs[key].setup_s/summary.costs[key].cells,y=ys[i];
  t(i===0?'MASKCO':'PyVRP-HGS',75,y-7,245,38,27,C.navy,true,'left',NUM);
  box(zero-setup*scale,y,setup*scale,34,'#C5D8E7');
  box(zero,y,60*scale,34,blues[0]);
  t('60 s',zero+65,y+1,110,31,25,C.white,true,'center',NUM);
  if(i===0)t('64.9 s',zero-setup*scale,y+1,setup*scale,31,25,blues[0],true,'center',NUM);
  else{t('0.22 s',490,y+1,130,31,25,blues[0],true,'right',NUM);ln(623,y+17,646,y+17,blues[1],1.1,false,true);}
 });
 [-60,-30,0,30,60].forEach(v=>{const x=zero+v*scale;ln(x,370,x,376,C.gray,.9);t(String(v),x-32,380,64,27,20,C.gray,false,'center',NUM);});
 ln(zero-60*scale,370,zero+60*scale,370,C.gray,.9);
 t('相对模型就绪时间 / s',950,374,250,31,22,C.gray);
 t('(b) 权重与任务接入',75,429,1125,37,27,C.navy,true);ln(75,470,1200,470,C.line,1);
 const rs=[['MASKCO','已有冷链适配权重，1,440 次更新'],['四项神经对照','作者公开权重直接迁移'],['PyVRP-HGS','共同初解入种群，候选按严格冷链净效益验收']];
 rs.forEach((r,i)=>{t(r[0],80,484+i*40,260,32,23,C.navy,true);t(r[1],360,484+i*40,830,32,23,C.ink);});
 notes(s,'准备时间为90格独立进程已记录setup_s阶段的均值，MASKCO约64.9秒，PyVRP约0.22秒；setup_s没有覆盖全部启动成本，不是完整端到端时延。图中零点为模型就绪；两者在线预算均60秒，未把准备时间纳入该排名预算。横向位置按秒线性绘制。');
}

export function drawExtendedRank(s,c){
 const {t,box,ln,C,NUM}=kit(s,c);
 const order=['ORDER_SPLIT','PyVRP','CaDA','MVMoE','RouteFinder','RRNCO','ORDER_SPLIT_D','HYBRID','HYBRID_D','ALNS','NDS-Econ','DIST_SLOT','DIST','VNS','DeepACO','CaR','POMO','AttentionModel'];
 const keys=[...mainPanels,Object.keys(summary.panels)[3]],labels=['丹麦','XTW','GH','低重叠 XTW'];
 const left=390,top=145,cw=171,rh=23.5;
 const fill=r=>mix('#EDF3F8','#174A78',(18-r)/17);
 t('方法 / 批次',75,111,300,34,24,C.navy,true);
 labels.forEach((v,i)=>t(v,left+i*cw,111,cw-2,34,23,C.navy,true,'center'));
 t('名次',1110,111,90,34,23,C.gray,false,'center');
 order.forEach((m,i)=>{
  const y=top+i*rh,isMain=i===0;
  t(names[m]??m,77,y,240,rh,19.5,isMain?blues[0]:C.ink,isMain,'left',NUM);
  t(i<6?'本轮':'历史',312,y,65,rh,18.5,C.gray,false,'center');
  keys.forEach((key,j)=>{const rank=summary.panels[key].ranks_expanded[m];box(left+j*cw,y,cw-2,rh-1,fill(rank));t(String(rank),left+j*cw,y,cw-2,rh-1,21,rank<=6?C.white:C.ink,isMain,'center',NUM);});
 });
 ln(388,top+6*rh-.5,1074,top+6*rh-.5,blues[0],1.3);
 const sx=1132,sy=171,sw=21,sh=350;
 for(let i=1;i<=18;i++)box(sx,sy+(i-1)*sh/18,sw,sh/18+.1,fill(i));
 [1,6,12,18].forEach(r=>{const y=sy+(r-.5)*sh/18;ln(sx+sw,y,sx+sw+7,y,C.gray,.9);t(String(r),sx+sw+13,y-13,39,27,20,C.gray,false,'left',NUM);});
 t('6 法同期 + 12 法历史；十八法名次为分批扩展汇总。',75,574,1125,26,22,C.gray);
 notes(s,'同期本轮六法均与锁版MASKCO同案例同种子重新求解。历史12法保留原审计结果，因此18法表为分批扩展汇总，不是同期18法实验；低重叠XTW中ORDER_SPLIT_D为历史批次。');
}
