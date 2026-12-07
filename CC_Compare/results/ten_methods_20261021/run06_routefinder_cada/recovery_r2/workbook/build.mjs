import fs from 'node:fs/promises';
import {FileBlob,SpreadsheetFile} from '@oai/artifact-tool';

const base='D:/PyCharm_/MASKCO-Main/CC_Compare/results/ten_methods_20261021';
const directory=base+'/run06_routefinder_cada/recovery_r2/workbook';
const input=base+'/run04_cpu_resume/workbook/outputs/01a15de6/MASKCO_对比方法_数据集与指标总表_v4.xlsx';
const d=JSON.parse(await fs.readFile(base+'/run06_routefinder_cada/recovery_r2/summary.json','utf8'));
const wb=await SpreadsheetFile.importXlsx(await FileBlob.load(input));
const preserved=Object.fromEntries(wb.worksheets.items.slice(1).map(s=>[s.name,JSON.stringify({values:s.getUsedRange().values,formulas:s.getUsedRange().formulas})]));
const main=wb.worksheets.getItem('模型性能对比');
const originalMain=main.getRange('A1:AA25').values;
const previews=[];
const missing=v=>v??'未完成';
function table(name,title,note,headers,rows,id){
  const sheet=wb.worksheets.add(name),height=Math.max(rows.length+5,8),width=headers.length;
  sheet.showGridLines=false;
  sheet.getRangeByIndexes(0,0,height,width).format={font:{name:'Arial',size:10,color:'#223750'},verticalAlignment:'center',columnWidth:24,rowHeight:26};
  sheet.getRange('A2').values=[[title]];sheet.getRange('A2').format.font={name:'Arial',size:14,bold:true,color:'#223750'};
  sheet.getRange('A3').values=[[note]];
  sheet.getRangeByIndexes(4,0,1,width).values=[headers];
  sheet.getRangeByIndexes(4,0,1,width).format={fill:'#FFF0E4',font:{name:'Arial',size:10,bold:true,color:'#223750'},wrapText:true,rowHeight:44,horizontalAlignment:'center'};
  if(rows.length){sheet.getRangeByIndexes(5,0,rows.length,width).values=rows;sheet.tables.add(`A5:${String.fromCharCode(64+width)}${rows.length+5}`,true,id);}
  else sheet.getRange('A6').values=[['本轮没有该类结果。']];
  if(rows.length>15)sheet.freezePanes.freezeRows(5);
  return sheet;
}
function checkpoint(m){return [...m.checkpoints].sort((a,b)=>b.cursor-a.cursor||Number(/[\\/]epoch50\.pt$/.test(b.path))-Number(/[\\/]epoch50\.pt$/.test(a.path)))[0];}
function status(m){
  if(m.not_started)return '资源准入未通过，未启动';
  if(m.records['failure.json'])return '运行失败，保留已有证据';
  if(m.records['degeneration_stop.json'])return '持续退化，安全停止';
  if(m.records['timeout.json'])return '时限内未完成';
  if(m.method==='RouteFinder')return m.records['training50_review.json']?.passed?'50轮六条件通过':'50轮未通过或未完成';
  return m.records['complete.json']?.status??'两轮验收未完成';
}
const stateRows=d.methods.map(m=>{const cp=checkpoint(m),r=m.records;return [m.method,status(m),m.method==='RouteFinder'?456:1,cp?.cursor??1,cp?cp.cursor/228:1/228,m.method==='RouteFinder'?'50轮未完成；第20轮通过':'456任务未完成',r['next_update_resume.json']?.passed??r['acceptance/next_update_resume.json']?.passed??'未执行',r['resource_accounting.json']?.elapsed_s??'未启动',m.launch?.cpu??'未分配',cp?.recipe??'legal_center',cp?.sha256??'无',cp?.path??'无',m.launch?.command.join(' ')??'未启动'];});
const states=table('续训修复状态v5','RouteFinder与CaDA本轮状态','新增训练与历史50轮分开。CaDA保留原cursor1，r2新增0；RF末完整轮20，正式测试关闭。',['方法','本轮状态','接续cursor','新分支保存cursor','保存轮数','六条件门槛','真实下一步恢复','数值进程秒数','单核CPU','配方','检查点SHA','本地检查点','真实命令'],stateRows,'Run06State');
states.getRange('F1:F8').format.columnWidth=44;states.getRange('B1:B8').format.columnWidth=44;states.getRange('J1:J8').format.columnWidth=28;states.getRange('K1:M8').format.columnWidth=85;states.getRange('E6:E7').setNumberFormat('0.000');states.getRange('H6:H7').setNumberFormat('#,##0.0');
previews.push(['续训修复状态v5','A1:I8','state']);

