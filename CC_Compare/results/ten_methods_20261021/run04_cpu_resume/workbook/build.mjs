import fs from 'node:fs/promises';
import {FileBlob,SpreadsheetFile} from '@oai/artifact-tool';
const root='D:/PyCharm_/MASKCO-Main/CC_Compare/results/ten_methods_20261021';
const dir=root+'/run04_cpu_resume/workbook';
const input=root+'/run02/workbook/outputs/01a15de6/MASKCO_对比方法_数据集与指标总表_v3.xlsx';
const wb=await SpreadsheetFile.importXlsx(await FileBlob.load(input));
const before=await wb.render({sheetName:'模型性能对比',range:'A1:H18',scale:1,format:'png'});
await fs.writeFile(dir+'/before.png',new Uint8Array(await before.arrayBuffer()));
const preserved=Object.fromEntries(wb.worksheets.items.slice(1).map(s=>[s.name,JSON.stringify({v:s.getUsedRange().values,f:s.getUsedRange().formulas})]));
const d=JSON.parse(await fs.readFile(root+'/run04_cpu_resume/stage3_summary.json','utf8'));
const old=await SpreadsheetFile.importXlsx(await FileBlob.load(root+'/run01/workbook/outputs/01a15de6/MASKCO_对比方法_数据集与指标总表_v2.xlsx'));
const history=old.worksheets.getItem('模型性能对比').getRange('A1:P26').values;
const gpu=JSON.parse(await fs.readFile(root+'/run03_gpu_parallel/gpu_training_summary.json','utf8'));
const translated=s=>s==='COMPLETED_50_CONDITION_GATE_PASSED'?'50轮完成，六条件通过':s==='COMPLETED_50_GATE_NOT_PASSED'?'50轮完成，训练门槛未通过':'未完成50轮，不新增验证';
const missing=v=>v??'n.a.';
function table(name,title,note,headers,rows,tableName){
  const s=wb.worksheets.add(name);const n=Math.max(rows.length+5,8),c=headers.length;s.showGridLines=false;
  s.getRangeByIndexes(0,0,n,c).format={font:{name:'Arial',size:10,color:'#223750'},verticalAlignment:'center',rowHeight:26,columnWidth:24};
  s.getRange('A2').values=[[title]];s.getRange('A2').format.font={name:'Arial',size:14,bold:true,color:'#223750'};
  s.getRange('A3').values=[[note]];s.getRangeByIndexes(4,0,1,c).values=[headers];
  s.getRangeByIndexes(4,0,1,c).format={fill:'#FFF0E4',font:{name:'Arial',size:10,bold:true,color:'#223750'},wrapText:true,rowHeight:42,horizontalAlignment:'center'};
  if(rows.length){s.getRangeByIndexes(5,0,rows.length,c).values=rows;s.tables.add(`A5:${String.fromCharCode(64+c)}${rows.length+5}`,true,tableName);}
  if(rows.length>15)s.freezePanes.freezeRows(5);
  return s;
}
const cpuRows=d.methods.map(m=>[m.method,m.identity?.parent_cursor??'n.a.',m.checkpoint?.cursor??'n.a.',m.checkpoint?.epochs??'n.a.',m.accounting?.new_updates??'n.a.',m.historical_last_logged_cursor,m.resume_proof?.passed?'逐项一致':'未通过',translated(m.status),m.accounting?.new_stage_elapsed_s??'n.a.',m.historical_CPU_elapsed_s,m.cumulative_CPU_elapsed_s,m.condition_review?.passed?'通过':'未通过或未完成',d.validation.some(x=>x.method===m.method)?'是':'否','未证明',m.identity?.recipe?.optimizer??'n.a.',m.checkpoint?.sha256??'n.a.',m.identity?.parent_checkpoint_sha256??'n.a.',m.checkpoint?.path??'n.a.']);
const cpu=table('CPU续训v4','第三阶段原检查点续训','保存cursor与旧日志尾部分开。新阶段最多28800秒；50轮不代表收敛。',['方法','父保存cursor','最终保存cursor','检查点轮数','本阶段新增更新','旧日志末cursor','下一步恢复','训练状态','新增阶段秒数','历史CPU秒数','累计CPU秒数','六条件门槛','新增验证','是否收敛','优化器','最终检查点SHA','父检查点SHA','证据'],cpuRows,'Stage3CPUResume');
cpu.getRange('D6:D9').setNumberFormat('0.000');cpu.getRange('I6:K9').setNumberFormat('#,##0.0');cpu.getRange('H1:H12').format.columnWidth=40;cpu.getRange('P1:R12').format.columnWidth=85;
const panelRows=[];
for(const m of d.methods)for(const x of m.fixed_panel_business_progress){const c=x.item.condition;panelRows.push([m.method,x.item.case,c.profile,c.minimum_quality,x.greedy_before_U,x.greedy_after_U,x.sampled_before_U,x.sampled_after_U,x.common_initial_U]);}
const panel=table('固定train面板v4','固定训练面板的业务收益变化','仅r101六条件，名义货值。同一诊断随机流；训练前后均恢复RNG，不计为验证。',['方法','train实例','动力学','品质下限','greedy前 U','greedy后 U','采样均值前 U','采样均值后 U','共同初解 U'],panelRows,'Stage3TrainPanel');
if(panelRows.length){panel.getRangeByIndexes(5,3,panelRows.length,1).setNumberFormat('0%');panel.getRangeByIndexes(5,4,panelRows.length,5).setNumberFormat('#,##0.00');}
const cr=d.condition_rows.map(x=>[x.method,x.epoch,x.profile,x.quality,x.tasks,x.nonzero_gradients,x.zero_advantage_fraction,x.mean_profit_U]);
const cond=table('六条件续训v4','续训六条件覆盖与退化诊断','一个原实例×一个条件为一个任务。仅统计本阶段更新，不重复计入旧日志未落盘尾部。',['方法','轮次','动力学','品质下限','任务数','非零梯度任务','零优势比例','采样均值净效益 U'],cr,'Stage3TrainConditions');
if(cr.length){cond.getRangeByIndexes(5,3,cr.length,1).setNumberFormat('0%');cond.getRangeByIndexes(5,6,cr.length,1).setNumberFormat('0.0%');cond.getRangeByIndexes(5,7,cr.length,1).setNumberFormat('#,##0.00');}
const repairRows=d.repairs.map(x=>{const r=x.records;const sel=r['selected_recipe.json'];const review=r['repair_acceptance/train_acceptance_review.json'];return [x.method,sel?.selected?.recipe??'未筛出',sel?.diagnosis_elapsed_s??'n.a.',r['repair_acceptance/resource_accounting.json']?.elapsed_s??'n.a.',review?.passed?'两轮验收通过':'适配训练未通过或未完成',review?.complete_train_tasks??r['repair_acceptance/timeout.json']?.cursor??'n.a.',review?.next_update_resume?.passed?'逐项一致':'未通过或未执行','否','未证明',r['failure.json']?.error??r['repair_acceptance/failure.json']?.error??'详见全部候选与原始诊断',root+'/run04_cpu_resume/remote/repair/'+x.method];});
const repair=table('退化修复v4','CaDA与RouteFinder独立修复分支','各最多两种预先声明的单因素配方。诊断最多1小时，选定后两轮验收最多1小时；不扩训、不验证。',['方法','筛选配方','诊断秒数','两轮验收秒数','训练状态','验收更新数','下一步恢复','允许验证','是否收敛','失败与限制','证据'],repairRows,'Stage3Repairs');
repair.getRange('B1:B10').format.columnWidth=38;repair.getRange('E1:E10').format.columnWidth=42;repair.getRange('J1:K10').format.columnWidth=90;
const vr=d.validation.map(x=>[x.method,x.case,x.status,x.feasible?1:0,missing(x.selected_U),missing(x.model_U),missing(x.initial_U),x.origin,x.elapsed_s,x.configuration_id,...['1','10','60'].map(t=>missing(x.anytime[t]?.incumbent?.score?.net_benefit_U)),x.failure??'',x.evidence]);
const val=table('新增验证v4','第三阶段封存50轮检查点的一次开发验证','仅原CPU四方法允许预约；C2四例各60秒。模型最好解、共同初解回退及逾时结果分开。',['方法','实例','状态','严格可行','预算内净效益 U','模型最好 U','共同初解 U','最终来源','实测秒数','配置ID','1秒净效益 U','10秒净效益 U','60秒净效益 U','失败','证据'],vr,'Stage3Validation');
val.getRange('C1:C25').format.columnWidth=34;val.getRange('H1:H25').format.columnWidth=44;val.getRange('J1:J25').format.columnWidth=85;val.getRange('N1:O25').format.columnWidth=90;
val.getRange('K6:M21').setNumberFormat('#,##0.00');val.getRange('I6:I21').setNumberFormat('0.000');
if(vr.length)val.getRangeByIndexes(5,4,vr.length,3).setNumberFormat('#,##0.00');else val.getRange('A7').values=[['本轮没有符合门槛的新验证。主表保留历史run01值及原身份。']];
const budgetRows=Object.entries(d.global_budget).map(([name,v])=>[name,v.used,v.cap,v.known_legacy_ids,v.legacy_floor,v.new_ids,name==='MASKCO-base|0'?'禁止新增':'按规范方法身份累计']);
table('累计预算v4','交付时活动项目全局预算','预约前合并更晚登记；失败和功能配置保留计数。MASKCO-base第0折12/12。',['方法/折','累计已用','上限','已知旧ID数','历史下限','登记ID数','说明'],budgetRows,'Stage3GlobalBudget');
const main=wb.worksheets.getItem('模型性能对比');const mainValues=main.getRange('A1:U26').values;
main.getRange('A2').values=[['静态冷链复现第三阶段（v4）']];main.getRange('A3').values=[['本轮无新验证者保留run01历史成绩和原身份；训练净效益不填入验证列。正式测试关闭，收敛均未证明。']];
main.getRange('R5:AA5').values=[['run04模型最好均值 U','run04初解回退例数','CPU最终检查点轮数','run04训练状态','原保存cursor','本阶段新增更新','run02旧日志末cursor','独立GPU轮数','本轮新增验证','是否收敛']];
main.getRange('R5:AA5').format={fill:'#FFF0E4',font:{name:'Arial',size:10,bold:true,color:'#223750'},wrapText:true,rowHeight:48};
main.getRange('V1:AA26').format.columnWidth=25;main.getRange('U1:U26').format.columnWidth=46;
for(const m of d.methods){
  const i=mainValues.findIndex(x=>x[0]===m.method),row=i+1;if(i<5)throw new Error('Missing main method '+m.method);
  const values=d.validation.filter(x=>x.method===m.method);const prior=history.find(x=>x[0]===m.method);
  if(!values.length){main.getRange(`F${row}`).values=[['历史run01；本轮未验证']];main.getRange(`G${row}:P${row}`).values=[prior.slice(6,16)];}
  else {
    main.getRange(`F${row}`).values=[['第三阶段单折开发验证']];main.getRange(`G${row}:J${row}`).values=[['c205','c206','c207','c208'].map(c=>values.find(x=>x.case===c)?.selected_U??'n.a.')];
    main.getRange(`K${row}`).formulas=[[`=IF(COUNT(G${row}:J${row})=4,AVERAGE(G${row}:J${row}),"n.a.")`]];
    main.getRange(`L${row}`).values=[[values.length===4&&values.every(x=>Number.isFinite(x.equivalent_loss_U))?values.reduce((s,x)=>s+x.equivalent_loss_U,0)/4:'n.a.']];main.getRange(`M${row}`).values=[[values.filter(x=>x.feasible).length/4]];main.getRange(`N${row}`).values=[[values.reduce((s,x)=>s+x.elapsed_s,0)/values.length]];main.getRange(`P${row}`).values=[[values.filter(x=>x.failure||!Number.isFinite(x.selected_U)).length/4]];
  }
  main.getRange(`R${row}:AA${row}`).values=[[values.length===4&&values.every(x=>Number.isFinite(x.model_U))?values.reduce((s,x)=>s+x.model_U,0)/4:'n.a.',values.length?values.filter(x=>x.origin==='COMMON_ONLINE_INITIALIZER').length:'n.a.',m.checkpoint?.epochs??'n.a.',translated(m.status),m.identity?.parent_cursor??'n.a.',m.accounting?.new_updates??'n.a.',m.historical_last_logged_cursor,gpu.branches.find(x=>x.method===m.method&&x.revision==='r2')?.epochs??'n.a.',values.length?'是':'否','未证明']];
}
for(const r of d.repairs){
  const row=mainValues.findIndex(x=>x[0]===r.method)+1;
  const passed=r.records['repair_acceptance/train_acceptance_review.json']?.passed;
  main.getRange(`F${row}`).values=[[passed?'两轮修复验收通过；仅train':'两轮修复验收未通过']];
  main.getRange(`U${row}`).values=[[passed?'独立修复两轮通过；本轮未验证':'独立修复两轮未通过；本轮未验证']];
  main.getRange(`Z${row}:AA${row}`).values=[['否','未证明']];
}
main.getRange('F6:F17').format.wrapText=true;main.getRange('T6:T17').setNumberFormat('0.000');main.getRange('Y6:Y17').setNumberFormat('0.000');
main.getRange('A23').values=[['历史完整路线重放：CPU 103997份＋GPU 68848份＝172845份方案；review02仅重复分层432份，均非独立实例数。']];
main.getRange('A24').values=[[`本阶段新增独立完整路线重放：${d.new_route_replays}份。详细训练与验证身份见新增v4页签。`]];
wb.recalculate();
for(const [name,expected] of Object.entries(preserved)){const s=wb.worksheets.getItem(name);if(JSON.stringify({v:s.getUsedRange().values,f:s.getUsedRange().formulas})!==expected)throw new Error('Unrelated sheet changed: '+name);}
await fs.writeFile(dir+'/formula_scan.ndjson',(await wb.inspect({kind:'match',searchTerm:'#REF!|#DIV/0!|#VALUE!|#NAME\\?|#N/A|#NUM!|#NULL!|#SPILL!|#CALC!',options:{useRegex:true,maxResults:100},summary:'final v4 error scan'})).ndjson);
const previews=[['模型性能对比','A1:H18','summary'],['模型性能对比','R1:AA18','state'],['CPU续训v4','A1:H12','cpu'],['固定train面板v4','A1:I15','panel'],['固定train面板v4','A16:I29','panel_tail'],['六条件续训v4','A1:H15','conditions'],['退化修复v4','A1:I10','repairs'],['新增验证v4','A1:I21','validation'],['新增验证v4','K5:M21','anytime'],['累计预算v4','A1:G15','budget']];
for(const [name,range,tag] of previews){const blob=await wb.render({sheetName:name,range,scale:1,format:'png'});await fs.writeFile(`${dir}/${tag}.png`,new Uint8Array(await blob.arrayBuffer()));}
const output=dir+'/outputs/01a15de6';await fs.mkdir(output,{recursive:true});await(await SpreadsheetFile.exportXlsx(wb)).save(output+'/MASKCO_对比方法_数据集与指标总表_v4.xlsx');
await fs.writeFile(dir+'/verification.json',JSON.stringify({preservedSheets:Object.keys(preserved),cpuMethods:d.methods.length,repairMethods:d.repairs.length,newValidationRows:d.validation.length,formalTestEnabled:false,visualReviewPending:true},null,2));
