import fs from 'node:fs/promises';
import {FileBlob,SpreadsheetFile} from '@oai/artifact-tool';

const base='D:/PyCharm_/MASKCO-Main/CC_Compare/results/ten_methods_20261021';
const run=base+'/run08_rf_paired_diagnostic',dir=run+'/workbook';
const data=JSON.parse(await fs.readFile(run+'/delivery_data.json','utf8'));
const {summary,paired,methods,matrix}=data;
const wb=await SpreadsheetFile.importXlsx(await FileBlob.load(base+'/run07_cada_acceptance_rf_analysis/workbook/outputs/01a15de6/MASKCO_对比方法_数据集与指标总表_v6.xlsx'));
const saved=Object.fromEntries(wb.worksheets.items.filter(s=>s.name!=='模型性能对比').map(s=>[s.name,JSON.stringify({values:s.getUsedRange().values,formulas:s.getUsedRange().formulas})]));
const main=wb.worksheets.getItem('模型性能对比'),oldMain=main.getRange('A1:AA25').values;
const views=[];
const letters=n=>{let s='';while(n){n--;s=String.fromCharCode(65+n%26)+s;n=Math.floor(n/26);}return s;};
function sheet(name,title,note){
 const s=wb.worksheets.add(name);s.showGridLines=false;
 s.getRange('A1:N44').format={font:{name:'Arial',size:10,color:'#223750'},verticalAlignment:'center',columnWidth:23,rowHeight:26};
 s.getRange('A2').values=[[title]];s.getRange('A2').format.font={name:'Arial',size:14,bold:true,color:'#223750'};
 s.getRange('A3').values=[[note]];return s;
}
function table(s,start,headers,rows,id){
 const width=headers.length;
 s.getRangeByIndexes(start-1,0,1,width).values=[headers];
 s.getRangeByIndexes(start-1,0,1,width).format={fill:'#FFF0E4',font:{name:'Arial',size:10,bold:true,color:'#223750'},wrapText:true,rowHeight:44,horizontalAlignment:'center'};
 if(rows.length){const body=s.getRangeByIndexes(start,0,rows.length,width);body.values=rows;body.format={font:{name:'Arial',size:10,color:'#223750'},verticalAlignment:'center',rowHeight:26};s.tables.add(`A${start}:${letters(width)}${start+rows.length}`,true,id);}
 else s.getRange(`A${start+1}`).values=[['未完成，没有本轮数值记录']];
}
const stateLabel=b=>{
 const x=summary.branches[b],r=x.records??{};
 return r['complete.json']?'诊断完成':r['failure.json']?'数值失败':r['timeout.json']?'超时未完整':x.not_started?'准入超限，未启动':'未完成';
};
const state=sheet('RF配对v7','RouteFinder配对诊断','相同父cursor4685；A原配方，B为新配方warm-start。门槛与面板在启动前固定。');
const stateRows=['A','B'].map(b=>{const x=summary.branches[b],r=x.records??{},a=r['resource_accounting.json']??{};return[b,stateLabel(b),4685,a.cursor??'无新检查点',x.new_updates,a.elapsed_s??'未启动',r['next_update_resume.json']?.passed??'未执行',r['epoch22_review.json']?.passed??'未完成',r['epoch23_review.json']?.passed??'未完成',x.started?.cpu??'未占用'];});
table(state,5,['分支','实际状态','父cursor','保存cursor','新增正式任务','运行秒数','恢复一致性','第22轮门槛','第23轮门槛','单核CPU'],stateRows,'Run08State');
state.getRange('B1:B40').format.columnWidth=29;state.getRange('F6:F7').setNumberFormat('#,##0.00');
const avgKeys=['profit_U','quality_loss_U','distance_cost_U','cooling_U','vehicles','model_minus_initial_U','effective_multichoice_entropy','legal_depot_probability'];
const starts=[['A','before'],['B','before'],['A','after'],['B','after']];
const avgs=starts.map(([b,w])=>{const a=paired.averages.find(a=>a.branch===b&&a.when===w&&a.scope==='all24');return[b,w==='before'?'起点':'终点',...avgKeys.map(k=>a?.[k]??'未完成')];});
table(state,10,['分支','时点','净效益 U','品质折损 U','距离费用 U','制冷费用 U','车辆均值','模型减共同初解 U','有效多选择熵','合法返仓概率'],avgs,'Run08Averages');
state.getRange('C11:H14').setNumberFormat('#,##0.00');state.getRange('I11:J14').setNumberFormat('0.000000');
const names=[['Bstart_minus_Astart','同父起点 B减A',12,11],['Aend_minus_Astart','A终点减A起点',13,11],['Bend_minus_Bstart','B终点减B起点',14,12],['Bend_minus_Aend','终点 B减A',14,13]];
const diffRows=names.map(([id,label])=>[label,...avgKeys.map(k=>paired.differences.find(d=>d.comparison===id&&d.scope==='all24')?.[k]??'未完成')]);
table(state,17,['配对差额','净效益 U','品质折损 U','距离费用 U','制冷费用 U','车辆变化','初解差额变化 U','多选择熵变化','返仓概率变化'],diffRows,'Run08Differences');
for(let i=0;i<names.length;i++)if(paired.differences.some(d=>d.comparison===names[i][0]&&d.scope==='all24'))for(let j=0;j<8;j++)state.getRange(`${letters(j+2)}${i+18}`).formulas=[[`=${letters(j+3)}${names[i][2]}-${letters(j+3)}${names[i][3]}`]];
state.getRange('B18:G21').setNumberFormat('#,##0.00');state.getRange('H18:I21').setNumberFormat('0.000000');
table(state,24,['放行条件','是否满足'],Object.entries(paired.gates).map(([k,v])=>[k,v??'未完成']),'Run08Gates');
state.getRange('A25:A29').format.columnWidth=38;
state.getRange('A32').values=[[paired.release?'唯一建议：RF进入下一阶段，后续训练/验证仅计划。':'唯一建议：以现有六项开发基准收口，不追加RF原样长训。']];
state.getRange('A33').values=[['本轮验证0，正式测试关闭。无对照或未完成记录不填零，也不放行。']];
views.push(['RF配对v7','A1:J15','state'],['RF配对v7','A17:I33','decision']);

