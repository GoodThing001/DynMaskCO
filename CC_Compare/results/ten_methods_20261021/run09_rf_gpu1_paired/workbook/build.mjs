import fs from 'node:fs/promises';
import {FileBlob,SpreadsheetFile} from '@oai/artifact-tool';

const base='D:/PyCharm_/MASKCO-Main/CC_Compare/results/ten_methods_20261021';
const run=base+'/run09_rf_gpu1_paired',dir=run+'/workbook';
const {summary,paired,timings,adaptation,mapping,outcome}=JSON.parse(await fs.readFile(run+'/delivery_data.json','utf8'));
const wb=await SpreadsheetFile.importXlsx(await FileBlob.load(base+'/run08_rf_paired_diagnostic/workbook/outputs/01a15de6/MASKCO_对比方法_数据集与指标总表_v7.xlsx'));
const saved=Object.fromEntries(wb.worksheets.items.filter(s=>s.name!=='模型性能对比').map(s=>[s.name,JSON.stringify({values:s.getUsedRange().values,formulas:s.getUsedRange().formulas})]));
const main=wb.worksheets.getItem('模型性能对比'),oldMain=main.getRange('A1:AA25').values,views=[];
const letters=n=>{let s='';while(n){n--;s=String.fromCharCode(65+n%26)+s;n=Math.floor(n/26);}return s;};
function sheet(name,title,note){const s=wb.worksheets.add(name);s.showGridLines=false;s.getRange('A1:O45').format={font:{name:'Arial',size:10,color:'#223750'},verticalAlignment:'center',columnWidth:23,rowHeight:26};s.getRange('A2').values=[[title]];s.getRange('A2').format.font={name:'Arial',size:14,bold:true,color:'#223750'};s.getRange('A3').values=[[note]];return s;}
function table(s,start,headers,rows,id){const w=headers.length;s.getRangeByIndexes(start-1,0,1,w).values=[headers];s.getRangeByIndexes(start-1,0,1,w).format={fill:'#FFF0E4',font:{name:'Arial',size:10,bold:true,color:'#223750'},wrapText:true,rowHeight:44,horizontalAlignment:'center'};if(rows.length){const body=s.getRangeByIndexes(start,0,rows.length,w);body.values=rows;body.format={font:{name:'Arial',size:10,color:'#223750'},verticalAlignment:'center',rowHeight:26};s.tables.add(`A${start}:${letters(w)}${start+rows.length}`,true,id);}else s.getRange(`A${start+1}`).values=[['未完成，没有本轮记录']];}

