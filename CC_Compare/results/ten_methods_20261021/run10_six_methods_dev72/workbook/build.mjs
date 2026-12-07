import fs from 'node:fs/promises';
import {FileBlob,SpreadsheetFile} from '@oai/artifact-tool';

const base='D:/PyCharm_/MASKCO-Main/CC_Compare/results/ten_methods_20261021';
const run=base+'/run10_six_methods_dev72',dir=run+'/workbook';
const d=JSON.parse(await fs.readFile(run+'/delivery_data.json','utf8'));
const source=JSON.parse(await fs.readFile(run+'/source_and_checkpoint_identity.json','utf8'));
const pins=JSON.parse(await fs.readFile('D:/PyCharm_/MASKCO-Main/CC_Compare/configs/SOURCE_PINS.json','utf8'));
const wb=await SpreadsheetFile.importXlsx(await FileBlob.load(base+'/run09_rf_gpu1_paired/workbook/outputs/01a15de6/MASKCO_对比方法_数据集与指标总表_v8.xlsx'));
const saved=Object.fromEntries(wb.worksheets.items.filter(s=>s.name!=='模型性能对比').map(s=>[s.name,JSON.stringify({values:s.getUsedRange().values,formulas:s.getUsedRange().formulas})]));
const main=wb.worksheets.getItem('模型性能对比'),oldMain=main.getRange('A1:AA25').values,views=[];
const letters=n=>{let s='';while(n){n--;s=String.fromCharCode(65+n%26)+s;n=Math.floor(n/26);}return s;};
const val=x=>x===null||x===undefined?'NOT_COMPLETE':x;
function sheet(name,title,note){const s=wb.worksheets.add(name);s.showGridLines=false;s.getRange('A1:AD100').format={font:{name:'Arial',size:10,color:'#223750'},columnWidth:23,rowHeight:26,verticalAlignment:'center'};s.getRange('A2').values=[[title]];s.getRange('A2').format.font={name:'Arial',size:14,bold:true,color:'#223750'};s.getRange('A3').values=[[note]];return s;}
function table(s,start,headers,rows,id){s.getRangeByIndexes(start-1,0,1,headers.length).values=[headers];s.getRangeByIndexes(start-1,0,1,headers.length).format={fill:'#FFF0E4',font:{name:'Arial',size:10,bold:true,color:'#223750'},wrapText:true,rowHeight:44,horizontalAlignment:'center'};if(rows.length){s.getRangeByIndexes(start,0,rows.length,headers.length).values=rows;s.tables.add(`A${start}:${letters(headers.length)}${start+rows.length}`,true,id);}}

const s=sheet('同批总表v9','六方法同批开发搜索重复','固定run04 epoch50；c205—c208，各搜索种子1000/1001/1002；共享CPU26单线程，GPU关闭。');
table(s,5,['方法','有效单元 /12','可行实例 /4','主均值 U','实例内搜索SD均值 U','配对ALNS U','品质折损 U','距离费用 U','制冷费用 U','车辆均值','共同初解均值 U','模型最好解均值 U','回退比例','在线总秒均值','完整进程秒均值','等价损失 U'],d.methods.map(x=>[x.method,x.eligible_units,x.feasible_cases,val(x.main_mean_profit_U),val(x.mean_within_case_search_sd_U),val(x.paired_minus_ALNS_U),val(x.mean_quality_loss_U),val(x.mean_distance_cost_U),val(x.mean_cooling_U),val(x.mean_vehicles),val(x.common_initial_mean_U),['ALNS','VNS'].includes(x.method)?'不适用':val(x.model_best_mean_U),val(x.fallback_fraction),val(x.mean_online_total_s),val(x.mean_process_wall_s),val(x.mean_equivalent_loss_U)]),'Dev72Summary');
s.getRange('A1:A45').format.columnWidth=26;s.getRange('D6:P11').setNumberFormat('#,##0.00');s.getRange('M6:M11').setNumberFormat('0.0%');
s.getRange('A14').values=[[`状态：${d.status}。主均值先每例三种子平均，再四例等权。`]];
s.getRange('A15').values=[['搜索SD按每个实例内部三个种子计算，再四例平均；相同检查点重复搜索不等于独立训练重复。']];
s.getRange('A16').values=[['模型最好解独立于共同初解，即使较差也保留；最终采用来源与回退见逐单元页。']];
s.getRange('A18').values=[['数据来源：run10_six_methods_dev72/units.json、case_summaries.json及recovery_r1/remote/units原始结果。']];
table(s,21,['方法','1秒均值 U','1秒有解 /12','10秒均值 U','10秒有解 /12','60秒均值 U','60秒有解 /12'],d.methods.map(x=>[x.method,val(x.mean_incumbent_1_U),x.incumbent_1_available_units,val(x.mean_incumbent_10_U),x.incumbent_10_available_units,val(x.mean_incumbent_60_U),x.incumbent_60_available_units]),'Dev72Anytime');for(const col of ['B','D','F'])s.getRange(`${col}22:${col}27`).setNumberFormat('#,##0.00');
s.getRange('A28').values=[['早期无预算内incumbent不补零；对应均值须该方法12单元均有该时点的有效解。']];
s.getRange('A30').values=[['RF/CaDA未参批；OR-Tools/PyVRP保持距离代理身份；正式测试关闭。']];
views.push(['同批总表v9','A1:I16','summary'],['同批总表v9','J5:P11','summary_detail'],['同批总表v9','A18:I31','anytime']);