const panels=sheet('RF面板v7','固定train面板逐项结果','r101/r201/rc101/rc201，各六条件；三个预登记种子先在每case-condition内平均。');
const pRows=summary.train_panels.map(x=>[x.branch,x.when==='before'?'起点':'终点',x.case,x.condition.profile,x.condition.minimum_quality,x.profit_U,x.quality_loss_U,x.distance_cost_U,x.cooling_U,x.vehicles,x.model_minus_initial_U,x.effective_multichoice_entropy,x.legal_depot_probability,x.canonical_distinct_solutions]);
table(panels,5,['分支','时点','实例','动力学','品质','模型净效益 U','品质折损 U','距离费用 U','制冷费用 U','车辆','模型减初解 U','多选择熵','返仓概率','有向方案差异'],pRows,'Run08Panel');
panels.getRange('D1:D110').format.columnWidth=26;
if(pRows.length){panels.getRange(`E6:E${pRows.length+5}`).setNumberFormat('0%');panels.getRange(`F6:K${pRows.length+5}`).setNumberFormat('#,##0.00');panels.getRange(`L6:N${pRows.length+5}`).setNumberFormat('0.000000');panels.freezePanes.freezeRows(5);}
views.push(['RF面板v7',`A1:H${Math.min(18,pRows.length+6)}`,'panel'],['RF面板v7',`I5:N${Math.min(18,pRows.length+6)}`,'panel_detail']);
const aggStart=Math.max(12,pRows.length+9);
const aggregateRows=paired.averages.map(x=>[x.branch,x.when==='before'?'起点':'终点',x.scope==='all24'?'24项等权均值':x.scope==='main80'?'主条件80%':JSON.parse(x.scope).profile+' '+Math.round(JSON.parse(x.scope).minimum_quality*100)+'%',x.cells,x.profit_U,x.quality_loss_U,x.distance_cost_U,x.cooling_U,x.vehicles,x.effective_multichoice_entropy,x.legal_depot_probability]);
table(panels,aggStart,['分支','时点','条件汇总','等权项数','净效益 U','品质折损 U','距离费用 U','制冷费用 U','车辆','多选择熵','返仓概率'],aggregateRows,'Run08PanelConditions');
panels.getRange(`C${aggStart}:C${aggStart+Math.max(aggregateRows.length,1)}`).format.columnWidth=29;
if(aggregateRows.length){panels.getRange(`E${aggStart+1}:I${aggStart+aggregateRows.length}`).setNumberFormat('#,##0.00');panels.getRange(`J${aggStart+1}:K${aggStart+aggregateRows.length}`).setNumberFormat('0.000000');}
views.push(['RF面板v7',`A${aggStart}:K${aggStart+Math.max(aggregateRows.length,1)}`,'panel_aggregate']);