const state=sheet('GPU配对v8','GPU1 RouteFinder配对诊断','两支均为CPU父cursor4685迁移后的GPU warm-start，GPU种子1000；新GPU更新单列。');
table(state,5,['分支','配方','父CPU更新','实际cursor','GPU新增更新','进程运行秒数','GPU恢复一致','第22轮门槛','第23轮门槛','本轮结论'],timings.map(t=>[t.branch,t.branch==='A'?'encoding_unit_rms':'编码RMS加合法输出RMS',4685,t.cursor,t.new_updates,t.process_wall_s??'未完成',t.restore_passed??'未完成',t.epoch22?.passed??'未完成',t.epoch23?.passed??'未完成',outcome]),'Run09State');
state.getRange('B1:B40').format.columnWidth=36;state.getRange('F6:F7').setNumberFormat('#,##0.00');
const keys=['profit_U','quality_loss_U','distance_cost_U','cooling_U','vehicles','model_minus_initial_U','effective_multichoice_entropy','legal_depot_probability'];
const points=[['A','before'],['B','before'],['A','after'],['B','after']];
table(state,10,['分支','时点','净效益 U','品质折损 U','距离费用 U','制冷费用 U','车辆均值','模型减初解 U','有效多选择熵','合法返仓概率'],points.map(([b,w])=>{const r=paired.averages.find(x=>x.branch===b&&x.when===w&&x.scope==='all24');return[b,w==='before'?'起点':'终点',...keys.map(k=>r?.[k]??'未完成')];}),'Run09Means');
state.getRange('C11:H14').setNumberFormat('#,##0.00');state.getRange('I11:J14').setNumberFormat('0.000000');
const ds=[['Bstart_minus_Astart','同父起点 B减A',12,11],['Aend_minus_Astart','A终点减A起点',13,11],['Bend_minus_Bstart','B终点减B起点',14,12],['Bend_minus_Aend','终点 B减A',14,13]];
table(state,17,['配对差额','净效益 U','品质折损 U','距离费用 U','制冷费用 U','车辆变化','初解差额变化 U','多选择熵变化','返仓概率变化'],ds.map(([id,label])=>[label,...keys.map(k=>paired.differences.find(x=>x.comparison===id&&x.scope==='all24')?.[k]??'未完成')]),'Run09Paired');
for(let i=0;i<ds.length;i++)if(paired.differences.some(x=>x.comparison===ds[i][0]&&x.scope==='all24'))for(let j=0;j<8;j++)state.getRange(`${letters(j+2)}${i+18}`).formulas=[[`=${letters(j+3)}${ds[i][2]}-${letters(j+3)}${ds[i][3]}`]];
state.getRange('B18:G21').setNumberFormat('#,##0.00');state.getRange('H18:I21').setNumberFormat('0.000000');
const gateLabel={B_epoch22:'B第22轮六条件门槛',B_epoch23:'B第23轮六条件门槛',both_endpoints_complete:'A/B终点面板完整',Bend_above_Aend:'B终点净效益高于A终点',Bend_above_Bstart:'B终点净效益高于B起点'};
table(state,24,['预登记放行条件','结果'],Object.entries(paired.gates).map(([k,v])=>[gateLabel[k]??k,v??'未完成']),'Run09Gates');state.getRange('A1:A35').format.columnWidth=36;
state.getRange('A32').values=[[`结论：${outcome}。本轮未长训至50轮，未新增验证，正式测试关闭。`]];
table(state,35,['同种子同起点的方案比较','有向方案变化数','匹配方案总数'],paired.route_changes.map(x=>[ds.find(d=>d[0]===x.comparison)?.[1]??x.comparison,x.changed,x.total]),'Run09RouteChanges');
state.getRange('A41').values=[['方案比较忽略车辆排列，保留每条路线客户访问方向。']];
views.push(['GPU配对v8','A1:J15','state'],['GPU配对v8','A17:I41','decision']);

const p=sheet('GPU面板v8','固定train面板逐项结果','4个原train实例，各六条件；三种子在每case-condition内先平均，模型解不以初解回退替换。');
const pr=summary.train_panels.map(x=>[x.branch,x.when==='before'?'起点':'终点',x.case,x.condition.profile,x.condition.minimum_quality,x.profit_U,x.quality_loss_U,x.distance_cost_U,x.cooling_U,x.vehicles,x.model_minus_initial_U,x.effective_multichoice_entropy,x.legal_depot_multichoice_entropy,x.legal_depot_probability,x.canonical_distinct_solutions]);
table(p,5,['分支','时点','实例','动力学','品质','模型净效益 U','品质折损 U','距离费用 U','制冷费用 U','车辆','模型减初解 U','多选择熵','合法返仓条件熵','返仓概率','有向方案差异'],pr,'Run09Panel');
p.getRange('D1:D110').format.columnWidth=26;if(pr.length){p.getRange(`E6:E${pr.length+5}`).setNumberFormat('0%');p.getRange(`F6:K${pr.length+5}`).setNumberFormat('#,##0.00');p.getRange(`L6:O${pr.length+5}`).setNumberFormat('0.000000');p.freezePanes.freezeRows(5);}
const as=Math.max(12,pr.length+9),ars=paired.averages.map(x=>[x.branch,x.when==='before'?'起点':'终点',x.scope==='all24'?'24项等权均值':x.scope==='main80'?'主条件80%':JSON.parse(x.scope).profile+' '+Math.round(JSON.parse(x.scope).minimum_quality*100)+'%',x.cells,x.profit_U,x.quality_loss_U,x.distance_cost_U,x.cooling_U,x.vehicles,x.effective_multichoice_entropy,x.legal_depot_probability]);
table(p,as,['分支','时点','条件汇总','等权项数','净效益 U','品质折损 U','距离费用 U','制冷费用 U','车辆','多选择熵','返仓概率'],ars,'Run09ConditionMeans');p.getRange('C1:C150').format.columnWidth=29;if(ars.length){p.getRange(`E${as+1}:I${as+ars.length}`).setNumberFormat('#,##0.00');p.getRange(`J${as+1}:K${as+ars.length}`).setNumberFormat('0.000000');}
for(let i=0;i<pr.length;i+=24){views.push(['GPU面板v8',`A${i?i+5:1}:H${Math.min(i+29,pr.length+5)}`,'panel_'+i],['GPU面板v8',`I${i+5}:O${Math.min(i+29,pr.length+5)}`,'panel_detail_'+i]);}
if(!pr.length)views.push(['GPU面板v8','A1:H6','panel_empty']);
views.push(['GPU面板v8',`A${as}:K${as+Math.max(ars.length,1)}`,'panel_means']);

