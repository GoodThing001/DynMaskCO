import fs from 'node:fs/promises';
import {FileBlob,SpreadsheetFile} from '@oai/artifact-tool';
const dir='D:/PyCharm_/MASKCO-Main/CC_Compare/results/ten_methods_20261021/run01/workbook';
const old='D:/PyCharm_/MASKCO-Main/CC_Compare/results/validation_baselines_20261021/MASKCO_对比方法_数据集与指标总表_v1.xlsx';
const wb=await SpreadsheetFile.importXlsx(await FileBlob.load(old));
if(process.argv.includes('--inspect')) {
  console.log((await wb.inspect({kind:'workbook,sheet,table',maxChars:7000,tableMaxRows:5,tableMaxCols:9})).ndjson);
  const blob=await wb.render({sheetName:'模型性能对比',range:'A1:L18',scale:1,format:'png'});
  await fs.writeFile(dir+'/before.png',new Uint8Array(await blob.arrayBuffer()));
  await fs.writeFile(dir+'/before_summary.json',JSON.stringify({sheetNames:wb.worksheets.items.map(s=>s.name),summary:wb.worksheets.getItem('模型性能对比').getRange('A1:Z30').values},null,2));
} else {
  const d=JSON.parse(await fs.readFile(dir+'/../comparison_v2.json','utf8'));
  const unchanged={};
  for(const s of wb.worksheets.items.slice(1)) unchanged[s.name]=JSON.stringify({v:s.getUsedRange().values,f:s.getUsedRange().formulas});
  const all=[...d.rows,...d.references,...d.controls];
  const order=['ALNS','VNS','MASKCO-base','Ours-D-candidate','OR-Tools','PyVRP','RouteFinder','DeepACO','CaR','AttentionModel','POMO','CaDA'];
  const arch={ALNS:'3 destroy / 2 repair + SA',VNS:'relocate / swap / reverse / merge','MASKCO-base':'16+6层 / 256维','Ours-D-candidate':'基础骨干 + direction',
    'OR-Tools':'9.8.3296 / GLS',PyVRP:'0.11.3 发行包',RouteFinder:'作者Transformer + pointer',DeepACO:'作者GNN + ACO',CaR:'作者construction + rm_insert',AttentionModel:'作者CVRP attention',POMO:'2021 NEW_py_ver CVRP',CaDA:'100客户 sparse/global attention'};
  const venue={ALNS:'JOSS 2023',VNS:'自编 / C&OR思想来源','MASKCO-base':'ICLR 2026','Ours-D-candidate':'本项目候选','OR-Tools':'官方软件',PyVRP:'IJOC 2024',RouteFinder:'TMLR 2025',DeepACO:'NeurIPS 2023',CaR:'ICLR 2026',AttentionModel:'ICLR 2019',POMO:'NeurIPS 2020 / 2021代码',CaDA:'ICML 2025'};
  const note={
    'MASKCO-base':'dev11原记录复算；第0折12/12，不新增选参',
    'Ours-D-candidate':'D仍是候选；比基础低2.55 U，保留负结果',
    'OR-Tools':'只优化距离；四例品质违规，同目标成绩不可用',
    PyVRP:'源码0.14.0；运行包0.11.3距离控制，四例品质违规',
    CaDA:'仅一轮38步；首轮退化记录保留，不代表收敛',
    CaR:'真实构造和移位改进；训练教师按净效益选动作'};
  const style=(s,rows,cols)=>{
    s.showGridLines=false;
    const r=s.getRangeByIndexes(0,0,rows,cols);r.format.font={name:'Arial',size:10,color:'#223750'};
    r.format.verticalAlignment='center';r.format.rowHeight=24;
    s.getRangeByIndexes(4,0,1,cols).format={fill:'#FFF0E4',font:{name:'Arial',size:10,bold:true,color:'#223750'},wrapText:true,rowHeight:34};
    s.getRange('A2').format.font={name:'Arial',size:14,bold:true,color:'#173451'};
    s.freezePanes.freezeRows(5);s.freezePanes.freezeColumns(2);
  };
  const detail=wb.worksheets.add('逐例复现v2');
  const headers=['方法','实例','批次','运行状态','可行状态','净效益 U','满值货值 U','等价损失 U','品质货损 U','距离 km','制冷 U','等待 min','用车数','最低品质','总测量 s','搜索超时 s','1秒净效益 U','10秒净效益 U','60秒净效益 U','最终路线来源','证据文件','同目标','训练步数','CPU/GPU','失败标记'];
  detail.getRange('A2').values=[['十方法逐实例复算']];
  detail.getRange('A3').values=[['第0折：R+RC训练38例，C2验证4例；47例冻结池，C1五例测试保持关闭。单开发种子1000。']];
  detail.getRangeByIndexes(4,0,1,headers.length).values=[headers];
  const detailRows=all.map(r=>{
    const q=r.final??{};const metric=k=>q[k]??'n.a.';
    const at=t=>r.anytime?.[String(t)]?.incumbent?.score?.net_benefit_U??'n.a.';
    return [r.method,r.case,r.batch,r.status,r.feasible?'VALID':'INVALID',metric('net_benefit_U'),metric('nominal_value_U'),metric('equivalent_loss_cost_U'),metric('quality_loss_value_U'),metric('distance_km'),metric('refrigeration_cost_U'),metric('waiting_min'),metric('used_vehicles'),metric('minimum_quality'),r.timing?.total_measured_s??r.elapsed_s??'n.a.',r.timing?.search_overrun_s??'n.a.',at(1),at(10),at(60),r.selected_origin??(r.reused?'历史神经记录':'距离控制'),r.evidence,r.same_objective===false?'否':'是',d.training[r.method]?.steps??'n.a.',r.reused?'dev11 GPU；历史批次':'CPU 1核；新神经为本机CPU',r.feasible&&!r.failure?0:1];
  });
  detail.getRangeByIndexes(5,0,detailRows.length,headers.length).values=detailRows;
  style(detail,detailRows.length+5,headers.length);
  detail.getRange('A1:B60').format.columnWidth=22;detail.getRange('C1:D60').format.columnWidth=40;
  detail.getRange('E1:T60').format.columnWidth=18;detail.getRange('U1:U60').format.columnWidth=85;
  detail.getRange('V1:X60').format.columnWidth=23;detail.getRange('F6:S60').setNumberFormat('#,##0.00');
  detail.getRange('M6:M60').setNumberFormat('0');detail.getRange('N6:N60').setNumberFormat('0.00%');
  detail.getRange('Y1:Y60').format.columnWidth=18;detail.tables.add(`A5:Y${detailRows.length+5}`,true,'TenMethodsDetail');
  detail.getRange(`E6:E${detailRows.length+5}`).conditionalFormats.add('containsText',{text:'INVALID',format:{fill:'#FCE8E6',font:{color:'#9C2323',bold:true}}});
  const main=wb.worksheets.getItem('模型性能对比');
  for(const t of [...main.tables.items]) t.delete();
  main.getRange('A1:P30').unmerge();main.getRange('A1:P30').clear({applyTo:'all'});
  main.getRange('A2').values=[['十方法冷链开发验证结果（v2）']];
  main.getRange('A3').values=[['2026-10-21。新运行明确使用本机单核CPU；神经仅一轮38步，尚未证明收敛。基础与D为dev11历史回放，正式测试未开放。']];
  main.getRange('A5:O5').values=[['方法','真实骨干 / 搜索','研究来源','参数量 M','对比身份','当前状态','c205 U','c206 U','c207 U','c208 U','均值净效益 U','均值等价损失 U','可行率','平均实测 s','适配与限制']];
  main.getRange('P5').values=[['失败率']];
  for(let i=0;i<order.length;i++) {
    const name=order[i],row=6+i,q=d.qualification.find(q=>q.method===name),rs=all.filter(r=>r.method===name);
    const params=d.training[name]?.parameters??(name==='MASKCO-base'?19127808:name==='Ours-D-candidate'?19258880:null);
    main.getRange(`A${row}:O${row}`).values=[[name,arch[name],venue[name],params==null?'n.a.':params/1e6,q.counts_as_comparator?'10项对比':'额外参照 / 候选',q.status==='DISTANCE_CONTROL_INVALID_QUALITY'?'距控无效':'开发验证通过',...['c205','c206','c207','c208'].map(c=>rs.find(r=>r.case===c)?.final?.net_benefit_U??'n.a.'),'n.a.','n.a.',q.valid_instances/4,rs.reduce((a,r)=>a+(r.timing?.total_measured_s??r.elapsed_s??0),0)/4,note[name]??'同目标完整路线审计；单验证几何，不代表正式复现收敛']];
    main.getRange(`K${row}`).formulas=[[`=IF(COUNT(G${row}:J${row})=4,AVERAGE(G${row}:J${row}),"n.a.")`]];
    main.getRange(`L${row}`).formulas=[[`=IF(COUNTIFS('逐例复现v2'!$A$6:$A$53,A${row},'逐例复现v2'!$E$6:$E$53,"VALID")=4,SUMIFS('逐例复现v2'!$H$6:$H$53,'逐例复现v2'!$A$6:$A$53,A${row})/4,"n.a.")`]];
    main.getRange(`P${row}`).formulas=[[`=SUMIFS('逐例复现v2'!$Y$6:$Y$53,'逐例复现v2'!$A$6:$A$53,A${row})/4`]];
  }
  main.getRange('A20:D20').values=[['历史负结果','净效益差 U','等价损失降低率','说明']];
  main.getRange('A21:D21').values=[['D - MASKCO基础',null,null,'保留原dev11同批次负结果']];
  main.getRange('B21').formulas=[['=K9-K8']];main.getRange('C21').formulas=[['=(L8-L9)/L8']];
  main.getRange('A23').values=[['原v1的逐例记录、消融与论文模板保留原身份。新逐例路线见“逐例复现v2”；每方法来源、依赖、检查点与命令见“训练资格v2”。']];
  main.getRange('A25').values=[['OR-Tools/PyVRP不参与同目标排名。新结果仅第0折4例验证，不新增Holm检验家族，不报告最优性gap或净利润百分比。']];
  style(main,26,16);main.freezePanes.freezeRows(5);
  main.getRange('A1:A26').format.columnWidth=25;main.getRange('B1:C26').format.columnWidth=31;
  main.getRange('D1:E26').format.columnWidth=20;main.getRange('F1:F26').format.columnWidth=22;
  main.getRange('G1:N26').format.columnWidth=19;main.getRange('O1:O26').format.columnWidth=64;
  main.getRange('A6:O17').format.rowHeight=43;main.getRange('O6:O17').format.wrapText=true;
  main.getRange('D6:D17').setNumberFormat('0.000');main.getRange('G6:L17').setNumberFormat('#,##0.00');main.getRange('M6:M17').setNumberFormat('0.0%');main.getRange('N6:N17').setNumberFormat('0.00');main.getRange('B21').setNumberFormat('#,##0.00');main.getRange('C21').setNumberFormat('0.00%');
  main.getRange('P1:P26').format.columnWidth=18;main.getRange('P6:P17').setNumberFormat('0.0%');main.tables.add('A5:P17',true,'TenMethodsSummary');
  const qualify=wb.worksheets.add('训练资格v2');
  qualify.getRange('A2').values=[['来源、训练和复现资格']];qualify.getRange('A3').values=[['网络与适配通过不等于原论文训练复现；全部正式资格仍为未开放。各环境独立写入，基础包只读继承。']];
  const qh=['方法','计入10项','源码已具备','原生网络运行','本任务适配','验证完成','正式资格','真实参数量','更新步数','非零梯度步','最终轮训练 s','检查点','检查点 SHA256','作者仓库','源 commit','许可证证据','隔离依赖','真实验证命令','预算已用/12','训练范围','备注','真实训练命令','累计成功训练 s'];
  qualify.getRangeByIndexes(4,0,1,qh.length).values=[qh];
  const qr=[];
  for(const q of d.qualification){
    const t=q.training,pin=q.source_pin;
    let command='复算已有记录；无新配置';
    if(t) command=(JSON.parse(await fs.readFile(dir+`/../${q.method}/validation_full38_command.json`,'utf8'))).command.join(' ');
    if(['ALNS','VNS'].includes(q.method))command=(JSON.parse(await fs.readFile(dir+`/../${q.method}/validation01_launcher.json`,'utf8'))).command.join(' ');
    qr.push([q.method,q.counts_as_comparator?'是':'否',q.source_downloaded?'已下载':'自编VNS',q.native_network_executed?'作者网络通过':'n.a.',q.same_objective_adaptation_passed?'同目标开发适配':'距控，未适配',q.validation_completed?'4例完成':'未完成','未开放',t?.parameters??'n.a.',t?.steps??'n.a.',t?.nonzero_gradient_steps??'n.a.',t?.training_cost_s??'n.a.',t?.checkpoint??'n.a.',t?.checkpoint_sha256??'n.a.',pin?.upstream_repo??(q.method==='VNS'?'本项目实现':'MASKCO_code'),pin?.commit??'见历史身份',q.licenses.map(x=>x.path).join('; ')||'见原项目许可',d.dependencies[q.method]?.path??d.dependencies[q.method+'_cpu']?.path??'见历史运行身份',command,d.validation_budget_total[q.method]??'见原记录',t?'第0折 R+RC；训练38例':'见原运行身份',q.method==='CaDA'?'非零梯度少、单客单车退化保留':q.method==='CaR'?'改进头实际更新；完整教师和无效候选均留痕':'只做开发验证，不宣称收敛',t?.training_command?.join(' ')??'n.a.',t?.cumulative_completed_training_s??'n.a.']);
  }
  qualify.getRangeByIndexes(5,0,qr.length,qh.length).values=qr;
  style(qualify,qr.length+5,qh.length);qualify.getRange('A1:G30').format.columnWidth=23;
  qualify.getRange('H1:K30').format.columnWidth=19;qualify.getRange('L1:R30').format.columnWidth=72;
  qualify.getRange('S1:S30').format.columnWidth=19;qualify.getRange('T1:U30').format.columnWidth=52;
  qualify.getRange('H6:K17').setNumberFormat('#,##0.00');qualify.getRange('H6:J17').setNumberFormat('#,##0');
  qualify.getRange('V1:V30').format.columnWidth=95;qualify.getRange('W1:W30').format.columnWidth=23;qualify.getRange('W6:W17').setNumberFormat('0.00');qualify.tables.add('A5:W17',true,'TenMethodsQualification');
  const failure=wb.worksheets.add('失败预算v2');failure.getRange('A2').values=[['失败、退化与预算记录']];
  failure.getRange('A3').values=[['首轮、补跑、环境失败与原距离控制都保留；总次数按配置身份合并，不因换目录重置。']];
  const fh=['类型','方法','实例/范围','状态/原因','证据/原记录','预算已用','上限','度量/说明'];
  const fr=[];
  for(const f of d.failures)fr.push(['训练兼容失败',f.method,'train',f.error,f.evidence,'n.a.',12,'尚未读取validation；不计选参访问，原错误文件保留']);
  for(const f of d.verification_failures??[])fr.push(['训练角色重载审计',f.method,f.phase,f.error,f.evidence,0,12,f.correction]);
  for(const f of d.retained_original_failures)fr.push(['历史原始失败',f.method,f.case,f.failure??f.status,f.evidence,'见原配置',12,'原报告未覆盖']);
  fr.push(['历史依赖失败','PyVRP','环境安装',d.retained_environment_failure.cause,'validation_baselines_20261021/run02/install.log','n.a.',12,'未产生validation输出']);
  for(const f of d.local_environment_failures)fr.push(['本机依赖失败',f.method,'环境创建',f.error,'本轮envs/'+f.method,'n.a.',12,'改用独立clean_env只读继承，不覆盖失败目录']);
  for(const r of d.controls)fr.push(['历史无效距离控制',r.method,r.case,r.status,r.evidence,'见原配置',12,'品质不合格，净效益不可用']);
  for(const [m,total] of Object.entries(d.validation_budget_total))fr.push(['预算',m,'fold0','已合并历史与本轮配置','budget；classical_budget.json',total,12,'seed1000；失败与功能访问按身份计入']);
  for(const r of d.pilots)fr.push(['首轮负结果',r.method,r.case,r.status,r.evidence,1,12,r.final?.net_benefit_U??'n.a.']);
  failure.getRangeByIndexes(4,0,1,fh.length).values=[fh];failure.getRangeByIndexes(5,0,fr.length,fh.length).values=fr;
  style(failure,fr.length+5,fh.length);failure.getRange('A1:C80').format.columnWidth=25;failure.getRange('D1:E80').format.columnWidth=95;failure.getRange('F1:G80').format.columnWidth=14;failure.getRange('H1:H80').format.columnWidth=85;
  failure.tables.add(`A5:H${fr.length+5}`,true,'TenMethodsFailures');
  failure.getRange(`D6:D${fr.length+5}`).format.wrapText=true;
  failure.getRange(`D6:D${fr.length+5}`).format.autofitRows();
  for(const s of wb.worksheets.items.slice(1,6)){
    if(JSON.stringify({v:s.getUsedRange().values,f:s.getUsedRange().formulas})!==unchanged[s.name])throw new Error('Unintended source sheet change: '+s.name);
  }
  wb.recalculate();
  const errors=await wb.inspect({kind:'match',searchTerm:'#REF!|#DIV/0!|#VALUE!|#NAME\\?|#NUM!|#NULL!|#SPILL!|#CALC!',options:{useRegex:true,maxResults:100},maxChars:3000});
  await fs.writeFile(dir+'/formula_errors.ndjson',errors.ndjson);
  const check=await wb.inspect({kind:'region',sheetId:'模型性能对比',range:'G6:N17',maxChars:6000});
  await fs.writeFile(dir+'/summary_check.ndjson',check.ndjson);
  // Static scientific source values are independently recomputed in Python;
  // check summary Excel formulas against that independent result.
  const values=main.getRange('K6:M17').values;
  for(let i=0;i<order.length;i++){
    const q=d.qualification.find(q=>q.method===order[i]);
    if(q.mean_net_benefit_U!=null&&(!Number.isFinite(values[i][0])||!Number.isFinite(values[i][1])))throw new Error('Non-numeric summary '+order[i]);
    if(q.mean_net_benefit_U!=null&&Math.abs(values[i][0]-q.mean_net_benefit_U)>1e-6)throw new Error('mean mismatch '+order[i]);
    if(q.mean_equivalent_loss_cost_U!=null&&Math.abs(values[i][1]-q.mean_equivalent_loss_cost_U)>1e-6)throw new Error('loss mismatch '+order[i]);
  }
  for(const [name,range,file] of [['模型性能对比','A1:F18','summary'],['模型性能对比','G5:P17','metrics'],['逐例复现v2','A1:J15','detail'],['训练资格v2','A1:K17','qualification'],['失败预算v2','A1:D16','failures']]){
    const blob=await wb.render({sheetName:name,range,scale:1,format:'png'});await fs.writeFile(dir+'/'+file+'.png',new Uint8Array(await blob.arrayBuffer()));
  }
  const output=dir+'/outputs/01a15de6/MASKCO_对比方法_数据集与指标总表_v2.xlsx';
  await fs.mkdir(dir+'/outputs/01a15de6',{recursive:true});await (await SpreadsheetFile.exportXlsx(wb)).save(output);
  await fs.writeFile(dir+'/workbook_verification.json',JSON.stringify({output,preservedHistoricalSheets:Object.keys(unchanged),summaryComparedToIndependentAudit:true,formalTestsOpen:false,detailRows:detailRows.length,sheets:wb.worksheets.items.map(s=>s.name)},null,2));
  console.log(JSON.stringify({output,detailRows:detailRows.length,summaryFormulaMatches:true}));
}
