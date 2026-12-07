from pathlib import Path

b=Path(__file__).resolve().parent
s=(b/'build_visual_deck.mjs').read_text(encoding='utf-8')
s=s.replace('drawFramework}', 'drawFramework,drawHybridReconstruction,drawSplitSearch}')
s=s.replace('drawDataFlow,drawProtocol,drawComparators,drawPlan,drawFuture,drawProgress', 'drawDataFlow,drawProtocol,drawComparators,drawResearchOverview,drawDataSelection')
s=s.replace("import {drawRankHeatmap", "import {drawHeatmapUse,drawSplitUse,drawPaperConclusion} from './paper_visuals.mjs';\nimport {drawRankHeatmap")

def block(start,end,new):
 global s
 a,z=s.index(start),s.index(end)
 s=s[:a]+new.strip()+'\n'+s[z:]

block('// 1. Reference cover composition.','// 2. Overview.','''
// Model report cover.
{
 const a=P.slides.add();a.background.fill=C.navy;shape(a,32,21,1216,679,C.white);
 text(a,'基于 MASKCO 掩码重构与经济分车的',70,180,1140,82,51,C.ink,true,'center');
 text(a,'静态冷链多车配送优化',90,276,1100,82,59,C.ink,true,'center');
 text(a,'模型设计与实验结果',220,435,840,58,38,C.gray,false,'center');
 text(a,'2026 年 11 月 20 日',300,538,680,42,30,C.ink,false,'center');
 a.speakerNotes.text='论文主方法为已锁版ORDER_SPLIT，依据2026年11月20日研究归档。'+BASE+'/archive_20261120_maskco_static_coldchain/归档与论文判断.md';
 slideList.push({number:1,title:'基于MASKCO掩码重构与经济分车的静态冷链多车配送优化'});
}
''')
block('// 2. Overview.','// 3. Task.','''
// Research overview.
{
 const a=add('研究概览｜MASKCO 掩码重构与经济分车协同优化','以统一冷链净效益连接模型预测、组合搜索与配对实验',[main,total]);
 drawResearchOverview(a,ctx);
}
''')
anchor="{\n const data=JSON.parse(await fs.readFile(DIR+'/build/heatmap_case.json','utf8'));"
details='''
{
 const a=add('普通重插｜一次预测支持六种经济重构试选','排序信息缩小候选范围，实际收益由严格冷链路线评价决定',[total,main]);
 drawHybridReconstruction(a,ctx);
}
{
 const a=add('跨车重构｜访问顺序搜索与经济分车相结合','每三轮触发，选取 2–4 条完整路线、至多 24 客，分车组限时 0.30 秒',[total,main]);
 drawSplitSearch(a,ctx);
}
'''
s=s.replace(anchor,details+'\n'+anchor,1)
s=s.replace("'四个阶段保持统一冷链评价，当前完整锁版为 ORDER_SPLIT'", "'MASKCO 骨干保持冻结，插位保护、预测复用和经济分车逐步组合'")
data_page='''
{
 const a=add('数据选取｜三类外部来源保留不同空间与需求特征','公开原件固定选取，统一静态配送评价，同时保留来源身份',[main,EXT+'/来源输入对照.md',DIR+'/references.md']);
 drawDataSelection(a,ctx);note(a,refText);
}
'''
s=s.replace('// 9. Actual spatial charts.', data_page+'\n// 9. Actual spatial charts.')

# Mechanism measurements are part of the locked validation.
measures='''
{
 const a=add('机制记录｜热图参与了多数普通重插时段','原始与校准热图合计被选中约 61%–72%；同一预测在重构中复用',[EXT+'/reserved_validation/results/reserve02/分车机制.md']);
 const usage=JSON.parse(await fs.readFile(DIR+'/build/heatmap_use.json','utf8'));
 drawHeatmapUse(a,ctx,usage);chartOwners.push(P.slides.items.length);
 note(a,JSON.stringify(usage.chart));
 note(a,'完成试选的时段按三类边排序统计，含既定轮换次序处理的平局。regret-2是另一维度，三来源使用比例40.0/35.2/31.5%。热图选择比例不等于净效益贡献比例。');
}
{
 const a=add('机制记录｜经济分车反复更新车队历史最好值','记录实际搜索过程中的直接改进次数，按几何等权汇总',[EXT+'/reserved_validation/results/reserve02/分车机制.md']);
 drawSplitUse(a,ctx);
 note(a,'三来源神经版平均尝试12562/9775/11175条访问序列，前向8.23/8.21/8.24秒。直接刷新纪录是当时提高历史最佳U，不代表所有后续方法差异都来自分车。');
}
'''
s=s.replace('// 19. Throughput.',measures+'\n// 19. Throughput.')

