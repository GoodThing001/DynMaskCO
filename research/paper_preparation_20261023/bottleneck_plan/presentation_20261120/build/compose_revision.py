from pathlib import Path

base = Path(__file__).resolve().parent
src = (base / 'build_deck.mjs').read_text(encoding='utf-8')
src = src.replace("import path from 'node:path';", """import path from 'node:path';
import {drawTask,drawObjective,drawEvolution,drawSplit,drawFramework} from './mechanism_visuals.mjs';
import {drawDataFlow,drawProtocol,drawComparators,drawPlan,drawFuture,drawProgress} from './research_visuals.mjs';
import {drawRankHeatmap,drawDiagnostics,drawGaps,drawStoredHeatmap,drawRouteCase,drawPairedAblation} from './result_visuals.mjs';""")
src = src.replace("const compact=[5,9,13,18,30,31].includes(P.slides.items.length);", "const compact=h/rows.length<42 || size<=20;")
anchor = '// 1. Reference cover composition.'
src = src.replace(anchor, "const ctx={shape,text,table,chart,C,FONT,NUM};\n\n" + anchor)

def replace_section(start, end, text):
    global src
    a, b = src.index(start), src.index(end)
    src = src[:a] + text.strip() + '\n' + src[b:]

replace_section('// 2. Overview.', '// 3. Task.', '''
// 2. Overview.
{
 const s=add('进展｜完整方法已有竞争力，神经收益仍需稳定','当前重点：把神经预测的信息优势转为稳定的车队净收益',[main,low]);
 drawProgress(s,ctx);
}
''')
replace_section('// 3. Task.', '// 4. Objective.', '''
// 3. Task.
{
 const s=add('任务｜单仓、多车与冷链配送的约束关系','决策客户归属、访问顺序及合法时刻，以车队总净效益统一评价',[ROOT+'/C-VRP_Cold-chainVehicleRoutingProblem/configs/static_delivery/publication_model_v1.json']);
 drawTask(s,ctx);
}
''')
replace_section('// 4. Objective.', '// 5. Base method.', '''
// 4. Objective.
{
 const s=add('目标函数｜品质价值与运输、制冷费用共同决定 U','固定品质模型：P = 5/3 U/kg，c_d = 1 U/km，c_f = 0.0972 U/(车·min)',[ROOT+'/C-VRP_Cold-chainVehicleRoutingProblem/configs/static_delivery/publication_model_v1.json']);
 drawObjective(s,ctx);
 note(s,'零阶品质衰减 q_i=1−k(T)(t_服务完成−t_出库)，q_i≥0.8。k(T)=60*k_ref*exp[-Ea/R*(1/T−1/Tref)]，k_ref=3.08e−6 s−1，Ea=77900 J/mol，Tref=275 K。车速1 km/min；20吨车；启用费0。');
}
''')
replace_section('// 6. Method evolution.', '// 7. Split.', '''
// 6. Complete framework and learned scores.
{
 const s=add('整体框架｜冻结预测、经济重构与分车形成搜索闭环','同规则距离消融保留相同搜索结构，只替换排序信息',[total,main]);
 drawFramework(s,ctx);
}
{
 const data=JSON.parse(await fs.readFile(DIR+'/build/heatmap_case.json','utf8'));
 const s=add('真实热图｜遮蔽上下文改变同一批客户的边分数','丹麦初解诊断：总预测掩码均为 40 客，展示实际移动客户中的前 10 客',[data.source_npz,data.source_config,data.source_metadata]);
 drawStoredHeatmap(s,ctx,data);
 note(s,JSON.stringify(data));
 note(s,'两图是同一冻结网络与父状态的原始对称边logits，不是概率、可行性或净效益。共同色标取展示子矩阵的实际范围。该诊断与后面的XTW终点路线案例分属不同记录。');
}
{
 const s=add('方法演进｜从插位保护到预测复用与经济分车','四个阶段保持统一冷链评价，当前完整锁版为 ORDER_SPLIT',[total,main]);
 drawEvolution(s,ctx);
 note(s,'基础适配705单元相对ALNS几何宏平均−119.0165 U；不同开发阶段保留原批次身份。');
}
''')
replace_section('// 7. Split.', '// 8. Dataset selection.', '''
// 7. Split.
{
 const s=add('经济分车｜给定访问顺序上的可行连续分段图','动态规划求给定顺序内的最优分车，客户访问顺序由外层搜索提出',[total,'https://doi.org/10.1016/0305-0483(83)90033-6','https://www.sciencedirect.com/science/article/pii/S0305054815002798']);
 drawSplit(s,ctx);
 note(s,'经典Split依据：Beasley, Omega 1983；Vidal, Computers & Operations Research 2016。本项目按严格冷链路线定价，不继承普通CVRP的线性复杂度结论。');
}
''')
replace_section('// 8. Dataset selection.', '// 9. Actual spatial charts.', '''
// 8. Dataset selection.
{
 const s=add('数据流程｜固定来源与映射，分开训练和验证角色','全部使用公开原始输入的固定配送映射，并以几何分组汇总',[DIR+'/references.md',main,low]);
 drawDataFlow(s,ctx);
 note(s,refText);
}
''')
replace_section('// 10. Protocol.', '// 11. Classical reference methods.', '''
// 10. Protocol.
{
 const s=add('实验流程｜共同起点、同核限时与独立路线复算','主面板 27 例 × 3 种子 × 13 项，得到 1,053 个配对终点',[main]);
 drawProtocol(s,ctx);
 note(s,'MASKCO f0_r0，训练种子2000，1440更新。搜索33001/33002/33003。AM/POMO/DeepACO/CaR均为11400更新冷链适配权重；NDS为作者VRPTW100权重。在线60秒包含前向重构，加载单列；离线训练量各不相同。');
}
''')
replace_section('// 11. Classical reference methods.', '// 12. Neural references.', '''
// 11. Comparator architecture.
{
 const s=add('对比方法｜不同搜索机制接入同一冷链任务','七项外部参比与六项内部方法共同组成完整 13 项阵容',[DIR+'/references.md',main]);
 drawComparators(s,ctx);
 note(s,refText);
 note(s,'ALNS框架软件：Wouda & Lan, JOSS 2023。NDS-Econ是本项目适配名，正式方法为NDS。四项构造式神经参比使用epoch50/11400更新的冷链权重。');
}
''')
replace_section('// 12. Neural references.', 'const methods=', '''
// 12. Matched neural attribution.
{
 const s=add('消融设计｜排序信息分叉，其余搜索条件对齐','以配对净效益差衡量神经信息增量，DIST 与 DIST_SLOT 另作物理参照',[main,DIR+'/references.md']);
 drawPairedAblation(s,ctx);
}
''')
replace_section('// 13. Complete matrix.', '// 14-16. Each dataset comparison.', '''
// 13. Complete ranking heatmap.
{
 const s=add('主结果｜13 项方法在三来源的排名热力图','ORDER_SPLIT 三来源均进前三；丹麦同规则距离版略高',[main]);
 drawRankHeatmap(s,ctx,methods,ranks);
 note(s,JSON.stringify({methods,values,ranks}));
}
{
 const data=JSON.parse(await fs.readFile(DIR+'/build/route_case.json','utf8'));
 const s=add('路线案例｜同一 XTW 案例的两种 60 秒终点','本例净收益增加 112.36 U，车辆由 6 辆减为 5 辆；作为配对路线实例展示',[data.source_input,data.source_paired_csv,data.arms.ORDER_SPLIT.source_cell,data.arms.ORDER_SPLIT_D.source_cell]);
 drawRouteCase(s,ctx,data);chartOwners.push(P.slides.items.length);
 note(s,JSON.stringify(data));
 note(s,'本页是主验证中的一个正向案例，不用于估计总体平均效应。距离费用节省184.18444 U，品质价值减少63.28691 U，制冷费用增加8.54042 U，合计增益112.35710 U。两个终点均有已存独立审计记录。');
}
''')
replace_section('// 24. Latest work.', '// 25. Gap.', '''
// 24. Latest work.
{
 const s=add('诊断热力图｜局部改善尚未形成跨来源一致收益','11 月 20 日四项诊断均完成，下一步仍须取得完整计时开发资格',[EXT+'/results/selectprobe01/RESULTS.md',EXT+'/results/remaining_edges01/RESULTS.md',EXT+'/results/global_split01/RESULTS.md',EXT+'/results/contextprobe01/RESULTS.md']);
 drawDiagnostics(s,ctx);
 note(s,'独立复算车队数分别为1620/540/540/1620。实际20客掩码相对额外遮蔽20客变化为丹麦+2.26、XTW−0.54、GH−0.71 U。');
}
''')
replace_section('// 25. Gap.', '// 26. Research plan.', '''
// 25. Gap.
{
 const s=add('当前差距｜均值、种子稳定性与改善覆盖面','当前缺口集中于丹麦热图收益，以及低重叠 XTW 的改善几何数',[main,low,EXT+'/future_validation/comparison_design.json']);
 drawGaps(s,ctx);
}
''')
replace_section('// 26. Research plan.', '// 27. Future validation.', '''
// 26. Research plan.
{
 const s=add('后续流程｜联合改动机制、完整开发与锁版确认','先形成一个统一候选，再按完成条件进入新样本确认',[total,EXT+'/future_validation/comparison_design.json']);
 drawPlan(s,ctx);
 note(s,'计划是基于当前瓶颈的后续建议。新训练、新数值批次需另行登记预算与停止条件。当前四项诊断尚未晋级完整计时开发。');
}
''')
replace_section('// 27. Future validation.', '// 28. Limitations.', '''
// 27. Future validation.
{
 const s=add('下一批验证｜32 例输入已准入，求解仍为 0','只有统一候选完成开发并锁定后，才开启 1,248 个新终点',[EXT+'/下一次验证样本.md',EXT+'/future_validation/comparison_design.json']);
 drawFuture(s,ctx);
 note(s,'32案例/25评价组；种子56101/56102/56103，60秒每格，74880单核秒。荷比日期来自同一物流商，日期组不自动代表独立客户群，另列两国均值。每来源须超过同规则距离、DIST、DIST_SLOT，严格多数几何和至少2/3种子增量为正，且完整13法前三。');
}
''')

# Full numeric results remain available alongside the visual summary.
extra='''
// Appendix: full reported values.
{
 const s=add('附录｜完整 13 项净效益与名次','U 越高越好；同分采用并列末位，各来源内部比较',[main]);
 table(s,[['方法','丹麦补集 / U（名次）','XTW / U（名次）','GH800 / U（名次）'],...methods.map((m,i)=>[m,...values[i].map((v,k)=>v.toLocaleString('en-US',{minimumFractionDigits:2,maximumFractionDigits:2})+'（'+ranks[i][k]+'）')])],65,108,1140,490,[280,300,280,280],21,[1]);
}
'''
src=src.replace('// 30. Method references.',extra+'\n// 30. Method references.')
src=src.replace("DIR+'/build/render_v2'", "DIR+'/build/render_visual'")
src=src.replace("DIR+'/build/render_v2/'", "DIR+'/build/render_visual/'")
src=src.replace("DIR+'/build/candidate_v2.pptx'", "DIR+'/build/candidate_visual.pptx'")
src=src.replace("DIR+'/build/slide_manifest.json'", "DIR+'/build/slide_manifest_visual.json'")
(base/'build_visual_deck.mjs').write_text(src,encoding='utf-8')
print('build_visual_deck.mjs ready')
