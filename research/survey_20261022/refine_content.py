import json
from pathlib import Path
B=Path(__file__).parent
p=B/'report_content.json';chapters=json.loads(p.read_text(encoding='utf-8'))
for c in chapters:
    if c['title'].startswith('四 '):
        idx=next(i for i,b in enumerate(c['blocks']) if b.get('sub')=='路线评价复用仍有进一步空间')+1
        c['blocks'].insert(idx,{'p':'既有dev08固定工作量剖析已经把逐算子前向与重建优化过一次：最高精度下，前向均值从541.93 ms降到整段编译4.67 ms，批量候选修复均值54.31 ms，全部阶段65.69 ms。该记录提示优化后修复比前向更值得关注；它限于当时检查点、初解、三个train实例及共享服务器，不能当作当前所有搜索状态的比例。编译和向量化已经属于现有实现，不再列作待发明的改进。[E13]'})
    if c['title'].startswith('五 '):
        c['blocks'].insert(0,{'p':'神经部分已有正面机制证据。dev11同状态、相同440个精确位置评价的固定工作量比较中，训练热图相对打乱、未训练和均匀top8分别平均高609.55、254.96和705.87 U，均4/4验证实例为正。全位置单次重建比训练top8高78.25 U，但耗时0.08630秒对0.03871秒，10秒结果则低68.08 U。这表明当前排序确有作用，后续研究应超过已有质量与计算成本取舍，而非从神经贡献为零出发。上述数字仅对应该单几何诊断，不是全47例的普遍上界。[E14]'})
        c['blocks'].insert(1,{'p':'项目此前已对228份教师做过整体同目标ALNS升级，228/228改善，平均+5232.72 U；dev09/dev10学生开发比较中，基础版平均−25.54 U、方向版+139.53 U。共享资源及搜索计时也有影响，因此不能作严格教师因果估计。后续四份标签替换又作了更严格的配对检验并STOP。整体教师升级、局部替换及多分布策略蒸馏具有不同实验身份，报告不将前两者重新包装为新工作。[E13 E14]'})
    if c['title'].startswith('七 '):
        for b in c['blocks']:
            if '完整教师质量升级和策略蒸馏是不同假设' in b.get('p',''):
                b['p']=b['p'].replace('多分布蒸馏、完整教师质量升级和策略蒸馏是不同假设。','此前228份整体教师升级也已完成；多分布策略蒸馏、教师动作价值监督与这些既有标签实验仍是不同机制。')
    if c['title'].startswith('五 '):
        for b in c['blocks']:
            b['p']=b.get('p','').replace('当前任务仅调研和文档交付，没有启动任何新训练、修复搜索、验证或正式测试。','') if 'p' in b else b.get('p')
            if b.get('p') is None:b.pop('p',None)
p.write_text(json.dumps(chapters,ensure_ascii=False,indent=2),encoding='utf-8')
ev=json.loads((B/'project_evidence.json').read_text(encoding='utf-8'))
ev.extend([
 {'id':'E13','title':'已完成的效率优化与整体教师升级','paths':['C-VRP_Cold-chainVehicleRoutingProblem/docs/static_delivery_research_20261021/耗时与教师改进.md','C-VRP_Cold-chainVehicleRoutingProblem/docs/static_delivery_research_20261021/dev09_dev10完整结果.md'],'use':'既有编译和向量化提速 228份教师升级与学生差异'},
 {'id':'E14','title':'神经贡献和续训诊断','paths':['C-VRP_Cold-chainVehicleRoutingProblem/docs/static_delivery_research_20261021/算法诊断与续训结果_v1.md'],'use':'同候选数正贡献 全位置取舍 2880步续训负结果'}
])
(B/'project_evidence.json').write_text(json.dumps(ev,ensure_ascii=False,indent=2),encoding='utf-8')
print('Content and 14 evidence groups saved')