const cells=sheet('RF六条件v7','第22、23完整轮次的六条件','不将补完第21轮的局部任务当完整轮次；按原学习门槛逐条件判断。');
const cRows=summary.condition_rows.filter(x=>[22,23].includes(x.epoch)).map(x=>[x.branch,x.epoch,x.condition.profile,x.condition.minimum_quality,x.tasks,x.active,x.zero_advantage_fraction,x.native_active.encoder_or_gnn,x.native_active.decoder,x.profit_U,x.quality_loss_U,x.distance_cost_U,x.cooling_U,x.mean_gradient]);
table(cells,5,['分支','轮次','动力学','品质','任务数','非零策略梯度','零优势比例','encoder活跃','decoder活跃','采样净效益 U','品质折损 U','距离费用 U','制冷费用 U','裁剪前梯度'],cRows,'Run08Conditions');
cells.getRange('C1:C35').format.columnWidth=26;
if(cRows.length){cells.getRange(`D6:D${cRows.length+5}`).setNumberFormat('0%');cells.getRange(`G6:G${cRows.length+5}`).setNumberFormat('0.0%');cells.getRange(`J6:N${cRows.length+5}`).setNumberFormat('#,##0.00');cells.freezePanes.freezeRows(5);}
views.push(['RF六条件v7',`A1:I${Math.min(18,cRows.length+6)}`,'conditions'],['RF六条件v7',`J5:N${Math.min(18,cRows.length+6)}`,'conditions_detail']);

const methodSheet=sheet('方法状态v7','十项对比方法当前状态','六项已有合格开发基准保留；formal_comparison_qualified全部为false。');
const label=m=>m.development_baseline_usable?'合格开发基准':m.method==='CaDA'?'两轮验收未通过，停止追加':m.method==='RouteFinder'?(paired.release?'配对放行，后续未执行':'未形成合格新开发验证'):'距离代理控制';
table(methodSheet,5,['方法','现行结论','训练更新数','训练状态','正式比较合格','最新证据'],methods.map(m=>[m.method,label(m),m.training_updates??'不适用',m.training_status,m.formal_comparison_qualified,m.current_result??'见本轮报告']),'Run08Methods');
methodSheet.getRange('A1:A17').format.columnWidth=24;methodSheet.getRange('B1:B17').format.columnWidth=41;methodSheet.getRange('D1:D17').format.columnWidth=72;methodSheet.getRange('F1:F17').format.columnWidth=110;
views.push(['方法状态v7','A1:E16','methods'],['方法状态v7','F5:F16','method_sources']);