const u=sheet('逐单元v9','72个独立求解单元','状态、成绩与接受时间来自当前批次；缺失不填0，历史成绩不补本批缺口。');
const origins={COMMON_ONLINE_INITIALIZER:'共同初解',CLASSICAL_SEARCH:'经典搜索',MODEL_CONSTRUCTION:'模型构造',MODEL_NATIVE_IMPROVEMENT:'模型原生改进',NO_IN_BUDGET_SOLUTION:'无预算内解'};
const statuses={BUDGET_EXHAUSTED:'正常60秒终止',WORK_LIMIT_COMPLETE:'工作量结束',FAILED:'搜索失败',ENTRY_FAILURE:'共同入口失败',UNIT_RUNTIME_TIMEOUT:'进程超时',INITIALIZATION_TIMEOUT:'初解逾时',NOT_STARTED:'未启动'};
const ur=d.units.map(x=>[x.order,x.method,x.case,x.seed,statuses[x.status]??x.status,val(x.hard_feasible),val(x.profit_U),val(x.quality_loss_U),val(x.distance_km),val(x.distance_cost_U),val(x.cooling_U),val(x.vehicles),val(x.initial_U),['ALNS','VNS'].includes(x.method)?'不适用':val(x.model_best_U),origins[x.selected_origin]??val(x.selected_origin),val(x.fallback),val(x.incumbent_1_U),val(x.incumbent_10_U),val(x.incumbent_60_U),val(x.online_total_s),val(x.input_preparation_s),val(x.process_wall_s),val(x.import_s),val(x.model_load_s),val(x.warmup_s),val(x.rejected_late_candidates),val(x.paired_minus_ALNS_U),val(x.iterations),x.failure??'无']);
table(u,5,['执行序','方法','实例','搜索种子','状态','硬可行','净效益 U','品质折损 U','距离 km','距离费用 U','制冷费用 U','车辆','共同初解 U','模型最好解 U','最终来源','回退','1秒 U','10秒 U','60秒 U','在线总秒','输入准备秒','完整进程秒','导入秒','模型加载秒','train暖机秒','逾候选拒绝数','配对ALNS U','搜索轮次','失败'],ur,'Dev72Units');
u.getRange('A1:A80').format.columnWidth=11;u.getRange('B1:B80').format.columnWidth=26;u.getRange('E1:E80').format.columnWidth=29;u.getRange('O1:O80').format.columnWidth=24;u.getRange('AC1:AC80').format.columnWidth=42;
u.getRange('G6:O77').setNumberFormat('#,##0.00');u.getRange('Q6:S77').setNumberFormat('#,##0.00');u.getRange('T6:Y77').setNumberFormat('0.000');u.getRange('AA6:AA77').setNumberFormat('#,##0.00');u.freezePanes.freezeRows(5);
for(let i=0;i<72;i+=24){const first=i?i+5:1,last=i+29;for(const [left,right,tag] of [['A','H','results'],['I','P','source'],['Q','X','time'],['Y','AC','details']])views.push(['逐单元v9',`${left}${first}:${right}${last}`,`units_${i}_${tag}`]);}