block('// 23. Input distribution.','// 28. Limitations.','')
block('// 28. Limitations.','// 29. Final conclusion.','''
// Evidence scope.
{
 const a=add('结果讨论｜完整方法与热图独立贡献分别解释','主结论来自统一冷链口径、固定 60 秒预算和配对实现下的完整比较',[main,low,EXT+'/来源输入对照.md',BASE+'/archive_20261120_maskco_static_coldchain/归档与论文判断.md']);
 table(a,[['维度','已有结果与解释范围'],['完整方法','三来源均进入完整13法前三；18/20几何超过同批ALNS'],['学习增量','丹麦 −0.95 U，XTW +29.35 U，GH +30.22 U；来源差异明确'],['低重叠复核','XTW 完整方法仍第1；同规则热图增量 +3.42 U，5/10几何改善'],['任务映射','100客、20吨、单仓静态配送；保留原坐标和固定单位映射'],['计算与权重','在线同核同60秒；MASKCO为单一冻结检查点，离线训练量不同']],65,118,1140,415,[220,920],25);
 text(a,'丹麦四项构造式学习参比各有 15/15 次保留共同初解，按实际运行终点报告。',70,565,1120,41,24,C.gray);
}
''')
block('// 29. Final conclusion.','// Appendix: full reported values.','''
// Research conclusions.
{
 const a=add('研究结论｜MASKCO 与经济分车形成有竞争力的冷链方法','完整方法的性能与热图的独立增量均由同规则配对实验报告',[main,low,total]);
 drawPaperConclusion(a,ctx);
}
''')
block('// 22. Neural attribution.','// Evidence scope.','')
s=s.replace('丹麦初解诊断：总预测掩码均为 40 客，展示实际移动客户中的前 10 客','丹麦初解条件示例：总预测掩码均为 40 客，展示实际移动客户中的前 10 客')
s=s.replace("'低重叠十例改善 5/10 个几何，尚未达到严格多数门槛'", "'低重叠复核保留完整方法的排名优势，热图增量为 +3.42 U'")
s=s.replace("'均值与重复稳定性同时判定，三个固定搜索种子均保留'", "'三个配对搜索种子与几何簇区间共同描述收益的稳定性'")
s=s.replace("stat(s,['2 / 13','1 / 13','1 / 13'][k],'完整阵容名次',900,135,270);", "stat(s,['2 / 13','1 / 13','1 / 13'][k],'完整阵容名次',900,135,270);\n text(s,'对 ALNS '+['+0.019%','+0.056%','+0.025%'][k],875,289,320,34,24,C.teal,true,'center');")
s=s.replace("['5 个母实例补集，3 个种子；四项构造式神经参比均沿用共同初解。','10 个预定几何，3 个种子；另有低重叠补充复核。','12 个时窗实例对应 5 个客户几何，先组内平均。']", "['5 个几何、3 个种子；对 ALNS 5/5 个几何改善。','10 个几何、3 个种子；对 ALNS 8/10 个几何改善。','12 例、5 个几何，组内先平均；对 ALNS 5/5 个几何改善。']")
s=s.replace("'热图复用针对在线吞吐量，但净收益仍由同时间终点决定'", "'预测复用减少重复前向开销，最终比较采用同一时间预算'")
s=s.replace("'开发归因显示热图有信息，外部验证继续检验信息能否带来稳定净收益'", "'置乱对照测量客户边对应关系的信息贡献，主验证报告完整求解收益'")
s=s.replace("'预留三来源和低重叠复核单独承担确认角色。'", "'三来源主验证和低重叠复核分别报告完整方法结果。'")
s=s.replace("'1,053 主验证与 117 补充终点", "'1,053 主验证与 117 补充终点")
s=s.replace(",['荷比订单','Bazelmans et al. The Vehicle Routing Problem with\\nPickups, Deliveries, and Scheduled Linehauls','EJOR，2026\\n2025 年提前在线']", "")
s=s.replace("DIR+'/build/render_visual'", "DIR+'/build/render_paper'")
s=s.replace("dataLabelOverrides:r.values.flatMap", "dataLabels:{showValue:labels,position:'outEnd',numberFormatCode:format,textStyle:{typeface:NUM,fontSize:18,fill:C.ink}},dataLabelOverrides:r.values.flatMap")
s=s.replace("[{idx,position:'inEnd'", "[{idx,showValue:true,position:'inEnd'")
s=s.replace("DIR+'/build/render_visual/'", "DIR+'/build/render_paper/'")
s=s.replace("DIR+'/build/candidate_visual.pptx'", "DIR+'/build/candidate_paper.pptx'")
s=s.replace("DIR+'/build/slide_manifest_visual.json'", "DIR+'/build/slide_manifest_paper.json'")
(b/'build_paper_deck.mjs').write_text(s,encoding='utf-8')
print('build_paper_deck.mjs ready')
