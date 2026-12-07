"""Compose the twenty-slide report after the paired replication is audited."""
from pathlib import Path

b=Path(__file__).resolve().parent
s=(b/'build_recent_deck.mjs').read_text(encoding='utf8')
def part(a,z):
    start=s.index(a)
    return s[start:s.index(z,start)]

head=s[:s.index('// Report cover')]
for name in ['academic_frameworks','academic_details','academic_results']:
    head=head.replace(name+'_blue.mjs',name+'_compact.mjs')
head=head.replace("import fs from 'node:fs/promises';", "import fs from 'node:fs/promises';\nimport {drawTaskObjective,drawReconstructionCombined,drawRecentEffects,drawComponentEffects} from './compact_visuals.mjs';\nimport {drawSyncComparison,drawSyncAblation,drawProcessTime,drawCompactConclusion} from './compact_sync_visuals.mjs';")
start=head.index('const C=');end=head.index('const FONT=',start)
head=head[:start]+"const C={navy:'#293E52',blue:'#2C6E9F',cyan:'#8BBFD8',teal:'#477FA8',orange:'#D55E00',red:'#B7653A',ink:'#263445',gray:'#7F8C98',light:'#F5F7F9',pale:'#EAF2F8',line:'#DCE2E7',white:'#FFFFFF'};\n"+head[end:]
head=head.replace("const refText=", "const syncPath=BASE+'/supplement_sync_20261120/results/sync01';\nconst sync=JSON.parse(await fs.readFile(syncPath+'/sync_summary.json','utf8'));\nif(sync.independent_audit.status!=='PASS'||sync.independent_audit.endpoints!==360)throw new Error('Paired replication is not complete');\nconst refText=")
parts=[head,part('// Report cover','// 3. Task.')]
parts.append("""
{
 const a=add('静态冷链配送：在硬约束下最大化车队净效益','统一净效益 U：品质折算交付价值减里程与制冷费用',[ROOT+'/C-VRP_Cold-chainVehicleRoutingProblem/configs/static_delivery/publication_model_v1.json']);
 drawTaskObjective(a,ctx);
}
""")
parts.append(part('// 5. Base method.',"{\n const a=add('固定模型"))
parts.append(part('// 6. Complete framework',"{\n const a=add('普通重插"))
parts.append(part("{\n const a=add('固定模型",'// 6. Complete framework'))
parts.append(part("{\n const data=JSON.parse(await fs.readFile(DIR+'/build/heatmap_case.json'",'// 7. Split.'))
parts.append("""
{
 const a=add('经济重构：边分数引导插位与跨车访问顺序','一次预测支持多种经济重构，候选统一按严格冷链净效益择优',[total,main]);
 drawReconstructionCombined(a,ctx);
}
""")
parts.append(part('// 7. Split.','// 8. Dataset selection.'))
parts.append(part("{\n const a=add('数据来源与版本'",'// 9. Actual spatial charts.'))
parts.append(part('// 9. Actual spatial charts.','// Evaluation protocol.'))
parts.append("""
{
 const a=add('评价协议：同核、同初解、同预算，分批报告结果','同一案例和种子内的方法共用物理核，在线搜索预算均为 60 秒',[recent,main,syncPath+'/RESULTS.md']);
 table(a,[['实验组','案例 / 种子','方法数','终点 / 独立复算路线'],
 ['近期五法比较','30个已测案例 × 3种子','6','540 / 12,239'],
 ['同期强对照与消融','同30例 × 同3种子','4','360 / '+sync.independent_audit.routes.toLocaleString('en-US')],
 ['历史全方法比较','27个主面板案例 × 3种子','13','1,053 / 30,899']],65,118,1140,240,[330,310,120,380],23,[2]);
 const labels=[['输入','100客、20吨、固定单位映射'],['配对','共同初解、种子与物理核'],['计时','模型就绪后60秒在线搜索'],['评价','路线、时刻与净效益独立复算']];
 labels.forEach(([v,d],i)=>{const x=75+i*290;shape(a,x,405,270,112,C.light,C.line,'roundRect');text(a,v,x+10,416,250,34,27,C.blue,true,'center');text(a,d,x+10,459,250,45,22,C.ink,false,'center');});
 text(a,'主面板：27例 / 20几何。低重叠 XTW：10例，其中7例复用、3例替换。',75,548,1120,35,24,C.navy);
 text(a,'MASKCO 使用冷链适配权重；近期四项神经对照使用作者公开权重直接迁移。',75,590,1120,30,22,C.gray);
}
""")
parts.append(part("{\n const a=add('近期主结果｜六法", "{\n const a=add('近期主结果｜五项"))
parts.append(part('const methods=',"{\n const a=add('历史同期十三法"))
parts.append(part("{\n const a=add('历史同期十三法",'// 13. Complete ranking heatmap.'))
parts.append("""
{
 const a=add('近期五法比较：提升幅度与几何变异','相对同期 PyVRP：三来源等权 +2,661.58 U，17/20 个几何获胜',[recent]);
 drawRecentEffects(a,ctx);
}
{
 const a=add('补充验证：锁版四法的同期强基线比较','三个主来源及低重叠 XTW 均列同期四法第 1；全部终点独立复算通过',[syncPath+'/RESULTS.md']);
 drawSyncComparison(a,ctx,sync);
}
{
 const a=add('同规则消融：热图在固定时间预算下的净增量','仅改变排序信息，保留同一搜索结构、分车规则、初解与严格评价',[syncPath+'/RESULTS.md']);
 drawSyncAblation(a,ctx,sync);
}
{
 const a=add('组件解释：顺序分车收益与品质、成本取舍','同批组件对比与分项分解回答不同问题，热图贡献单独计算',[main]);
 drawComponentEffects(a,ctx);
}
""")
route=part("{\n const data=JSON.parse(await fs.readFile(DIR+'/build/route_case.json'",'// 14-16. Each dataset comparison.')
route=route.replace("'路线案例｜同一 XTW 案例的两种 60 秒终点'","'实例解释：路线结构、车数与模型使用'")
route=route.replace("'本例净收益增加 112.36 U，车辆由 6 辆减为 5 辆；作为配对路线实例展示'","'本例 +112.36 U、6→5辆车；原面板普通重插的热图选用比例为61%–72%'")
parts.append(route)
parts.append("""
{
 const a=add('计算成本：在线预算与独立进程总用时','进程总时间覆盖启动、准备、搜索与输出；在线解选择仍统一截止于 60 秒',[syncPath+'/RESULTS.md']);
 drawProcessTime(a,ctx,sync);
}
{
 const a=add('研究结论：掩码重构与经济分车的静态冷链优化','完整方法的竞争力与热图的独立增量，分别由近期比较和同规则消融支持',[recent,syncPath+'/RESULTS.md',main]);
 drawCompactConclusion(a,ctx,sync);
 note(a,refText);note(a,JSON.stringify(recentSources));
}

if(P.slides.items.length!==20)throw new Error('Expected 20 slides, got '+P.slides.items.length);
await fs.writeFile(DIR+'/build/slide_manifest_compact.json',JSON.stringify({slideList,chartOwners:[...new Set(chartOwners)],tableOwners:[...new Set(tableOwners)]},null,2));
await (await PresentationFile.exportPptx(P)).save(DIR+'/build/candidate_compact.pptx');
console.log('Exported',P.slides.items.length);
""")
code='\n'.join(parts).replace('fill:C.red','fill:C.navy').replace('candidate_compact.pptx','candidate_compact_final.pptx')
(b/'build_compact_deck.mjs').write_text(code,encoding='utf8')
for old,new in [('embed_academic_chart_data.py','embed_compact_chart_data.py'),('finalize_academic.mjs','finalize_compact.mjs'),('prepare_academic_package.py','prepare_compact_package.py')]:
    t=(b/old).read_text(encoding='utf8').replace('academic','compact').replace('candidate_compact','candidate_compact_final').replace('chart_data_compact_ready','chart_data_compact_final_ready').replace('final_compact_ready','final_compact_delivery_ready').replace('MASKCO_静态冷链多车配送优化_学术汇报_20261120.pptx','MASKCO_静态冷链模型汇报_20页完整版_20261120.pptx').replace('Prepared 35-slide','Prepared 20-slide')
    (b/new).write_text(t,encoding='utf8')
print('Created twenty-slide builder; the audited results are required at runtime')