const c=sheet('搜索波动v9','实例内三个搜索种子与ALNS配对','先求每实例的三种子均值；相同实例×种子配对相减，不把实例间差异当作搜索波动。');
const cr=d.case_summaries.map(x=>[x.method,x.case,x.eligible_units,...[1000,1001,1002].map(seed=>val(d.units.find(r=>r.method===x.method&&r.case===x.case&&r.seed===seed).profit_U)),val(x.mean_profit_U),val(x.search_sd_U),val(x.search_range_U),val(x.paired_minus_ALNS_U),val(x.distinct_final_solutions)]);
table(c,5,['方法','实例','有效种子 /3','1000净效益 U','1001净效益 U','1002净效益 U','实例均值 U','搜索SD U','搜索极差 U','配对ALNS U','不同最终方案 /3'],cr,'Dev72CaseStats');c.getRange('A1:A35').format.columnWidth=26;c.getRange('D6:J29').setNumberFormat('#,##0.00');
for(let i=0;i<24;i++){const r=i+6;c.getRange(`G${r}`).formulas=[[`=IF(COUNT(D${r}:F${r})=3,AVERAGE(D${r}:F${r}),"NOT_COMPLETE")`]];c.getRange(`H${r}`).formulas=[[`=IF(COUNT(D${r}:F${r})=3,STDEV.S(D${r}:F${r}),"NOT_COMPLETE")`]];c.getRange(`I${r}`).formulas=[[`=IF(COUNT(D${r}:F${r})=3,MAX(D${r}:F${r})-MIN(D${r}:F${r}),"NOT_COMPLETE")`]];}
c.getRange('A32').values=[['重复方案数量照实记录；不人为增加随机性。当前四例开发面板不代表跨几何泛化。']];
views.push(['搜索波动v9','A1:F32','case_seeds'],['搜索波动v9','G5:K29','case_stats']);
for(let i=0;i<6;i++){const r=i+6,start=i*4+6,end=start+3;if(d.methods[i].complete){s.getRange(`D${r}`).formulas=[[`=AVERAGE('搜索波动v9'!G${start}:G${end})`]];s.getRange(`E${r}`).formulas=[[`=AVERAGE('搜索波动v9'!H${start}:H${end})`]];s.getRange(`P${r}`).formulas=[[`=G${r}+H${r}+I${r}`]];}if(d.methods[i].paired_minus_ALNS_U!==null)s.getRange(`F${r}`).formulas=[[`=D${r}-$D$6`]];}

const b=sheet('预算与运行v9','预算、检查点与失败保留','18个原配置不退款；用户批准恢复新增3个ALNS绑定，其余15个精确去重。');
table(b,5,['方法','启动前占用','原批登记','恢复新增','恢复去重','当前占用','上限'],d.budget.map(x=>[x.method,x.before,x.original_reserved,x.recovery_new,x.recovery_duplicates,x.current,x.cap]),'Dev72Budget');b.getRange('A1:A45').format.columnWidth=26;
table(b,15,['方法','固定检查点','cursor','SHA前16位','作者固定commit前12位'],['AttentionModel','POMO','DeepACO','CaR'].map(method=>[method,'run04 epoch50.pt',11400,source[method].checkpoint_sha256.slice(0,16),pins.find(x=>x.method===method).commit.slice(0,12)]),'Dev72Checkpoints');
table(b,23,['阶段','结果','有效求解单元','墙钟秒'],[['原批首ALNS','导入失败，按规则停批',0,6.600061208941042],['授权恢复批次',d.batch.status,d.units.filter(x=>x.eligible).length,val(d.batch.elapsed_s)]],'Dev72Phases');
b.getRange('B1:B45').format.columnWidth=38;b.getRange('D24:D25').setNumberFormat('0.000');
b.getRange('A28:B32').values=[['CPU','172.18.138.236 / Xeon8455C / 共享CPU26'],['线程与GPU','Torch/OpenMP/BLAS=1；GPU关闭'],['原求解截止','2026-10-23 19:52:02 北京时间'],['原失败原因','隔离快照缺少旧ALNS导入路径，未进入搜索'],['恢复实证','同commit105原文件核对，纯导入通过']];
b.getRange('A35').values=[[`本批独立重放${d.audit?.unique_route_replays??'未完成'}份不同方案，核对${d.audit?.reported_references_checked??'未完成'}个报告引用；不重复历史审计。`]];
b.getRange('A36').values=[['完整SHA、源码和真实命令：source_and_checkpoint_identity.json、recovery_r1/started.json及remote/unit_events.jsonl。']];
b.getRange('A38').values=[['无新训练、RF/CaDA修复、MASKCO/repeat、正式测试、周期监控、提交或推送。']];
views.push(['预算与运行v9','A1:G20','budget'],['预算与运行v9','A23:I38','runtime']);

