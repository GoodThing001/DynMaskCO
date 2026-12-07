import fs from 'node:fs/promises';
import {FileBlob,SpreadsheetFile} from '@oai/artifact-tool';

const base='D:/PyCharm_/MASKCO-Main/CC_Compare/results/ten_methods_20261021';
const run=base+'/run07_cada_acceptance_rf_analysis';
const dir=run+'/workbook';
const data=JSON.parse(await fs.readFile(run+'/delivery_data.json','utf8'));
const rf=JSON.parse(await fs.readFile(run+'/rf_analysis.json','utf8'));
const input=base+'/run06_routefinder_cada/recovery_r2/workbook/outputs/01a15de6/MASKCO_对比方法_数据集与指标总表_v5.xlsx';
const wb=await SpreadsheetFile.importXlsx(await FileBlob.load(input));
const saved=Object.fromEntries(wb.worksheets.items.filter(s=>s.name!=='模型性能对比').map(s=>[s.name,JSON.stringify({values:s.getUsedRange().values,formulas:s.getUsedRange().formulas})]));
const main=wb.worksheets.getItem('模型性能对比');
const before=main.getRange('A1:AA25').values;
const row=before.findIndex(r=>r[0]==='CaDA')+1;
const views=[];
function table(name,title,note,headers,rows,id){
  const s=wb.worksheets.add(name),height=Math.max(rows.length+5,8),width=headers.length;
  s.showGridLines=false;
  s.getRangeByIndexes(0,0,height,width).format={font:{name:'Arial',size:10,color:'#223750'},verticalAlignment:'center',columnWidth:23,rowHeight:26};
  s.getRange('A2').values=[[title]];s.getRange('A2').format.font={name:'Arial',size:14,bold:true,color:'#223750'};
  s.getRange('A3').values=[[note]];
  s.getRangeByIndexes(4,0,1,width).values=[headers];
  s.getRangeByIndexes(4,0,1,width).format={fill:'#FFF0E4',font:{name:'Arial',size:10,bold:true,color:'#223750'},wrapText:true,rowHeight:44,horizontalAlignment:'center'};
  if(rows.length){s.getRangeByIndexes(5,0,rows.length,width).values=rows;s.tables.add(`A5:${String.fromCharCode(64+width)}${rows.length+5}`,true,id);}
  else s.getRange('A6').values=[['未执行，无本轮测量结果']];
  if(rows.length>15)s.freezePanes.freezeRows(5);
  return s;
}
const stateRows=[['CaDA',data.state,1,data.cursor,data.new_updates,data.elapsed_s??'未启动',data.proof?.passed??'未执行',data.passed,0,data.checkpoint?.recipe??'legal_center'],['RouteFinder','本轮只分析既有日志',4685,4685,0,'未运行','本轮未重做','未完成50轮',0,'encoding_unit_rms']];
const state=table('本轮验收v6','CaDA验收与RouteFinder分析','CaDA单次接续，455次新更新上限；RF训练与推理均未运行；正式测试关闭。',['方法','本轮状态','父cursor','实际cursor','新增更新','运行秒数','下一步恢复','六条件验收','新增验证','配方'],stateRows,'Run07State');
state.getRange('B1:B8').format.columnWidth=44;state.getRange('G1:H8').format.columnWidth=28;state.getRange('F6:F7').setNumberFormat('#,##0.00');
views.push(['本轮验收v6','A1:J8','state']);