const plan=sheet('拟议矩阵v7','统一开发重复求解计划','仅计划，未预约、未运行。1000为原验证种子；1001/1002需另行授权。');
table(plan,5,['方法','搜索种子','实例组','单例秒','物理核','配置当前占用','额度上限','本行新增配置上限','预约状态'],matrix.configurations.map(c=>{const a=matrix.counts.find(x=>x.method===c.method);return[c.method,c.seed,'c205—c208',60,1,a.current_used,12,1,'未预约，未运行'];}),'Run08Matrix');
plan.getRange('A1:A30').format.columnWidth=26;plan.getRange('I1:I30').format.columnWidth=31;
plan.getRange('A28').values=[[`合计${matrix.solve_units}个求解单元，在线CPU预算${matrix.online_cpu_seconds}秒。每个真实配置先原子预约；失败不退款。`]];
plan.getRange('A29').values=[[`每方法最多新增3配置，全批最多${matrix.configurations.length}配置；四个实例共享一份配置登记。`]];
views.push(['拟议矩阵v7','A1:I16','matrix'],['拟议矩阵v7','A17:I29','matrix_tail']);

const rfRow=oldMain.findIndex(r=>r[0]==='RouteFinder')+1;
main.getRange('A2').values=[['静态冷链对比方法（v7）']];main.getRange('A3').values=[['本轮RF配对诊断及方法状态见v7页；六项既有开发基准保留，正式测试关闭。']];
main.getRange(`F${rfRow}`).values=[['A','B'].some(b=>summary.branches[b].started)?['本轮配对train诊断；未新增验证']:['准入超限，配对未启动；未验证']];main.getRange(`U${rfRow}`).values=[[paired.release?'配对放行，后续训练未执行':'未放行，现有六项开发基准收口']];
main.getRange(`F${rfRow}`).format.wrapText=true;main.getRange(`U${rfRow}`).format.wrapText=true;
main.getRange(`T${rfRow}`).values=[[Math.max(...['A','B'].map(b=>summary.branches[b].records?.['resource_accounting.json']?.cursor??4685))/228]];
main.getRange(`V${rfRow}:W${rfRow}`).values=[[4685,['A','B'].reduce((n,b)=>n+summary.branches[b].new_updates,0)]];
main.getRange(`Z${rfRow}:AA${rfRow}`).values=[['否','未证明']];
main.getRange('A24').values=[[`run08新增路线重放${summary.new_route_replays}份；本轮新验证0。RF配对更新数按分支单列。`]];
wb.recalculate();
for(const [name,value] of Object.entries(saved)){const s=wb.worksheets.getItem(name);if(JSON.stringify({values:s.getUsedRange().values,formulas:s.getUsedRange().formulas})!==value)throw new Error('Historical sheet changed: '+name);}
const newMain=main.getRange('A1:AA25').values;
for(let i=5;i<17;i++)if(i!==rfRow-1&&JSON.stringify(newMain[i])!==JSON.stringify(oldMain[i]))throw new Error('Unrelated comparator changed');
await fs.writeFile(dir+'/formula_scan.ndjson',(await wb.inspect({kind:'match',searchTerm:'#REF!|#DIV/0!|#VALUE!|#NAME\\?|#N/A|#NUM!|#NULL!|#SPILL!|#CALC!',options:{useRegex:true,maxResults:60},maxChars:2500})).ndjson);
await fs.writeFile(dir+'/key_values.ndjson',(await wb.inspect({kind:'table',range:'RF配对v7!A10:J21',include:'values,formulas',tableMaxRows:12,tableMaxCols:10,maxChars:3000})).ndjson);
views.push(['模型性能对比','A12:H17','main'],['模型性能对比','T12:AA17','main_status']);
for(const [sheetName,range,tag] of views){if(await fs.stat(dir+'/'+tag+'.png').then(()=>true).catch(()=>false)&&!['state','main','main_status'].includes(tag))continue;const blob=await wb.render({sheetName,range,scale:1,format:'png'});await fs.writeFile(dir+'/'+tag+'.png',new Uint8Array(await blob.arrayBuffer()));}
await fs.mkdir(dir+'/outputs/01a15de6',{recursive:true});
await(await SpreadsheetFile.exportXlsx(wb)).save(dir+'/outputs/01a15de6/MASKCO_对比方法_数据集与指标总表_v7.xlsx');
await fs.writeFile(dir+'/verification.json',JSON.stringify({preservedSheets:Object.keys(saved),changedComparatorRows:[rfRow],newValidation:0,visualReviewPending:true,formalTestEnabled:false},null,2));
