import fs from 'node:fs/promises';
import path from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';
const ROOT=path.dirname(fileURLToPath(import.meta.url));
const RUNTIME='C:/Program Files/WindowsApps/OpenAI.CodexPrimaryRuntime.v26-1130-1169-0_26.1130.1169.0_x64__3k8sg7r9htsxt/dependencies';
const SKILL='C:/Users/mmc/.codex/plugins/cache/openai-primary-runtime/presentations/26.1130.11929/skills/presentations';
const {Presentation,PresentationFile}=await import(pathToFileURL(RUNTIME+'/node/node_modules/@oai/artifact-tool/dist/artifact_tool.mjs'));
const {defineLayoutSlot,fillLayoutSlot,addSlideNumber}=await import(pathToFileURL(SKILL+'/container_tools/native_layout_slots.mjs'));
const {makeSpeakerNotesParagraphs,applyPresentationChartFont}=await import(pathToFileURL(SKILL+'/container_tools/artifact_tool_utils.mjs'));
const pack=JSON.parse(await fs.readFile(ROOT+'/build/supplementary_data.json','utf8'));
const content=JSON.parse(await fs.readFile(ROOT+'/build/additional_content.json','utf8'));
const P=Presentation.create({slideSize:{width:1280,height:720}});
const FONT='华文楷体', C={navy:'#293E52',blue:'#2C6E9F',gray:'#7F8C98',orange:'#D55E00',pale:'#F0F4F7',white:'#FFFFFF'};
const fontPolicy={basis:'reference',families:[FONT,'Times New Roman','方正小标宋简体','Cambria Math'],referencePath:ROOT+'/source/MASKCO_静态冷链模型汇报_统一前瞻实验_20261121.pptx'};
const master=P.masters.add('静态冷链汇报');
function rect(owner,x,y,w,h,fill,line='none'){return owner.shapes.add({geometry:'rect',position:{left:x,top:y,width:w,height:h},fill,line:{style:'solid',fill:line,width:line==='none'?0:1}})}
rect(master,0,0,1280,720,C.navy);rect(master,32,20,1216,680,C.white);rect(master,32,20,1216,60,C.white,C.navy);
const layout=P.layouts.add('补充实验与方法');layout.setParentLayoutId(master.id);
const titleSlot=defineLayoutSlot(layout,{name:'Title',type:'title',index:0,position:{left:44,top:29,width:1190,height:44},style:{typeface:FONT,fontSize:'28pt',bold:true,color:C.navy,insets:0}});
const subSlot=defineLayoutSlot(layout,{name:'Subtitle',type:'subtitle',index:1,position:{left:64,top:100,width:1150,height:40},style:{typeface:FONT,fontSize:'17pt',color:C.gray,insets:0}});
addSlideNumber(master,{position:{left:1197,top:673,width:36,height:20},style:{typeface:'Times New Roman',fontSize:'10pt',color:C.navy,alignment:'right',insets:0}});
const meta=[];const tableSlides=[],chartSlides=[];
function text(slide,str,x,y,w,h,size=20,color=C.navy,bold=false,name='Body'){
 const t=slide.shapes.add({name,geometry:'textbox',position:{left:x,top:y,width:w,height:h},fill:'none',line:{style:'solid',fill:'none',width:0}});t.text=str;t.text.style={typeface:FONT,fontSize:`${size}pt`,color,bold,verticalAlignment:'top',insets:0};return t;
}
function page(title,subtitle,source,cue){const s=P.slides.add({layoutId:layout.id});fillLayoutSlot(s,titleSlot,title);fillLayoutSlot(s,subSlot,subtitle);text(s,source,64,666,1115,24,9.5,C.gray,false,'Source');s.speakerNotes.text=makeSpeakerNotesParagraphs({cues:[cue],sources:[source]});meta.push({slide:20+P.slides.items.length,title,subtitle,cue,sources:[source]});return s;}
function note(s,str,y=602){rect(s,64,y-9,1150,50,C.pale);text(s,str,78,y,1120,45,18,C.blue);}
function table(s,headers,rows,{x=64,y=170,w=1150,h=395,widths,size=18}={}){
const values=[headers,...rows].map(r=>r.map(v=>String(v)));const t=s.tables.add({rows:values.length,columns:headers.length,left:x,top:y,width:w,height:h,columnWidths:widths,values});
t.borders.assign({style:'solid',fill:'#D7E1E9',width:0.6});
for(let r=0;r<values.length;r++)for(let c=0;c<headers.length;c++){const q=t.getCell(r,c);q.fill=r===0?C.navy:(r%2?C.white:C.pale);q.text.style={typeface:FONT,fontSize:`${size}pt`,color:r===0?C.white:C.navy,bold:r===0};}
tableSlides.push(P.slides.items.length);return t;
}
function chart(s,cats,series,{x=64,y=178,w=1140,h=380,dir='column',legend=true}={}){
const c=s.charts.add('bar',{position:{left:x,top:y,width:w,height:h},categories:cats,series,hasLegend:legend,legend:{position:'bottom'},barOptions:{direction:dir,grouping:'clustered',gapWidth:85},dataLabels:{showValue:true,position:'outEnd',numberFormatCode:'0.0',textStyle:{fontSize:'14pt'}},xAxis:{textStyle:{fontSize:'16pt'},tickLabelPosition:'low'},yAxis:{textStyle:{fontSize:'14pt'},majorGridlines:{style:'solid',fill:'#D8E1E8',width:1}},chartFill:C.white,chartLine:{style:'solid',fill:'none',width:0}});applyPresentationChartFont(c,{fontFamily:FONT});chartSlides.push(P.slides.items.length);return c;
}
function forest(s,rows,{xmin=-50,xmax=110,y=195,rowh=76,ci='95% 描述性区间'}={}){
const x0=400,x1=920,xx=v=>x0+(v-xmin)/(xmax-xmin)*(x1-x0);const h=rows.length*rowh;
for(let v=Math.ceil(xmin/25)*25;v<=xmax;v+=25){rect(s,xx(v),y-25,1,h+12,v===0?C.gray:'#E2E8ED');text(s,String(v),xx(v)-18,y+h,55,23,13,C.gray);}
rows.forEach((r,i)=>{const yy=y+i*rowh;const col=r.color||C.blue;text(s,r.label,70,yy-14,320,48,19);rect(s,xx(r.lo),yy,Math.max(1,xx(r.hi)-xx(r.lo)),2,col);rect(s,xx(r.lo),yy-5,1,12,col);rect(s,xx(r.hi),yy-5,1,12,col);s.shapes.add({geometry:'ellipse',position:{left:xx(r.value)-4,top:yy-3,width:9,height:9},fill:col,line:{style:'solid',fill:'none',width:0}});text(s,`${fmt(r.value)} [${fmt(r.lo)}, ${fmt(r.hi)}]`,950,yy-14,260,42,17,col);});
text(s,`ΔU（正值表示左侧方法更优）；${ci}`,400,y+h+28,770,25,13,C.gray);
}
const fmt=(v,d=2)=>Number(v).toLocaleString('en-US',{minimumFractionDigits:d,maximumFractionDigits:d});
const f=pack['factorial_confirm01/summary.csv'];
let s=page('补充证据：从整体优势到机制与适用范围','固定方法与既有数据角色；各批次分别呈现','来源：补充实验总报告，2026-11-30；P5 标准任务 V2 总报告','主结果回答百客冷链任务是否有效，消融回答增益来自哪里，经典与规模测试回答结论可延伸到哪里。');
table(s,['证据组','完成范围','回答的问题'],[['同期四臂','26 案例 × 3 种子 × 4 臂 = 312','顺序搜索与经济分车组合的贡献'],['增强 ALNS','48 开发 + 312 外部端点','完整方法相对更强传统基线'],['情景与重复','729 情景 + 135 框架 + 432 预算端点','经济参数、检查点与预算差异'],['精确与规模','6 个十客证书；54 + 108 端点','小规模解质量与规模瓶颈'],['经典任务','CVRP / VRPTW / STD_NORM','标准目标下的适应性与差距']],{widths:[210,470,470],size:18});
note(s,'主结论聚焦百客静态冷链；几何先聚合种子，再按来源等权统计');
s=page('同期四臂：把学习引导与分车组合分开比较','26 案例、3 个新配对种子、同初解、同物理核、每臂 60 秒','来源：factorial_confirm01/RESULTS.md；固定 f0_r0，种子 68701–68703','横向比较学习引导，纵向比较跨车顺序与经济分车组合。组合包含路线分组、顺序提案和动态规划分车，不能分别归因于其中一个算子。');
table(s,['','纯距离引导','冻结学习引导'],[['不启用分车组合','HYBRID_D','HYBRID'],['启用分车组合','ORDER_SPLIT_D','ORDER_SPLIT']],{y:194,h:238,widths:[330,410,410],size:23});
text(s,'学习效应：横向配对差\n组合效应：纵向配对差\n交互效应：两条纵向增量之差',90,473,1060,105,22);note(s,'78 个共同初解区组，312 个端点全部通过独立路线复算');
s=page('跨车顺序与经济分车组合在两种引导下均有效','三来源等权；两条预先指定主比较采用 97.5% 区间','来源：factorial_confirm01/summary.csv；案例分层 bootstrap 10,000 次','正向增量同时出现在学习和纯距离条件下，因此组合贡献不依赖将全部收益归于神经网络。交互区间跨零，不能宣称两部分有稳定超加和作用。');
forest(s,f.map((r,i)=>({label:['学习条件：分车组合增量','距离条件：分车组合增量','无分车组合：学习增量','有分车组合：学习增量','学习 × 分车组合交互'][i],value:+r.U,lo:+r[i<2?'lo_97_5':'lo'],hi:+r[i<2?'hi_97_5':'hi'],color:i===4?C.gray:C.blue})),{y:185,rowh:72,ci:'前两项 97.5%，其余 95%'});
s=page('机制收益存在来源差异，主要贡献集中于 XTW','每案例先平均三种子；同一来源内部配对','来源：factorial_confirm01/source_contrasts.csv','两个分车增量在VRPPDL与XTW更明确；RWVRP增量较小。学习增量主要来自XTW，不能把来源平均解释为每个城市都改善。');
const sc=pack['factorial_confirm01/source_contrasts.csv'];
table(s,['来源','学习条件分车 ΔU','距离条件分车 ΔU','解释'],[['VRPPDL','+41.318','+40.753','两种引导条件均改善'],['XTW','+137.831','+127.461','主要增益来源'],['RWVRP','+3.118','+2.132','对应来源区间跨零']],{y:190,h:275,widths:[210,300,300,340],size:20});
note(s,'学习收益为来源相关结果；26 案例属于已暴露固定面板');
s=page('组合通过品质、距离与制冷成本共同改变净效益','成本变化为“启用组合 − 不启用组合”；负值表示成本减少','来源：factorial_confirm01/summary.csv','学习条件下三类成本都减少；纯距离条件下，更多运输与制冷成本换来更大的品质损失下降。两条路径都提高净效益。');
chart(s,['品质损失','距离成本','制冷成本'],[{name:'学习条件（U）',values:[+f[0].quality_loss_U,+f[0].distance_cost_U,+f[0].refrigeration_U],fill:C.blue},{name:'距离条件（U）',values:[+f[1].quality_loss_U,+f[1].distance_cost_U,+f[1].refrigeration_U],fill:C.orange}],{h:365});note(s,'净效益增量：学习条件 +60.76 U；距离条件 +56.78 U');
const p7=pack['p7_external04/summary.csv'];
s=page('增强 ALNS 后，完整方法仍保持平均净效益优势','26 案例 × 3 种子；训练几何锁定移除量 10、冷却率 0.995','来源：p7_external04/summary.csv；p7_native_dev03/decision.json','增强ALNS确实提升了传统基线，而完整方法仍取得正向来源等权增量。本批的学习差值区间跨零，与同期四臂的不同种子结果分别报告。');
forest(s,p7.map((r,i)=>({label:['完整方法 − 增强 ALNS','距离版 − 增强 ALNS','增强 ALNS − 原 ALNS','完整方法 − 距离版'][i],value:+r.U,lo:+r.lo,hi:+r.hi})),{xmin:-50,xmax:110,rowh:86,y:205});note(s,'完整方法改善 17/26 案例；品质损失 −118.54 U，距离与制冷成本 +78.29 U',610);
const scenNames={base:'基准',slow_decay:'慢衰减',fast_decay:'快衰减',quality_085:'品质阈值 0.85',value_half:'货值 ×0.5',value_double:'货值 ×2',refrigeration_double:'制冷 ×2',distance_double:'距离 ×2',ambient_303:'环境 303 K'};
const p6=pack['p6_extended02/summary.csv'].filter(r=>r.contrast==='ORDER_SPLIT-ALNS_NATIVE');
s=page('九种冷链情景揭示经济参数的实际取舍','9 案例 × 9 情景 × 3 种子 × 3 方法 = 729 端点','来源：p6_extended02/summary.csv；九情景均为独立重新求解','品质阈值提高时相对优势更清楚；货值翻倍和运费翻倍下平均差值转负，但描述性区间跨零。情景分析用于说明适用条件，不能当作实测企业参数验证。');
table(s,['情景','完整方法 − 增强 ALNS ΔU','95% 描述性区间'],p6.map(r=>[scenNames[r.scenario]||r.scenario,fmt(r.U),`[${fmt(r.lo)}, ${fmt(r.hi)}]`]),{y:163,h:445,widths:[330,440,380],size:16.5});
s=page('品质约束收紧时，重新规划恢复车队可行性','648 条固定路线情景复评，与独立重新求解分别统计','来源：p6_extended02/replanning_summary.csv','旧路线失效时讨论恢复可行，不给不可行路线填有限收益。旧路线仍可行时才比较重规划的净效益变化。');
table(s,['情景','每方法旧路线失效','重新求解结果'],[['品质阈值 0.80 → 0.85','9 / 27','全部恢复可行'],['快衰减参数','9 / 27','全部恢复可行'],['货值翻倍','0 / 27','可比较经济收益']],{y:175,h:245,widths:[420,335,395],size:21});
text(s,'货值翻倍后，相对自身旧路线的平均增益',80,452,1100,35,22,C.navy,true);
table(s,['完整方法','距离版','增强 ALNS'],[['+170.77 U','+196.24 U','+315.86 U']],{y:500,h:90,widths:[384,383,383],size:21});
s=page('固定状态诊断：训练热图降低平均插位遗憾','26 案例、78 状态、156 掩码、1,560 个客户；原始热图','来源：p8_case_metrics.csv；project_guide_zh_20261202/fixed_state_summary.csv','这里评价固定动作集合中的排序信息，尚未包含在线搜索的前向代价与状态演化。训练模型平均好于随机模型，但对距离排序的区间跨零。');
const fixed=pack['fixed_state_summary.csv'].filter(r=>['distance','economy','f0_r0','f0_r1','f0_r2','random_f0_r0','random_f0_r1','random_f0_r2'].includes(r.arm));
text(s,'平均插位遗憾（U，越低越好）',80,150,660,25,14,C.gray);
chart(s,fixed.map(r=>r.arm.replace('random_','随机 ')),[{name:'平均遗憾（U，越低越好）',values:fixed.map(r=>+r.regret_U),fill:C.blue}],{legend:false,h:365});note(s,'排序信息改善不等于完整在线框架的稳定收益');
s=page('完整框架重复：学习收益随冻结检查点变化','9 案例 × 3 搜索种子 × 5 臂 = 135 端点；每臂 60 秒','来源：fullwall02r1/summary.csv','本页检验同一搜索控制器下不同冻结模型的实际收益。r2在该小面板上为正，冻结主方法仍保留r0，不能用外部表现事后换权重。');
const fw=pack['fullwall02r1/summary.csv'].filter(r=>r.arm.startsWith('f0_'));
forest(s,fw.map(r=>({label:r.arm+' − 距离版',value:+r.vs_distance_U,lo:+r.vs_distance_U_lo,hi:+r.vs_distance_U_hi})),{xmin:-75,xmax:25,y:220,rowh:100});note(s,'主方法仍为 f0_r0（seed 2000、1440 更新）；各检查点对经济代理区间均跨零');
s=page('排序与预算诊断未形成跨检查点的稳定学习优势','9 案例 × 3 种子 × 8 排序臂 × 2 预算 = 432 端点','来源：rankbudget01/summary.csv；固定重构 87,040 次、20 轮、512 顺序/合格块','60秒控制部署资源，固定工作量控制候选尝试数量。两种预算下实际路线请求数仍有差异，因此不能把跨预算差值完全归因于网络开销。');
const rb=pack['rankbudget01/summary.csv'];const raw=rb.filter(r=>!['distance','economy'].includes(r.arm));
table(s,['排序臂','60 秒相对距离 ΔU','固定工作量相对距离 ΔU'],raw.filter(r=>r.budget==='wall').map(r=>[r.arm,fmt(r.vs_distance_U),fmt(rb.find(q=>q.budget==='work'&&q.arm===r.arm)?.vs_distance_U)]),{y:167,h:360,widths:[390,380,380],size:18});note(s,'所有训练原始/校准排序相对距离版的区间均跨零；校准作用依检查点与预算变化',574);
s=page('六个十客户认证子问题：两种分车方法均达最优','有序路线枚举 + 集合划分；保留原始客户属性','来源：sized_native01r1/small_summary.csv；p9_exact_10_compiled.jsonl','最优值来自独立枚举与集合划分，不由测试算法自己定义。学习版与距离版同达最优，支持完整搜索框架，但不能区分学习模块的独立贡献。');
table(s,['方法','平均 Gap_L','最大 Gap_L','命中最优'],pack['sized_native01r1/small_summary.csv'].map(r=>[r.arm,fmt(r.gap_pct,4)+'%',fmt(r.gap_max_pct,4)+'%',r.optimal_hits+'/18']),{y:190,h:265,widths:[360,270,270,250],size:21});
text(s,'Gap_L = 100 × (U* − U) / L*',80,485,1080,43,25);note(s,'增强 ALNS 沿用百客开发时锁定的移除量 10；十客时相当于全移除');
s=page('真实规模测试明确了百客方法的适用范围','3 个母实例 × 4 个嵌套规模 × 3 种子 × 3 方法 = 108 端点','来源：sized_native01r1/scale_contrasts.csv；先母实例内平均种子','本页只覆盖三个嵌套母实例。500客下神经版受前向耗时与固定轮窗口限制，不能据百客优势延伸为大规模优势。');
table(s,['客户数','完整 − 增强 ALNS ΔU','距离 − 增强 ALNS ΔU','完整 − 距离 ΔU'],pack['sized_native01r1/scale_contrasts.csv'].map(r=>[r.N,fmt(r.order_minus_classical_U),fmt(r.distance_minus_classical_U),fmt(r.order_minus_distance_U)]),{y:193,h:315,widths:[160,330,330,330],size:19});note(s,'N=500：完整方法 7/9 端点未完成重构，返回共同初解');
s=page('规模瓶颈集中于神经前向与固定轮窗口','完整方法真实特征、掩码、重构、分车与独立评价均执行','来源：sized_native01r1/execution_summary.csv','终值只使用60秒内完成评价的可行解。前向接近整个预算时，增加模型信息没有转化为足够搜索工作量，这解释了500客结果。');
const ex=pack['sized_native01r1/execution_summary.csv'].filter(r=>r.arm==='ORDER_SPLIT');
text(s,'平均前向时间（秒）',80,150,660,25,14,C.gray);
chart(s,ex.map(r=>r.N+' 客'),[{name:'平均前向时间（秒）',values:ex.map(r=>+r.forward_s),fill:C.blue}],{h:360,legend:false});note(s,'500 客平均前向 55.35 秒；固定 1.6 秒轮窗口未留下有效重构时间');