const cells=data.conditions.map(c=>[c.epoch,c.profile,c.quality,c.tasks,c.active,c.native_active.encoder_or_gnn,c.native_active.decoder,c.native_active.prompt,c.advantage,c.zero_advantage,c.entropy_all_active,c.canonical_diversity,c.profit_U,c.gradient_mean,c.native_gradient_mean.encoder_or_gnn,c.native_gradient_mean.decoder,c.native_gradient_mean.prompt]);
const cond=table('CaDA六条件v6','CaDA两轮实际梯度与方案','全活跃态熵含不同合法动作集合；固定面板另报合法返仓多选择条件熵。',['轮次','动力学','品质','任务数','非零策略梯度','encoder活跃','decoder活跃','prompt活跃','优势绝对均值','零优势比例','全活跃态熵','有向方案差异数','采样均值 U','策略梯度均值','encoder梯度均值','decoder梯度均值','prompt梯度均值'],cells,'Run07Conditions');
cond.getRange('B1:B20').format.columnWidth=26;
if(cells.length){cond.getRange(`C6:C${cells.length+5}`).setNumberFormat('0%');cond.getRange(`I6:Q${cells.length+5}`).setNumberFormat('0.000000');cond.getRange(`J6:J${cells.length+5}`).setNumberFormat('0.0%');cond.getRange(`M6:M${cells.length+5}`).setNumberFormat('#,##0.00');}
views.push(['CaDA六条件v6',`A1:I${Math.max(8,cells.length+5)}`,'conditions'],['CaDA六条件v6',`J5:Q${Math.max(8,cells.length+5)}`,'conditions_detail']);

const panels=[...data.panels].sort((a,b)=>a.cursor-b.cursor);
const prows=panels.map(r=>[r.panel,r.cursor,r.item.condition.profile,r.item.condition.minimum_quality,r.greedy_U,r.sampled_U,r.initial_U,null,r.conditional_entropy,r.canonical_distinct,r.policy_gradient,null]);
const panel=table('CaDA固定面板v6','CaDA固定r101六条件面板','固定随机流，模型解直接比较共同初解；非开发验证，未采用回退解。',['时点','cursor','动力学','品质','greedy最好 U','模型采样均值 U','共同初解 U','采样减初解 U','条件熵','有向方案差异数','策略梯度范数','采样均值变化 U'],prows,'Run07Panel');
panel.getRange('A1:A20').format.columnWidth=31;panel.getRange('C1:C20').format.columnWidth=25;
for(let i=0;i<panels.length;i++){
  const r=panels[i],j=panels.findIndex(x=>x.cursor===1&&JSON.stringify(x.item)===JSON.stringify(r.item));
  panel.getRange(`H${i+6}`).formulas=[[`=F${i+6}-G${i+6}`]];
  if(j>=0)panel.getRange(`L${i+6}`).formulas=[[`=F${i+6}-F${j+6}`]];
}
if(prows.length){panel.getRange(`D6:D${prows.length+5}`).setNumberFormat('0%');panel.getRange(`E6:H${prows.length+5}`).setNumberFormat('#,##0.00');panel.getRange(`I6:I${prows.length+5}`).setNumberFormat('0.00000000');panel.getRange(`K6:L${prows.length+5}`).setNumberFormat('#,##0.00');}
views.push(['CaDA固定面板v6',`A1:H${Math.max(8,prows.length+5)}`,'panel'],['CaDA固定面板v6',`I5:L${Math.max(8,prows.length+5)}`,'panel_detail']);