const cada=d.methods.find(m=>m.method==='CaDA');const cause=cada.records['chain_cause.json'];const selection=cada.records['selected_recipe.json'];
const chainRows=[['诊断起点','author_coordinate_range epoch2，模型及AdamW状态暖启动'],['优势绝对均值',cause?.advantage_abs_mean??'未执行'],['策略梯度范数',cause?.policy_gradient??'未执行'],['非强制动作raw梯度全零',cause?.nonforced_raw_gradient_all_zero??'未执行'],['tanh输出收到反向梯度',cause?.nonforced_tanh_output_gradient_present??'未执行'],['非强制合法动作tanh导数全为零',cause?.nonforced_tanh_derivative_all_exact_zero??'未执行'],['全梯度链requires_grad',cause?.all_stages_require_grad??'未执行'],['强制首动作排除',cause?.forced_first_excluded??'未执行'],['证据支持原因','float32原生tanh饱和，其导数全零；优势非零'],['选定配方',selection?.selected?.recipe??'无合格配方'],['已保存正式验收cursor',cada.records['complete.json']?.cursor??1],['验证','未验证；r2因准入时限未启动']];
const chain=table('CaDA梯度链v5','CaDA零梯度定位与修复','非零优势与零策略梯度分开；权重衰减不算策略学习。',['项目','实际证据'],chainRows,'Run06CaDAChain');
chain.getRange('A1:A18').format.columnWidth=44;chain.getRange('B1:B18').format.columnWidth=110;
previews.push(['CaDA梯度链v5','A1:B18','chain']);

const panelRows=d.train_panels.map(r=>[r.method,r.panel,r.item.case,r.item.condition.profile,r.item.condition.minimum_quality,r.greedy_U,r.sampled_U,r.initial_U,r.sampled_minus_initial_U,r.conditional_entropy,r.canonical_distinct,r.cursor,null,null,r.policy_gradient]);
const panel=table('固定train面板v5','固定r101六条件业务面板','名义货值，同一随机流。面板梯度为反向传播观测，不执行优化器步；前后恢复模型和RNG。',['方法','时点','原train实例','动力学','品质','greedy最好 U','采样均值 U','共同初解 U','采样减初解 U','条件熵','方案差异数','cursor','greedy变化 U','采样均值变化 U','策略梯度范数'],panelRows,'Run06TrainPanel');
for(let i=0;i<d.train_panels.length;i++){
  const r=d.train_panels[i],j=d.train_panels.findIndex(b=>b.method===r.method&&b.panel==='train_panel_before'&&JSON.stringify(b.item)===JSON.stringify(r.item));
  if(j>=0)panel.getRange(`M${i+6}:N${i+6}`).formulas=[[`=F${i+6}-F${j+6}`,`=G${i+6}-G${j+6}`]];
}
panel.getRange('B1:B60').format.columnWidth=34;panel.getRange('D1:D60').format.columnWidth=25;
if(panelRows.length){panel.getRangeByIndexes(5,4,panelRows.length,1).setNumberFormat('0%');panel.getRangeByIndexes(5,5,panelRows.length,4).setNumberFormat('#,##0.00');panel.getRangeByIndexes(5,9,panelRows.length,1).setNumberFormat('0.000000');}
previews.push(['固定train面板v5','A1:I17','panel'],['固定train面板v5','J5:O17','panel_entropy']);

const conditionRows=d.condition_rows.map(r=>[r.method,r.epoch===21?'第21轮未完成':'正式接续',r.epoch,r.profile,r.quality,r.tasks,r.nonzero_gradients,r.zero_advantage_fraction,r.native_active.encoder_or_gnn,r.native_active.decoder,r.native_active.prompt,r.mean_profit_U]);
const condition=table('六条件验收v5','本轮六条件任务与原生梯度','第20轮完整六条件各38任务；第21轮部分任务单列，不计完整验收轮。',['方法','分支','轮次','动力学','品质','任务数','非零策略梯度','零优势比例','encoder活跃任务','decoder活跃任务','prompt活跃任务','采样均值 U'],conditionRows,'Run06Conditions');
if(conditionRows.length){condition.getRangeByIndexes(5,4,conditionRows.length,1).setNumberFormat('0%');condition.getRangeByIndexes(5,7,conditionRows.length,1).setNumberFormat('0.0%');condition.getRangeByIndexes(5,11,conditionRows.length,1).setNumberFormat('#,##0.00');}
previews.push(['六条件验收v5','A1:L7','conditions_head']);
previews.push(['六条件验收v5',`A${Math.max(1,conditionRows.length-8)}:L${Math.max(10,conditionRows.length+5)}`,'conditions']);

const validationRows=d.validation.map(r=>[r.case,r.feasible,r.selected_U??'无预算内解',r.model_U??'无模型解',r.initial_U??'无初解',r.origin,...['1','10','60'].map(t=>r.anytime[t]?.incumbent?.score?.net_benefit_U??'无预算内解'),r.elapsed_s,r.failure??'',r.configuration_id,r.evidence]);
const validation=table('新增验证v5','RouteFinder epoch50一次开发验证','fold0 c205—c208，main_Product1、品质80%、名义货值。每例60秒单CPU核。',['实例','严格可行','采用解 U','模型最好 U','共同初解 U','最终来源','1秒 U','10秒 U','60秒 U','实测秒数','真实失败','配置ID','证据'],validationRows,'Run06Validation');
validation.getRange('F1:F10').format.columnWidth=40;validation.getRange('K1:M10').format.columnWidth=75;
if(validationRows.length){validation.getRange('C6:E9').setNumberFormat('#,##0.00');validation.getRange('G6:I9').setNumberFormat('#,##0.00');validation.getRange('J6:J9').setNumberFormat('0.000');}
previews.push(['新增验证v5','A1:J10','validation']);