for(const spec of content.slides){s=page(spec.title,spec.subtitle,spec.source,spec.cue);if(spec.rows)table(s,spec.headers,spec.rows,{y:spec.y||173,h:spec.height||360,widths:spec.widths,size:spec.size||18});if(spec.chart)chart(s,spec.chart.categories,spec.chart.series,{h:spec.chart.height||360});if(spec.note)note(s,spec.note,spec.noteY||603);if(spec.paragraphs)spec.paragraphs.forEach((p,i)=>text(s,p,80,185+i*105,1100,90,21));}

for(const method of content.methods){
 s=page(method.heading,method.venue,method.source,method.cue);
 const n=method.figures.length;for(let i=0;i<n;i++){const b=await fs.readFile(method.figures[i].path);s.images.add({blob:b.buffer.slice(b.byteOffset,b.byteOffset+b.byteLength),contentType:'image/png',fit:'contain',position:{left:64,top:173+i*(405/n),width:670,height:390/n}});}
 text(s,method.figureCaption,70,580,660,62,12,C.gray);
 text(s,'方法摘要',772,167,420,30,20,C.blue,true,'Panel heading');text(s,method.summary,772,207,420,164,17);
 text(s,'核心创新',772,384,420,30,20,C.blue,true,'Panel heading');method.innovations.forEach((p,i)=>text(s,`${i+1}. ${p}`,772,430+i*58,420,56,17));
 meta.at(-1).sources.push(...method.links);s.speakerNotes.text=makeSpeakerNotesParagraphs({cues:[method.cue,method.flow],sources:[method.source,...method.links]});
}
s=page('方法差异：通用构造策略与冷链经济搜索','比较目标、核心决策及求解方式；五篇均为会议论文','来源：五篇原论文；本项目 METHOD_FREEZE.md','这些工作着力解决不同问题。我们的贡献定位于静态冷链经济决策与已有解改进，避免将沿用的注意力架构或掩码训练包装为新发明。');
table(s,['方法','核心问题','主要机制','本项目的区别'],[['AM','逐点构造路线','注意力 + rollout 强化学习','已有解上的局部掩码重构'],['CaDA','多约束组合统一求解','约束提示 + 双注意力','品质与费用驱动的经济搜索'],['CaR','复杂约束与可行性精修','构造/精修联合训练','冻结模型 + 严格评价 + 分车'],['MVMoE','跨问题模型容量与迁移','稀疏专家 + 分层门控','任务内顺序—分车协同'],['RRNCO','真实非对称路网表示','ANE + NAB + 路网基准','品质衰减与车队净效益']],{y:177,h:390,widths:[140,290,360,360],size:17.5});
s=page('本项目的创新集中在顺序与经济分车的耦合','冻结掩码模型提供候选信息，经济评价统一选择车队方案','来源：同期四臂、增强 ALNS、六个精确子问题报告','最强的机制证据是两种引导条件下组合都提高净效益。将严格经济评价、跨车顺序和路线划分放进同一搜索过程，是相对通用构造模型的任务层创新。');
table(s,['贡献','实现要点','对应证据'],[['冷链经济一致性','品质折算价值 − 距离 − 制冷；硬约束复算','增强 ALNS 比较：+40.25 U'],['跨车顺序与分车耦合','相近路线分组、顺序提案、经济 DP 分车','两种引导：+60.76 / +56.78 U'],['可验证的求解行为','固定预算、独立路线评价、精确小问题','两种分车方法：18/18 命中最优']],{y:186,h:295,widths:[260,500,390],size:20});
note(s,'固定顺序下的经济分车可精确求解；整个访问顺序与车队优化仍为启发式');
s=page('证据支持百客静态冷链方法论文定位','主要优势、经济取舍与适用边界共同构成完整结论','来源：当前冻结方法与全部已完成实验','汇报结束时强调方法贡献与证据范围：当前结果支持静态百客冷链方法整合；经典任务、检查点差异和大规模瓶颈都是研究结论的一部分。');
table(s,['有证据支持的结论','适用边界'],[['固定外部面板上完整方法具有平均优势','26 个已暴露案例，不能称新盲测'],['顺序搜索—经济分车组合贡献稳定为正','组合消融，不分解归因内部算子'],['品质改善可补偿额外运输与制冷支出','参数为文献情景，未做企业实测标定'],['小规模求解可达认证最优','仅六个十客子问题'],['经典任务与大规模结果补足方法边界','学习收益并非跨任务、检查点普遍成立']],{y:176,h:390,widths:[590,560],size:20});
await fs.mkdir(ROOT+'/build',{recursive:true});await(await PresentationFile.exportPptx(P)).save(ROOT+'/build/appendix.pptx');
await fs.writeFile(ROOT+'/build/appendix_meta.json',JSON.stringify({slides:meta,tableSlides,chartSlides,fontPolicy},null,2));
console.log(`Exported ${P.slides.items.length} supplementary slides`);