const c=sheet('GPU六条件v8','第22、23完整轮次六条件','每轮228任务，每条件38实例；补完第21轮部分任务不充当完整轮次。');
const cr=summary.condition_rows.filter(x=>[22,23].includes(x.epoch)).map(x=>[x.branch,x.epoch,x.condition.profile,x.condition.minimum_quality,x.tasks,x.active,x.zero_advantage_fraction,x.native_active.encoder_or_gnn,x.native_active.decoder,x.mean_advantage,x.mean_gradient,x.profit_U,x.quality_loss_U,x.distance_cost_U,x.cooling_U]);
table(c,5,['分支','轮次','动力学','品质','任务数','非零策略梯度','零优势比例','encoder活跃','decoder活跃','优势绝对均值','裁剪前梯度','采样净效益 U','品质折损 U','距离费用 U','制冷费用 U'],cr,'Run09Cells');c.getRange('C1:C35').format.columnWidth=26;
if(cr.length){c.getRange(`D6:D${cr.length+5}`).setNumberFormat('0%');c.getRange(`G6:G${cr.length+5}`).setNumberFormat('0.0%');c.getRange(`J6:K${cr.length+5}`).setNumberFormat('0.000000');c.getRange(`L6:O${cr.length+5}`).setNumberFormat('#,##0.00');c.freezePanes.freezeRows(5);}
views.push(['GPU六条件v8',`A1:I${Math.max(6,cr.length+5)}`,'conditions'],['GPU六条件v8',`J5:O${Math.max(6,cr.length+5)}`,'conditions_detail']);

const cuda=sheet('CUDA验收v8','真实CUDA更新与运行开销','物理GPU1，共享CPU5单线程；同步后计时。CPU route与完整评价计时可能嵌套，不相加。');
table(cuda,5,['完整原任务','CUDA同步更新秒','CPU route秒','严格整解评价秒','Adam step秒','参数CUDA','已有梯度CUDA','Adam矩CUDA','掩码匹配位数','父状态恢复'],[[adaptation.original100_client_task.case,adaptation.cuda_accounting.synchronized_update_s,adaptation.cuda_accounting.route_cpu_s,adaptation.cuda_accounting.strict_evaluate_cpu_s,adaptation.cuda_accounting.optimizer_step_s,adaptation.cuda_accounting.all_trainable_parameters_cuda,adaptation.cuda_accounting.all_present_gradients_cuda,adaptation.cuda_accounting.adam_moments_cuda,adaptation.mask_bits_matched,Object.values(adaptation.restored).every(Boolean)]],'Run09CudaProof');cuda.getRange('B6:E6').setNumberFormat('0.000000');
table(cuda,10,['分支','正式更新数','同步更新均值秒','同步更新中位秒','CPU route均值秒','严格整解评价均值秒','Adam step均值秒','峰值显存 MiB','CUDA实际更新均通过'],timings.map(x=>[x.branch,x.new_updates,x.mean_synchronized_update_s??'未完成',x.median_synchronized_update_s??'未完成',x.mean_route_cpu_s??'未完成',x.mean_strict_evaluate_cpu_s??'未完成',x.mean_optimizer_step_s??'未完成',x.peak_allocated_bytes===null?'未完成':x.peak_allocated_bytes/2**20,x.actual_cuda_updates??'未完成']),'Run09CudaTiming');cuda.getRange('C11:H12').setNumberFormat('0.000000');
cuda.getRange('A16:B21').values=[['物理GPU','RTX5090 index1'],['物理UUID',mapping.physical_gpu1_uuid],['程序设备','CUDA_VISIBLE_DEVICES=1，cuda:0'],['CUDA环境','独立venv，Torch2.9.1+cu130'],['CUDA训练种子',1000],['精度','float32策略与优势，float64掩码及原严格评价']];cuda.getRange('B16:B21').format.columnWidth=26;
cuda.getRange('A24').values=[['适配探测更新已丢弃；两支GPU内部下一随机更新分别恢复验证，CPU/GPU不声明位级一致。']];
cuda.getRange('A25').values=[['首个真实更新包含冷启动和逐步CPU掩码对照，不能直接当作后续更新速度。']];
cuda.getRange('A26').values=[[`本轮新增完整方案独立重放${summary.new_route_replays}份；轨迹份数不是独立实例数。`]];
cuda.getRange('A28').values=[['数据来源：run09_rf_gpu1_paired/remote/outputs/A、B原始训练和面板；summary.json及delivery_data.json。']];
views.push(['CUDA验收v8','A1:J13','cuda_timing'],['CUDA验收v8','A15:J29','cuda_identity']);

