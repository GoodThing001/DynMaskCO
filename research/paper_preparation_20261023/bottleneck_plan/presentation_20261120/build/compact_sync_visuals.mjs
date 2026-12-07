const methods=['ORDER_SPLIT','ORDER_SPLIT_D','ALNS','PyVRP'];
const panels=['PDPCDPG-D100','XTW-p100','GH-p100','XTW 低重叠'];
const labels=['丹麦','XTW','GH','低重叠 XTW'];
const fmt=n=>n.toLocaleString('en-US',{minimumFractionDigits:2,maximumFractionDigits:2});
const sign=n=>(n>=0?'+':'')+fmt(n);
function kit(s,c){
 const {text,shape,C,NUM}=c;
 const t=(v,x,y,w,h=32,z=23,col=C.ink,b=false,a='left',f=c.FONT)=>text(s,v,x,y,w,h,z,col,b,a,f);
 const line=(x,y,xx,yy,col=C.gray,width=1)=>{const a=shape(s,x,y,.1,.1,'none'),b=shape(s,xx,yy,.1,.1,'none');const q=s.shapes.connect(a,b,{kind:'straight',line:{fill:col,width}});q.bringToFront();};
 return {t,line,C,NUM};
}
export function drawSyncComparison(s,c,d){
 const {t,C,NUM}=kit(s,c);
 const venues=['本文','本文消融','Transp. Sci. (2006)','INFORMS J. Comput. (2024)'];
 const grades=['—','—','中科院2区*','中科院3区*'];
 c.table(s,[['方法名称','期刊 / 会议（年）','等级','丹麦 U','XTW U','GH U','低重叠 U'],...methods.map((m,i)=>[m,venues[i],grades[i],...panels.map(p=>fmt(d.panels[p].scores[m]))])],65,118,1140,235,[170,250,120,150,150,150,150],18,[1]);
 t('三个主来源等权：MASKCO 减对应对照',75,388,1120,37,27,C.navy,true);
 methods.slice(1).forEach((m,i)=>{
  const e=d.equal_source[m],x=75+i*385;
  c.shape(s,x,445,355,150,C.light,C.line,'roundRect');
  t(m==='ORDER_SPLIT_D'?'同规则距离':m==='PyVRP'?'PyVRP-HGS':m,x+10,452,335,34,25,C.ink,true,'center',NUM);
  t(sign(e.mean)+' U',x+10,489,335,39,31,i===0?C.orange:C.blue,true,'center',NUM);
  t('['+fmt(e.ci95[0])+', '+fmt(e.ci95[1])+']',x+10,532,335,28,20,C.gray,false,'center',NUM);
  t(e.wins+'/20 个几何改善',x+10,564,335,26,20,C.ink,false,'center');
 });
 t('*中科院2025大类，来源同前表；区间为来源内几何整簇重采样的95%描述区间。',75,604,1120,25,17,C.gray);
}
export function drawSyncAblation(s,c,d){
 const {t,line,C,NUM}=kit(s,c);
 const x0=340,x1=855;const vals=panels.map(p=>d.panels[p].paired.ORDER_SPLIT_D);
 const lo=Math.floor(Math.min(0,...vals.map(v=>v.ci95[0]))/50)*50;
 const hi=Math.ceil(Math.max(0,...vals.map(v=>v.ci95[1]))/50)*50;
 const xx=v=>x0+(v-lo)/(hi-lo)*(x1-x0);
 t('MASKCO 热图排序',75,112,340,39,26,C.blue,true,'center');
 t('相同重构 / 分车 / 评价',470,112,340,39,25,C.ink,false,'center');
 t('纯距离排序',865,112,340,39,26,C.orange,true,'center');
 line(420,132,463,132,C.gray,1.5);line(815,132,858,132,C.gray,1.5);
 t('来源',75,183,230,30,22,C.gray);t('MASKCO − 距离 / U',x0,183,x1-x0,30,22,C.gray,false,'center');
 t('均值 [95% 区间] / 改善几何',875,183,320,30,21,C.gray,false,'center');
 line(xx(0),222,xx(0),532,C.gray,1);
 vals.forEach((v,i)=>{const y=248+i*82;t(labels[i],75,y-18,240,37,27,C.ink,true);line(xx(v.ci95[0]),y,xx(v.ci95[1]),y,C.blue,2.5);line(xx(v.ci95[0]),y-8,xx(v.ci95[0]),y+8,C.blue,1.4);line(xx(v.ci95[1]),y-8,xx(v.ci95[1]),y+8,C.blue,1.4);c.shape(s,xx(v.mean)-6,y-6,12,12,C.orange,'none','ellipse');t(sign(v.mean),875,y-27,320,30,26,C.orange,true,'center',NUM);t('['+fmt(v.ci95[0])+', '+fmt(v.ci95[1])+']  '+v.wins+'/'+d.panels[panels[i]].geometries,875,y+7,320,28,20,C.gray,false,'center',NUM);});
 line(x0,542,x1,542,C.gray,1);
 for(let k=0;k<5;k++){const v=lo+(hi-lo)*k/4;line(xx(v),542,xx(v),548);t(v.toFixed(0),xx(v)-35,551,70,27,19,C.gray,false,'center',NUM);}
 const e=d.equal_source.ORDER_SPLIT_D;
 t('三来源等权：'+sign(e.mean)+' U，'+e.wins+'/20个几何改善；低重叠面板单列。',75,598,1120,29,23,C.navy);
}
export function drawProcessTime(s,c,d){
 const {t,C}=kit(s,c);
 const rows=d.timing;
 c.chart(s,rows.map(r=>r.method==='PyVRP'?'PyVRP-HGS':r.method),[{name:'独立进程总墙钟',values:rows.map(r=>Number(r.controller_process_s_mean.toFixed(2))),fill:C.blue},{name:'模型就绪后在线预算',values:rows.map(()=>60),fill:'#C5CED5'}],65,114,1140,336,{title:'每个终点的平均用时 / s',legend:true,format:'0.00'});
 c.table(s,[['方法','原适配准备 / s','实际在线及收尾 / s','进程总墙钟 / s'],...rows.map(r=>[r.method,r.setup_s_mean.toFixed(2),r.measured_search_wall_s_mean.toFixed(2),r.controller_process_s_mean.toFixed(2)])],65,462,1140,150,[330,270,270,270],21);
 t('距离消融沿用含模型加载的初始化入口；总用时为实测开销，并非等额端到端预算。',72,614,1120,24,18,C.gray);
}
export function drawCompactConclusion(s,c,d){
 const {t,C}=kit(s,c),a=d.equal_source.ALNS,h=d.equal_source.ORDER_SPLIT_D;
 const xs=[75,470,865];
 [['3 / 3','近期六法：主来源均第1'],[sign(a.mean)+' U','同期四法：相对ALNS'],[sign(h.mean)+' U','同期四法：热图净增量']].forEach(([v,l],i)=>{t(v,xs[i],119,340,68,46,i===2?C.orange:C.blue,true,'center',c.NUM);t(l,xs[i],194,340,59,25,C.ink,false,'center');});
 c.table(s,[['研究结论','结果支持'],['完整方法','近期五项对照均被超过；新同期四法补充强基线与同规则消融'],['模型作用','MASKCO读取残缺路线预测邻接，参与经济重插与跨车顺序选择'],['经济决策','分车以品质折算价值、里程和制冷费用共同定价可行车队'],['热图增量','主来源等权 '+sign(h.mean)+' U，95%区间 ['+fmt(h.ci95[0])+', '+fmt(h.ci95[1])+']']],65,291,1140,245,[230,910],24);
 t('适用范围：已测静态100客映射、固定检查点与在线60秒。热图效应按来源解释。',72,560,1120,31,21,C.gray);
 t('四项近期神经参照为公开权重迁移；PyVRP内层为冷链代理目标，最终均按完整U评价。',72,600,1120,31,20,C.gray);
}