main.getRange('A2').values=[['静态冷链对比方法（v9同批开发比较）']];main.getRange('A3').values=[['六方法同CPU26、每例三搜索种子×60秒；四神经方法固定run04 epoch50，历史结果保留。']];
const changed=[];
for(let i=0;i<6;i++){const x=d.methods[i],row=oldMain.findIndex(r=>r[0]===x.method)+1;changed.push(row);main.getRange(`F${row}`).values=[['同批3搜索种子开发比较']];for(let j=0;j<4;j++)main.getRange(`${letters(j+7)}${row}`).formulas=[[`='搜索波动v9'!G${i*4+j+6}`]];main.getRange(`L${row}`).formulas=[[`='同批总表v9'!P${i+6}`]];main.getRange(`M${row}`).values=[[x.feasible_cases/4]];main.getRange(`N${row}`).values=[[val(x.mean_online_total_s)]];main.getRange(`O${row}`).values=[['同批4例×3搜索种子；模型与共同初解来源见v9']];main.getRange(`O${row}`).format.wrapText=true;main.getRange(`P${row}`).values=[[(d.units.filter(y=>y.method===x.method&&y.status!=='NOT_STARTED'&&!y.eligible).length+(x.method==='ALNS'?1:0))/(d.units.filter(y=>y.method===x.method&&y.status!=='NOT_STARTED').length+(x.method==='ALNS'?1:0))]];}
const rf=oldMain.findIndex(r=>r[0]==='RouteFinder')+1,ca=oldMain.findIndex(r=>r[0]==='CaDA')+1;main.getRange(`F${rf}`).values=[['历史GPU诊断未放行；未参批']];main.getRange(`F${ca}`).values=[['历史train验收未通过；暂停']];main.getRange('A24').values=[['v9：六方法各4例×3搜索种子；失败率按进程尝试计：ALNS含导入失败1次，共13次；RF/CaDA未参批，正式测试关闭。']];
main.getRange('A25').values=[['MASKCO参照、RF/CaDA及距离代理行保留历史身份，不属于v9同批六方法，不据混合历史分数判断Ours优劣。']];
wb.recalculate();
for(const [name,v] of Object.entries(saved)){const sh=wb.worksheets.getItem(name);if(JSON.stringify({values:sh.getUsedRange().values,formulas:sh.getUsedRange().formulas})!==v)throw new Error('Historical tab changed: '+name);}
const after=main.getRange('A1:AA25').values;for(let i=5;i<17;i++){if(changed.includes(i+1)||[rf,ca].includes(i+1))continue;if(JSON.stringify(after[i])!==JSON.stringify(oldMain[i]))throw new Error('Unrelated method row changed');}
await fs.writeFile(dir+'/formula_scan.ndjson',(await wb.inspect({kind:'match',searchTerm:'#REF!|#DIV/0!|#VALUE!|#NAME\\?|#N/A|#NUM!|#NULL!|#SPILL!|#CALC!',options:{useRegex:true,maxResults:60},maxChars:3000})).ndjson);
await fs.writeFile(dir+'/key_values.ndjson',(await wb.inspect({kind:'table',range:'同批总表v9!A5:P11',include:'values,formulas',tableMaxRows:7,tableMaxCols:16,maxChars:6000})).ndjson);
views.push(['模型性能对比','A1:K5','main_header'],['模型性能对比','A6:H17','main_methods'],['模型性能对比','I5:P17','main_metrics'],['模型性能对比','A23:K25','main_notes']);
for(const [sheetName,range,tag] of views){if(!['main_metrics','main_notes'].includes(tag))continue;const blob=await wb.render({sheetName,range,scale:1,format:'png'});await fs.writeFile(dir+'/'+tag+'.png',new Uint8Array(await blob.arrayBuffer()));}
await fs.mkdir(dir+'/outputs/01a15de6',{recursive:true});await(await SpreadsheetFile.exportXlsx(wb)).save(dir+'/outputs/01a15de6/MASKCO_对比方法_数据集与指标总表_v9.xlsx');
await fs.writeFile(dir+'/verification.json',JSON.stringify({preservedSheets:Object.keys(saved),newSheets:4,changedRows:changed,historyStatusOnlyRows:[rf,ca],visualReviewPending:true,formalTestEnabled:false},null,2));