main.getRange('A2').values=[['静态冷链对比方法（v5）']];
main.getRange('A3').values=[['RF/CaDA本轮见v5页签；其余方法保留历史验证与原身份。正式测试关闭，收敛未证明。']];
const changedRows=[];
for(const m of d.methods){
  const row=originalMain.findIndex(r=>r[0]===m.method)+1;if(row<6)throw new Error('Missing comparator row');changedRows.push(row);
  const cp=checkpoint(m),qualifies=m.records['training50_review.json']?.passed;
  const valid=d.validation.filter(v=>v.method===m.method),complete=valid.length===4&&valid.every(v=>v.feasible&&!v.failure&&Number.isFinite(v.selected_U));
  main.getRange(`F${row}`).values=[[complete?'本轮单折开发验证':m.method==='CaDA'?'本轮仅train，未验证':status(m)+'；未验证']];
  main.getRange(`U${row}`).values=[[status(m)]];
  main.getRange(`T${row}`).values=[[cp?cp.cursor/228:(m.method==='CaDA'?1/228:2)]];
  main.getRange(`V${row}:W${row}`).values=[[m.method==='RouteFinder'?456:1,cp?cp.cursor-(m.method==='RouteFinder'?456:1):0]];
  main.getRange(`Z${row}:AA${row}`).values=[[complete?'是':'否','未证明']];
  if(complete){
    if(!qualifies)throw new Error('Validation without epoch50 gate');
    main.getRange(`G${row}:J${row}`).values=[['c205','c206','c207','c208'].map(c=>valid.find(v=>v.case===c).selected_U)];
    main.getRange(`K${row}`).formulas=[[`=AVERAGE(G${row}:J${row})`]];
    main.getRange(`L${row}:N${row}`).values=[[valid.reduce((s,v)=>s+v.equivalent_loss_U,0)/4,1,valid.reduce((s,v)=>s+v.elapsed_s,0)/4]];
    main.getRange(`P${row}`).values=[[0]];
    main.getRange(`R${row}:S${row}`).values=[[valid.every(v=>Number.isFinite(v.model_U))?valid.reduce((s,v)=>s+v.model_U,0)/4:'无完整模型解',valid.filter(v=>v.origin==='COMMON_ONLINE_INITIALIZER').length]];
  }
}
main.getRange('U5').values=[['当前CPU训练状态']];
main.getRange('A24').values=[[`本轮新增独立完整路线重放${d.new_route_replays}份；RF/CaDA新证据见v5页签，v4页签保留。`]];
wb.recalculate();
for(const [name,expected] of Object.entries(preserved)){
  const s=wb.worksheets.getItem(name);
  if(JSON.stringify({values:s.getUsedRange().values,formulas:s.getUsedRange().formulas})!==expected)throw new Error('Unrelated historical tab changed: '+name);
}
const updatedMain=main.getRange('A1:AA25').values;
for(let c=0;c<27;c++)if(c!==20&&updatedMain[4][c]!==originalMain[4][c])throw new Error('Unrelated header changed');
for(let i=5;i<17;i++)if(!changedRows.includes(i+1)&&JSON.stringify(updatedMain[i])!==JSON.stringify(originalMain[i]))throw new Error('Unrelated comparator row changed');
await fs.writeFile(directory+'/formula_scan.ndjson',(await wb.inspect({kind:'match',searchTerm:'#REF!|#DIV/0!|#VALUE!|#NAME\\?|#N/A|#NUM!|#NULL!|#SPILL!|#CALC!',options:{useRegex:true,maxResults:100},maxChars:6000})).ndjson);
previews.push(['模型性能对比','A1:H18','summary'],['模型性能对比','R5:AA18','main_state']);
for(const [sheetName,range,tag] of previews){const blob=await wb.render({sheetName,range,scale:1,format:'png'});await fs.writeFile(directory+'/'+tag+'.png',new Uint8Array(await blob.arrayBuffer()));}
const output=directory+'/outputs/01a15de6';await fs.mkdir(output,{recursive:true});
await(await SpreadsheetFile.exportXlsx(wb)).save(output+'/MASKCO_对比方法_数据集与指标总表_v5.xlsx');
await fs.writeFile(directory+'/verification.json',JSON.stringify({preservedSheets:Object.keys(preserved),changedComparatorRows:changedRows,newValidationRows:validationRows.length,visualReviewPending:true,formalTestEnabled:false},null,2));
