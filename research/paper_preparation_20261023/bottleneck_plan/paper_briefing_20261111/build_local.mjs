import fs from 'node:fs/promises';
import path from 'node:path';
import {fileURLToPath,pathToFileURL} from 'node:url';
import {Presentation,PresentationFile} from 'file:///C:/Program%20Files/WindowsApps/OpenAI.CodexPrimaryRuntime.v26-1110-778-0_26.1110.778.0_x64__3k8sg7r9htsxt/dependencies/node/node_modules/@oai/artifact-tool/dist/artifact_tool.mjs';
import {build} from './slides.mjs';
const HERE=path.dirname(fileURLToPath(import.meta.url));
const SKILL='C:/Users/mmc/.codex/plugins/cache/openai-primary-runtime/presentations/26.1110.11258/skills/presentations';
const PYTHON='C:/Program Files/WindowsApps/OpenAI.CodexPrimaryRuntime.v26-1110-778-0_26.1110.778.0_x64__3k8sg7r9htsxt/dependencies/python/python.exe';
process.env.RUNTIME_NODE_MODULES='C:/Program Files/WindowsApps/OpenAI.CodexPrimaryRuntime.v26-1110-778-0_26.1110.778.0_x64__3k8sg7r9htsxt/dependencies/node/node_modules';
const {applyPresentationChartFont,finalizePresentation}=await import(pathToFileURL(path.join(SKILL,'container_tools/artifact_tool_utils.mjs')));
const TMP=path.join(HERE,'.build');
await fs.mkdir(TMP,{recursive:true});
await fs.mkdir(path.join(HERE,'output'),{recursive:true});
const C={bg:'#F4F2EA',ink:'#203C39',dark:'#123C38',green:'#1F7367',mint:'#D4E7DE',rust:'#A45537',gray:'#64736D',line:'#CBD4CC',white:'#FFFFFF'};
function text(s,t,x,y,w,h,size=22,color=C.ink,bold=false){return s.shapes.add({geometry:'textbox',position:{left:x,top:y,width:w,height:h},fill:'none',line:{fill:'none',width:0},text:{text:t,style:{typeface:'Microsoft YaHei',fontSize:size,color,bold,insets:0,verticalAlignment:'top'}}});}
function rect(s,x,y,w,h,fill){return s.shapes.add({geometry:'rect',position:{left:x,top:y,width:w,height:h},fill,line:{fill:'none',width:0}});}
function table(s,values,x,y,width,height,widths,size=20){const t=s.tables.add({rows:values.length,columns:values[0].length,left:x,top:y,width,height,values,columnWidths:widths});t.borders.assign({fill:C.line,width:1,style:'solid'});for(let i=0;i<values.length;i++)for(let j=0;j<values[0].length;j++){const c=t.getCell(i,j);c.fill=i===0?C.dark:(i%2?C.white:'#EAF0E9');c.text.style={fontSize:size,typeface:'Microsoft YaHei',bold:i===0,color:i===0?C.white:C.ink,insets:9,verticalAlignment:'middle'};}return t;}
function replace(s,needle,value){const found=s.shapes.items.find(x=>x.text.toString().includes(needle));if(!found)throw Error('Missing authored text: '+needle);found.text=value;return found;}
const p=Presentation.create({slideSize:{width:1280,height:720}});
const cover=p.slides.add();cover.background.fill=C.bg;
text(cover,'冷链车辆路径优化',52,54,1170,74,52,C.dark,true);
text(cover,'TAIL_LABELLED：规范出库下的多路线联合重组',54,143,1170,52,32,C.green,true);
text(cover,'模型、目标函数、数据与对照、实验证据及后续研究',54,214,1170,44,25,C.gray);
rect(cover,52,295,1176,133,C.dark);
text(cover,'研究问题',74,313,260,36,23,C.mint,true);
text(cover,'在相同60秒内，联合改变客户分配与访问顺序，\n能否通过品质—运输费用权衡，提高全部车辆总净效益？',74,356,1115,64,28,C.white,true);
text(cover,'+45.31 U',54,477,370,64,45,C.green,true);text(cover,'R/RC两几何等权，相对C60',54,548,370,55,22);
text(cover,'38 / 38',460,477,340,64,45,C.green,true);text(cover,'原开发批实例均值改善',460,548,340,55,22);
text(cover,'10个新几何',863,477,363,64,42,C.rust,true);text(cover,'公开派生任务的独立配对比较',863,548,363,55,22);
text(cover,'100客户 · 20吨 · 冻结MASKCO · 新增训练0次',54,640,1050,36,22,C.gray);
text(cover,'01 / 10',1144,677,90,24,15,C.gray);
cover.speakerNotes.text='R/RC开发结果来自fixed_count_regroup_20261110/round13_native_online；+45.31为每实例先平均两种子、R与RC再等权。38例是两套空间的时窗实例。新多几何实验单独统计，不合并旧分数。业务单位U为归一化费用单位。';
await build({presentation:p,input:{numbers:[2,3,4,5,6,7,8,9,10]}});
p.slides.getItem(1).tables.items[0].getCell(1,1).value='100客户／20,000 kg';
replace(p.slides.getItem(3),'两批采用相同','R为随机分布，RC为随机与簇状混合；各批分别配对，不拼接分数。');
const dp=replace(p.slides.getItem(4),'保持各原路线内部','原C：F(j) = max可行段 {F(i) + U(πᵢ₊₁:ⱼ)}，沿给定序列选择切点。\n尾段：在2—3条原路线间保序交织，以同覆盖组合联合改变客户分配和顺序。');dp.text.fontSize=21;
p.slides.getItem(4).tables.items[0].getCell(5,1).value='自适应移除—修复与接受，冻结ALNS 60秒';
const mech=replace(p.slides.getItem(6),'RC平均增加0.50辆','RC平均增加0.50辆；\nR平均增加0.28辆。\n品质收益抵消额外运输费用。\n\n三原路线组的局部收益占比\nRC 61.0% ／ R 55.6%。');mech.text.fontSize=21;
text(p.slides.getItem(6),'标签保存时长T、等待释放H、\n最晚出库L与品质年龄折线Q(d)。\n只比较同客户集合、同末站前缀。',846,371,363,95,19,C.gray);
const summaryPath=path.resolve(HERE,'../tail_labelled_xtw_multigeometry_20261111/summary.json');
let result=null;try{result=JSON.parse(await fs.readFile(summaryPath,'utf8'));}catch(e){if(e.code!=='ENOENT')throw e;}
if(result){
  p.slides.keep([0,1,2,3,4,5,6,7,8]);
  const s=p.slides.add();s.background.fill=C.bg;
  text(s,'多新几何结果与后续研究',52,35,1170,62,36,C.dark,true);
  const complete=result.status==='COMPLETE';
  const supported=result.decision==='MULTIGEOMETRY_TRANSFER_SUPPORTED';
  text(s,`10个XTW派生空间 × 5种子 × 5臂；${result.valid_cells}/250项审计有效`,52,116,1176,42,26,C.green,true);
  if(complete){
    const names={OFS_C:'C60',TAIL_PAIR:'PAIR',TAIL_TRIPLE:'TRIPLE',ALNS:'ALNS'};
    const signed=v=>(v>=0?'+':'')+v.toFixed(2);
    const rows=[['LABELLED相对','净效益 ΔU','品质损失 ΔU','距离＋制冷 ΔU','改善几何']];
    for(const arm of ['OFS_C','TAIL_PAIR','TAIL_TRIPLE','ALNS']){const a=result.paired[arm],m=a.mean;rows.push([names[arm],signed(m.net_benefit_U),signed(m.quality_loss_U),signed(m.distance_fee_U+m.refrigeration_U),`${a.positive_geometries}/10`]);}
    table(s,rows,52,178,1176,231,[260,220,240,260,196],20);
    text(s,supported?'多几何迁移门槛通过':'多几何有增益，但未通过相对ALNS的双门槛',52,445,1176,38,28,supported?C.green:C.rust,true);
    text(s,'相对C60的几何中位差 +49.12 U；n110/n125贡献差额总和的93.2%。',52,500,1176,58,23);
    text(s,'后续以限定域机制与适用边界为论文主线，解释几何及成本构成的异质性。\n支配证明、同时间收益与迁移稳健性分别论证；正式测试保持关闭。',52,575,1176,66,22,C.dark);
    replace(p.slides.getItem(8),'现有证据能支持什么','现有证据：方法机制、同时间收益与迁移边界');
    replace(p.slides.getItem(8),'通过开发门槛不等同','开发门槛不等同统计显著性；新几何配对结果见第10页，正式测试仍关闭。');
  }else{
    text(s,'NOT_COMPLETE',52,205,1176,60,40,C.rust,true);
    text(s,'本批执行或证据链不完整，不使用部分矩阵作方法收益判定。',52,293,1176,75,26);
    text(s,'后续先处理报告中登记的具体阻塞；本轮不自动重试或追加实验。\n原开发正向结果与XTW-n101停止结论各自保留。',52,412,1176,100,24);
  }
  text(s,'每几何先平均5个种子，再对10几何等权；不与原R/RC或XTW-n101拼分。',52,676,1090,25,14,C.gray);
  text(s,'10 / 10',1145,676,90,24,15,C.gray);
  s.speakerNotes.text='数据与结果：'+summaryPath+'；原件位于同包recovered/outputs。源XTW-n106/n110/n115/n120/n125/n129/n134/n139/n143/n148；保留仓库及前100客户，需求20000/Q，坐标和时间1440/H，精确欧氏距离。种子9000—9004，所有五臂在同一服务器运行。原定门槛以protocol_lock.json为准，不使用本批结果反向调整。';
}
for(const s of p.slides.items)for(const c of s.charts.items)applyPresentationChartFont(c,{fontFamily:'Microsoft YaHei'});
for(let i=0;i<p.slides.items.length;i++){
  const png=await p.export({slide:p.slides.getItem(i),format:'png',scale:1});
  await fs.writeFile(path.join(TMP,`slide-${i+1}.png`),new Uint8Array(await png.arrayBuffer()));
}
const draft=path.join(TMP,'candidate.pptx');
await (await PresentationFile.exportPptx(p)).save(draft);
await fs.writeFile(path.join(TMP,'build.json'),JSON.stringify({slides:p.slides.items.length,new_result:result?.decision??'RUNNING',draft},null,2));
if(process.argv.includes('--final')){
  const final=path.join(HERE,'output','TAIL_LABELLED_研究汇报_10页.pptx');
  const receipt=await finalizePresentation({workspaceDir:HERE,candidatePath:draft,finalPath:final,pythonExecutable:PYTHON,
    integrityValidatorPath:path.join(SKILL,'container_tools/inspect_presentation_package_integrity.py'),
    layoutValidatorPath:path.join(SKILL,'container_tools/inspect_presentation_layout_geometry.py'),
    layoutArgs:['--expected-slide-size-emu','12192000,6858000','--validate-bullet-geometry','--validate-heading-fit',...[2,4,5,6,7,8,9,10].flatMap(n=>['--require-native-table-slide',String(n)])],
    explicitTotalSlideCount:10,requiredNativeTableOwnerSlides:[2,4,5,6,7,8,9,10],requiredNativeChartOwnerSlides:[6,7,8],
    materializeLiteralChartWorkbooks:true,fontPolicy:{basis:'design',families:['Microsoft YaHei']},verifyArtifactToolImport:true,
    receiptPath:path.join(TMP,'final.validation.json')});
  console.log(JSON.stringify(receipt));
}else console.log(JSON.stringify({slides:p.slides.items.length,draft,status:'DRAFT'}));