const rfRow=oldMain.findIndex(x=>x[0]==='RouteFinder')+1;
main.getRange('A2').values=[['静态冷链对比方法（v8）']];main.getRange('A3').values=[['本轮GPU1 RF配对train诊断见v8页；历史CPU分支和v7保留，无新增验证。']];main.getRange(`F${rfRow}`).values=[['GPU配对train诊断；未验证']];main.getRange(`F${rfRow}`).format.wrapText=true;
main.getRange(`V${rfRow}:W${rfRow}`).values=[[4685,timings.reduce((n,x)=>n+x.new_updates,0)]];main.getRange(`Z${rfRow}:AA${rfRow}`).values=[['否','未证明']];main.getRange('A24').values=[[`RF A/B各自GPU新增更新及收益见v8页；本轮验证0，正式测试关闭。`]];
wb.recalculate();
for(const [name,value] of Object.entries(saved)){const s=wb.worksheets.getItem(name);if(JSON.stringify({values:s.getUsedRange().values,formulas:s.getUsedRange().formulas})!==value)throw new Error('Historical tab changed: '+name);}
const after=main.getRange('A1:AA25').values;for(let i=5;i<17;i++)if(i!==rfRow-1&&JSON.stringify(oldMain[i])!==JSON.stringify(after[i]))throw new Error('Other baseline row changed');
await fs.writeFile(dir+'/formula_scan.ndjson',(await wb.inspect({kind:'match',searchTerm:'#REF!|#DIV/0!|#VALUE!|#NAME\\?|#N/A|#NUM!|#NULL!|#SPILL!|#CALC!',options:{useRegex:true,maxResults:60},maxChars:2500})).ndjson);
await fs.writeFile(dir+'/key_values.ndjson',(await wb.inspect({kind:'table',range:'GPU配对v8!A10:J21',include:'values,formulas',tableMaxRows:12,tableMaxCols:10,maxChars:4500})).ndjson);
views.push(['模型性能对比','A12:H17','main'],['模型性能对比','T12:AA17','main_status'],['模型性能对比','A1:K5','main_header'],['模型性能对比','A23:K25','main_notes']);
for(const [sheetName,range,tag] of views){if(await fs.stat(dir+'/'+tag+'.png').catch(()=>false)&&tag!=='main_status')continue;const b=await wb.render({sheetName,range,scale:1,format:'png'});await fs.writeFile(dir+'/'+tag+'.png',new Uint8Array(await b.arrayBuffer()));}
await fs.mkdir(dir+'/outputs/01a15de6',{recursive:true});await(await SpreadsheetFile.exportXlsx(wb)).save(dir+'/outputs/01a15de6/MASKCO_对比方法_数据集与指标总表_v8.xlsx');
await fs.writeFile(dir+'/verification.json',JSON.stringify({preservedSheets:Object.keys(saved),newSheets:4,changedComparatorRows:[rfRow],newValidation:0,visualReviewPending:true,formalTestEnabled:false},null,2));
