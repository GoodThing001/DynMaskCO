import fs from 'node:fs/promises';
import {FileBlob,SpreadsheetFile} from '@oai/artifact-tool';
const root='D:/PyCharm_/MASKCO-Main/CC_Compare/results/ten_methods_20261021';
const dir=root+'/run02/workbook';
const old=root+'/run01/workbook/outputs/01a15de6/MASKCO_对比方法_数据集与指标总表_v2.xlsx';
const wb=await SpreadsheetFile.importXlsx(await FileBlob.load(old));
if(process.argv.includes('--inspect')) {
  console.log((await wb.inspect({kind:'workbook,sheet,table',maxChars:4500,tableMaxRows:3,tableMaxCols:6})).ndjson);
  const preview=await wb.render({sheetName:'模型性能对比',range:'A1:H18',scale:1,format:'png'});
  await fs.writeFile(dir+'/before.png',new Uint8Array(await preview.arrayBuffer()));
  await fs.writeFile(dir+'/before_values.json',JSON.stringify(wb.worksheets.getItem('模型性能对比').getRange('A1:P26').values));
} else {
  const d=JSON.parse(await fs.readFile(root+'/run02/stage2_summary.json','utf8'));
  const unchanged={};for(const s of wb.worksheets.items.slice(1)) unchanged[s.name]=JSON.stringify({v:s.getUsedRange().values,f:s.getUsedRange().formulas});
  const main=wb.worksheets.getItem('模型性能对比');const oldValues=main.getRange('A1:P26').values;
  const style=(s,n,c)=>{
    s.showGridLines=false;s.getRangeByIndexes(0,0,n,c).format={font:{name:'Arial',size:10,color:'#223750'},verticalAlignment:'center',rowHeight:24};
    s.getRangeByIndexes(4,0,1,c).format={fill:'#FFF0E4',font:{name:'Arial',size:10,bold:true,color:'#223750'},rowHeight:36,wrapText:true,horizontalAlignment:'center'};
    s.getRange('A2').format.font={name:'Arial',size:14,bold:true,color:'#173451'};
    s.freezePanes.freezeRows(5);s.freezePanes.freezeColumns(2);
  };
  const train=wb.worksheets.add('训练验收v3');
  train.getRange('A2').values=[['六方法 train 验收']];
  train.getRange('A3').values=[['每轮228任务。六品质条件、原100客户、名义货值。非零梯度在优化器和weight decay之前测量。']];
  const th=['方法','两轮任务数','训练门槛','下一步恢复','末轮非零梯度任务','末轮零优势比例','末轮平均熵','奖励标准差 U','优势标准差 /1000','平均用车数','已完成训练轮','训练耗时 s','当前状态','已证明收敛','检查点 SHA256','作者 commit','隔离依赖','真实命令','证据'];
  train.getRangeByIndexes(4,0,1,th.length).values=[th];
  const tr=d.methods.map(m=>[m.method,m.acceptance_tasks,m.acceptance_passed?'通过':'未通过',m.resume_exact?'逐项一致':'未通过',m.nonzero_gradient_batches,m.zero_advantage_fraction,m.mean_entropy,m.reward_std,m.advantage_std,m.mean_vehicles,m.completed_epochs,m.training_elapsed_s,m.status,'否',m.checkpoint_sha256??'n.a.',m.commit,JSON.stringify(m.dependencies),m.command.join(' '),m.evidence]);
  train.getRangeByIndexes(5,0,tr.length,th.length).values=tr;style(train,15,th.length);
  train.getRange('A1:D15').format.columnWidth=23;train.getRange('E1:L15').format.columnWidth=22;
  train.getRange('M1:N15').format.columnWidth=36;train.getRange('O1:S15').format.columnWidth=80;
  train.getRange('F6:F11').setNumberFormat('0.0%');train.getRange('G6:L11').setNumberFormat('#,##0.000');
  train.getRange('K6:K11').setNumberFormat('0.00');train.tables.add('A5:S11',true,'Stage2TrainAcceptance');
  train.getRange('A14').values=[['AM保留同策略greedy参照，并非作者冻结rollout baseline。CaR保留原第二动作stopped逻辑；无效/无梯度分支见证据。']];

  const cond=wb.worksheets.add('六条件训练v3');cond.getRange('A2').values=[['训练条件覆盖和学习诊断']];
  cond.getRange('A3').values=[['每行一个方法、阶段、训练轮和品质条件。逐实例完整路线保存在对应training.jsonl。']];
  const ch=['方法','阶段','训练轮','动力学','品质下限','P倍数','任务数','原始实例数','独立审计路线数','非零梯度任务数','平均净效益 U','奖励标准差 U','优势标准差 /1000','平均熵','平均合法动作数','返仓概率','tanh饱和比例','平均用车数','不同路线集合数','证据'];
  cond.getRangeByIndexes(4,0,1,ch.length).values=[ch];
  const cr=d.condition_rows.map(x=>[x.method,x.phase,x.epoch,x.profile,x.minimum_quality,x.value_multiplier,x.tasks,x.cases,x.audits,x.nonzero_gradients,x.mean_net_benefit_U,x.reward_std,x.advantage_std,x.mean_entropy,x.legal_action_mean,x.depot_probability,x.tanh_saturation??'n.a.',x.mean_vehicles,x.distinct_route_sets,x.evidence]);
  if(cr.length)cond.getRangeByIndexes(5,0,cr.length,ch.length).values=cr;
  style(cond,Math.max(8,cr.length+5),ch.length);cond.getRange(`A1:D${cr.length+5}`).format.columnWidth=23;
  cond.getRange(`E1:S${cr.length+5}`).format.columnWidth=20;cond.getRange(`T1:T${cr.length+5}`).format.columnWidth=90;
  cond.getRange(`E6:E${cr.length+5}`).setNumberFormat('0%');cond.getRange(`K6:O${cr.length+5}`).setNumberFormat('#,##0.000');
  cond.getRange(`P6:Q${cr.length+5}`).setNumberFormat('0.0%');cond.getRange(`R6:R${cr.length+5}`).setNumberFormat('0.0');
  if(cr.length)cond.tables.add(`A5:T${cr.length+5}`,true,'Stage2Conditions');

  const val=wb.worksheets.add('新增验证v3');val.getRange('A2').values=[['封存50轮检查点的单次验证']];
  val.getRange('A3').values=[['仅允许预登记50轮检查点。C2四例各60秒，1/10/60秒incumbent；模型最好解与共同初解回退分列。']];
  const vh=['方法','实例','状态','独立审计可行','预算内选择净效益 U','模型最好净效益 U','共同初解净效益 U','最终来源','实测耗时 s','1秒净效益 U','10秒净效益 U','60秒净效益 U','用车数','检查点 SHA256','证据','配置ID','成绩在时限内','等价损失 U'];
  val.getRangeByIndexes(4,0,1,vh.length).values=[vh];
  const vr=d.validation.map(x=>[x.method,x.case,x.status,x.feasible?1:0,x.selected_U??'n.a.',x.model_U??'n.a.',x.initial_U??'n.a.',x.origin,x.elapsed_s,x.at1??'n.a.',x.at10??'n.a.',x.at60??'n.a.',x.vehicles??'n.a.',x.checkpoint_sha256,x.evidence,x.configuration_id,x.in_budget?1:0,x.equivalent_loss_cost_U??'n.a.']);
  if(vr.length)val.getRangeByIndexes(5,0,vr.length,vh.length).values=vr;
  else val.getRange('A7').values=[['本轮没有符合门槛的新验证记录。未用提前检查点替代50轮。']];
  style(val,Math.max(9,vr.length+5),vh.length);val.getRange('A1:D30').format.columnWidth=24;
  val.getRange('E1:M30').format.columnWidth=23;val.getRange('N1:R30').format.columnWidth=80;
  val.getRange('E6:L30').setNumberFormat('#,##0.00');if(vr.length)val.tables.add(`A5:R${vr.length+5}`,true,'Stage2Validation');

  const budget=wb.worksheets.add('预算失败v3');budget.getRange('A2').values=[['跨 study 验证总账与本轮失败']];
  budget.getRange('A3').values=[['按method和fold规范化，配置ID集合去重。失败保留计数。MASKCO-base第0折禁止新增；正式测试关闭。']];
  budget.getRange('A5:G5').values=[['方法/折','真实已用','上限','本轮新增ID','类型','状态/说明','证据']];
  const br=[...d.budget.map(x=>[x.method+' / '+x.fold,x.used,x.cap,x.new_ids,'真实预算','历史与新收据合并',x.evidence]),...d.failures.map(x=>[x.method??'执行环境','n.a.','n.a.','n.a.',x.type,x.reason,x.evidence])];
  budget.getRangeByIndexes(5,0,br.length,7).values=br;style(budget,br.length+5,7);
  budget.getRange(`A1:E${br.length+5}`).format.columnWidth=24;budget.getRange(`F1:G${br.length+5}`).format.columnWidth=100;
  budget.getRange(`E6:G${br.length+5}`).format.wrapText=true;
  if(d.failures.length)budget.getRangeByIndexes(5+d.budget.length,0,d.failures.length,7).format.rowHeight=88;
  budget.tables.add(`A5:G${br.length+5}`,true,'Stage2BudgetFailures');

  // Parallel CUDA branches are training experiments, separate from CPU validation.
  const gpuRoot=root+'/run03_gpu_parallel';let gpuRows=[];let gpuComplete=false;let gpuLabel='';
  try {
    const gd=JSON.parse(await fs.readFile(gpuRoot+'/gpu_training_summary.json','utf8'));gpuComplete=gd.independent_replay_complete===true;
    gpuLabel='独立审计完成；GPU为train-only独立分支，不与CPU轮数合并。';
    gpuRows=gd.branches.filter(x=>x.revision==='r2').map(x=>[x.method,x.starts,'CUDA',x.updates,x.epochs,x.acceptance_passed===true?'通过':x.acceptance_passed===false?'未通过':'未完成',x.next_update_exact?'逐项一致':'未通过',x.positive_gradient_updates,'完整保留分支',x.deadline_utc,x.author_pin.commit,gd.gpu_utilization.mean/100,x.checkpoints.at(-1)?.sha256??'n.a.',x.evidence,x.status]);
  } catch(error) {
    if(error.code!=='ENOENT')throw error;
    try {
      const names=(await fs.readdir(gpuRoot)).filter(x=>x.startsWith('status_r2_')&&x.endsWith('.json')).sort();const name=names.at(-1);
      if(name){
        const snapshot=JSON.parse(await fs.readFile(gpuRoot+'/'+name,'utf8'));
        const initial=JSON.parse(await fs.readFile(gpuRoot+'/r2_initial_independent_replay.json','utf8'));
        gpuLabel='GPU独立审计尚未完成。显示明确取样的训练进度；不是最终验收或验证成绩。取样文件：'+name;
        for(const m of snapshot.methods){
          const identity=JSON.parse(await fs.readFile(gpuRoot+'/r2_initial_evidence_v2/'+m.method+'/identity.json','utf8'));
          const first=initial.methods.find(x=>x.method===m.method);const p=m['progress.json'];
          gpuRows.push([m.method,identity.starts,'CUDA',p?.update??'n.a.',p?.epoch??'n.a.',m['acceptance.json']?(m['acceptance.json'].passed?'通过':'未通过'):'尚未完成',m['next_update_resume.json']?.passed?'逐项一致':'未通过',first.positive_policy_gradients.filter(x=>x>1e-10).length,'仅初始2步，不是全程',identity.deadline_utc,identity.author_pin.commit,Number.isFinite(snapshot.gpu_recent_utilization?.mean)?snapshot.gpu_recent_utilization.mean/100:'n.a.',first.checkpoint_sha256,gpuRoot+'/'+name,'快照：训练进行中']);
        }
      }
    } catch(inner){if(inner.code!=='ENOENT')throw inner;}
  }
  if(gpuRows.length){
    const gpu=wb.worksheets.add('GPU并行训练v3');gpu.getRange('A2').values=[['5090并行训练：独立GPU分支']];
    gpu.getRange('A3').values=[[gpuLabel]];
    gpu.getRange('A4').values=[['三方法共享一张5090，复用已有4核额度；原截止时间不延长。正式测试及GPU验证关闭。']];
    const gh=['方法','每例轨迹数','后端','实际更新数','完成轮数','两轮验收','下一步恢复','非零梯度步数','梯度统计范围','原截止时间 UTC','作者 commit','GPU平均利用率','检查点SHA（快照为初始）','证据','状态'];
    gpu.getRangeByIndexes(4,0,1,gh.length).values=[gh];gpu.getRangeByIndexes(5,0,gpuRows.length,gh.length).values=gpuRows;
    style(gpu,12,gh.length);gpu.getRange('A1:I12').format.columnWidth=24;gpu.getRange('J1:O12').format.columnWidth=60;
    gpu.getRange('E6:E8').setNumberFormat('0.000');gpu.getRange('L6:L8').setNumberFormat('0.0%');gpu.tables.add('A5:O8',true,'ParallelGPUTrain');
  }

  main.getRange('A2').values=[['静态冷链复现第二阶段（v3）']];
  main.getRange('A3').values=[['run02神经行仅填写通过训练门槛的50轮验证；未完成则n.a.。ALNS/VNS、基础版及D保留run01历史参照。正式测试关闭。']];
  main.getRange('Q5:U5').values=[['run01旧适配均值 U','run02模型最好均值 U','run02初解回退例数','run02训练轮','run02训练状态']];
  for(const m of d.methods){
    const row=oldValues.findIndex(x=>x[0]===m.method)+1;if(row<6)throw new Error('Missing original method '+m.method);
    main.getRange(`Q${row}`).values=[[oldValues[row-1][10]]];
    main.getRange(`F${row}`).values=[[m.status]];
    const records=d.validation.filter(x=>x.method===m.method);
    main.getRange(`G${row}:J${row}`).values=[['c205','c206','c207','c208'].map(c=>records.find(x=>x.case===c)?.selected_U??'n.a.')];
    main.getRange(`K${row}`).formulas=[[`=IF(COUNT(G${row}:J${row})=4,AVERAGE(G${row}:J${row}),"n.a.")`]];
    main.getRange(`L${row}`).formulas=[[`=IF(COUNTIFS('新增验证v3'!$A$6:$A$29,A${row},'新增验证v3'!$Q$6:$Q$29,1)=4,SUMIFS('新增验证v3'!$R$6:$R$29,'新增验证v3'!$A$6:$A$29,A${row})/4,"n.a.")`]];
    main.getRange(`M${row}`).values=[[records.length===4?records.filter(x=>x.feasible).length/4:'n.a.']];
    main.getRange(`N${row}`).values=[[records.length===4?records.reduce((a,x)=>a+x.elapsed_s,0)/4:'n.a.']];
    main.getRange(`O${row}`).values=[['v2适配。'+m.notes]];
    main.getRange(`P${row}`).values=[[records.length===4?records.filter(x=>!x.feasible||x.failure).length/4:'n.a.']];
    main.getRange(`R${row}`).values=[[records.length===4&&records.every(x=>Number.isFinite(x.model_U))?records.reduce((a,x)=>a+x.model_U,0)/4:'n.a.']];
    main.getRange(`S${row}`).values=[[records.length===4?records.filter(x=>x.origin==='COMMON_ONLINE_INITIALIZER').length:'n.a.']];
    main.getRange(`T${row}:U${row}`).values=[[m.completed_epochs,m.status]];
  }
  main.getRange('A23').values=[['run01旧结果与失败仍在原v2页签及v1/v2文件中。v3新增训练验收、六条件诊断、一次验证及跨study总账。']];
  main.getRange('Q5:U5').format={fill:'#FFF0E4',font:{name:'Arial',size:10,bold:true,color:'#223750'},rowHeight:36,wrapText:true};
  main.getRange('Q1:T26').format.columnWidth=25;main.getRange('U1:U26').format.columnWidth=45;
  main.getRange('Q6:U17').format.font={name:'Arial',size:10,color:'#223750'};
  main.getRange('F6:F17').format.wrapText=true;
  main.getRange('Q6:R17').setNumberFormat('#,##0.00');main.getRange('T6:T17').setNumberFormat('0.00');
  wb.recalculate();
  for(const [name,snapshot] of Object.entries(unchanged)){
    const s=wb.worksheets.getItem(name);if(JSON.stringify({v:s.getUsedRange().values,f:s.getUsedRange().formulas})!==snapshot)throw new Error('Unrelated sheet changed '+name);
  }
  const errorScan=await wb.inspect({kind:'match',searchTerm:'#REF!|#DIV/0!|#VALUE!|#NAME\\?|#N/A|#NUM!|#NULL!|#SPILL!|#CALC!',options:{useRegex:true,maxResults:100},summary:'final error scan'});
  await fs.writeFile(dir+'/formula_scan.ndjson',errorScan.ndjson);
  console.log((await wb.inspect({kind:'table',range:'模型性能对比!F5:U17',include:'values,formulas',tableMaxRows:13,tableMaxCols:16,maxChars:3500})).ndjson);
  const previews=[['模型性能对比','A1:H18','summary'],['训练验收v3','A1:H14','train'],['六条件训练v3','A1:I16','conditions'],['新增验证v3','A1:H12','validation'],['预算失败v3','A1:F18','budget']];
  if(gpuRows.length)previews.push(['GPU并行训练v3','A1:H12','gpu_train']);
  for(const [name,range,tag] of previews){
    const preview=await wb.render({sheetName:name,range,scale:1,format:'png'});await fs.writeFile(`${dir}/${tag}.png`,new Uint8Array(await preview.arrayBuffer()));
  }
  await fs.mkdir(dir+'/outputs/01a15de6',{recursive:true});
  await (await SpreadsheetFile.exportXlsx(wb)).save(dir+'/outputs/01a15de6/MASKCO_对比方法_数据集与指标总表_v3.xlsx');
  await fs.writeFile(dir+'/verification.json',JSON.stringify({unchangedSheets:Object.keys(unchanged),newValidationRows:vr.length,methodRows:tr.length,conditionRows:cr.length,parallelGPUTrainingRows:gpuRows.length,parallelGPUIndependentAuditComplete:gpuComplete,formalTestEnabled:false},null,2));
}