const erows=rf.epochs.filter(e=>e.complete).map(e=>[e.epoch,e.tasks,e.profit_U,e.vehicles,e.quality_loss_U,e.distance_km,e.refrigeration_U,e.depot_probability,e.log_probability_span_r101,e.raw_abs_r101,e.gradient,e.entropy_all_active]);
const analysis=table('RF收益分析v6','RouteFinder在线训练收益下降','每轮同228任务，非冻结检查点验证。动作跨度/raw尺度只覆盖r101六条件的逐步日志。',['轮次','任务数','采样净效益 U','车辆均值','品质折损 U','距离 km','制冷 U','返仓概率','r101动作跨度','r101 raw绝对均值','裁剪前梯度','全活跃态熵'],erows,'Run07RF');
analysis.getRange('C6:G23').setNumberFormat('#,##0.00');analysis.getRange('H6:L23').setNumberFormat('0.000000');
analysis.getRange('A26').values=[['第5至10轮变化']];analysis.getRange('C26:G26').values=[[null,null,null,null,null]];
for(const col of ['C','D','E','F','G'])analysis.getRange(`${col}26`).formulas=[[`=${col}13-${col}8`]];
analysis.getRange('C26:G26').setNumberFormat('#,##0.00');
analysis.getRange('A28').values=[['业务损失路径：更少返仓、路线变长，品质损失超过距离与制冷节省。']];
analysis.getRange('A29').values=[['最有支持的上游线索：未受限输出尺度扩大伴随返仓策略摆动；唯一因果尚未隔离。']];
analysis.getRange('A30').values=[['最小建议：仅在扩展层对合法输出logits做中心化RMS归一化，其余配方保持。']];
analysis.getRange('A31').values=[['下一轮建议：真实cursor4685接续559任务至5244，完整第22/23轮，最多7200秒单核，原门槛与固定面板比较，不验证。']];
analysis.getRange('A32').values=[['本轮RF数值任务为0；修复建议未实施。完整证据与局限见RF_ANALYSIS.md。']];
views.push(['RF收益分析v6','A1:H16','rf_business'],['RF收益分析v6','I5:L23','rf_scale'],['RF收益分析v6','A24:H33','rf_plan']);

main.getRange('A2').values=[['静态冷链对比方法（v6）']];
main.getRange('A3').values=[['本轮CaDA验收与RF日志分析见v6页签；历史验证及v5材料保留。正式测试关闭。']];
main.getRange(`F${row}`).values=[['本轮两轮train验收；未验证']];
main.getRange(`T${row}`).values=[[data.cursor/228]];main.getRange(`U${row}`).values=[[data.state]];
main.getRange(`V${row}:W${row}`).values=[[1,data.new_updates]];main.getRange(`Z${row}:AA${row}`).values=[['否','未证明']];
main.getRange('A24').values=[[`本轮CaDA新增方案独立重放${data.replays}份，RF仅已有日志分析；新验证0。`]];
wb.recalculate();
for(const [name,values] of Object.entries(saved)){
  const s=wb.worksheets.getItem(name);
  if(JSON.stringify({values:s.getUsedRange().values,formulas:s.getUsedRange().formulas})!==values)throw new Error('Historical tab changed: '+name);
}
const after=main.getRange('A1:AA25').values;
for(let i=5;i<17;i++)if(i!==row-1&&JSON.stringify(before[i])!==JSON.stringify(after[i]))throw new Error('Unrelated comparator row changed');
await fs.writeFile(dir+'/formula_scan.ndjson',(await wb.inspect({kind:'match',searchTerm:'#REF!|#DIV/0!|#VALUE!|#NAME\\?|#N/A|#NUM!|#NULL!|#SPILL!|#CALC!',options:{useRegex:true,maxResults:60},maxChars:2500})).ndjson);
await fs.writeFile(dir+'/key_values.ndjson',(await wb.inspect({kind:'table',range:'RF收益分析v6!C26:G26',include:'values,formulas',tableMaxRows:1,tableMaxCols:5,maxChars:2500})).ndjson);
views.push(['模型性能对比','A12:H18','main'],['模型性能对比','T12:AA18','main_status']);
for(const [sheetName,range,tag] of views){const blob=await wb.render({sheetName,range,scale:1,format:'png'});await fs.writeFile(dir+'/'+tag+'.png',new Uint8Array(await blob.arrayBuffer()));}
const output=dir+'/outputs/01a15de6';await fs.mkdir(output,{recursive:true});
await(await SpreadsheetFile.exportXlsx(wb)).save(output+'/MASKCO_对比方法_数据集与指标总表_v6.xlsx');
await fs.writeFile(dir+'/verification.json',JSON.stringify({preservedSheets:Object.keys(saved),changedComparatorRows:[row],newValidation:0,visualReviewPending:true,formalTestEnabled:false},null,2));
