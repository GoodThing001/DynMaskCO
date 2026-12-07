"""Write the five review documents from the completed text associations only."""
import os
for key in ('OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','MKL_NUM_THREADS','NUMEXPR_NUM_THREADS','VECLIB_MAXIMUM_THREADS'):os.environ[key]='1'
os.environ['CUDA_VISIBLE_DEVICES']='';os.environ['JAX_PLATFORMS']='cpu'
import ctypes
import datetime
import json
from pathlib import Path
import time

K=ctypes.WinDLL('kernel32',use_last_error=True)
K.GetCurrentProcess.restype=ctypes.c_void_p
K.SetProcessAffinityMask.argtypes=(ctypes.c_void_p,ctypes.c_size_t)
if not K.SetProcessAffinityMask(K.GetCurrentProcess(),1):raise ctypes.WinError(ctypes.get_last_error())
HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[4]
E=ROOT/'C-VRP_Cold-chainVehicleRoutingProblem';P=ROOT/'research/paper_preparation_20261023'
F=json.loads((HERE/'association_facts.json').read_text(encoding='utf-8'))
X=json.loads((HERE/'cross_arm_initial_witnesses.json').read_text(encoding='utf-8'))


def link(path,label=None,line=None):
    path=str(Path(path).resolve()).replace('\\','/')
    return '['+(label or Path(path).name)+']('+path+(':'+str(line) if line else '')+')'


def ev(row):
    return link(HERE/'same_source_evidence.csv',row['csv_evidence_id'],int(row['csv_evidence_id'][1:])+1)


def origin(row):
    parts=row['candidate_record'].rsplit(':',1)
    return link(parts[0],row['unit_id']+' candidate',int(parts[1]))+'；'+ev(row)


def n(value):return '未知' if value is None else f'{float(value):+.6f}'


def main():
    start=time.perf_counter()
    if F['status']!='COMPLETE_TEXT_REVIEW':raise ValueError('incomplete text review; do not issue complete finding')
    names=('README.md','identifiability.md','source_gaps.md','decision.md')
    if any((HERE/name).exists() for name in names):raise FileExistsError('review documents already exist')
    proc=F['processing'];cross={}
    for row in X['observations']:cross.setdefault(row['case'],{})[row['arm']]=row
    cross_table=[];component_table=[];source_refs=[]
    for case,arms in cross.items():
        cross_table.append('|'+ '|'.join((case,X['source_groups'][case],f"{float(arms['U']['source_U']):.6f}",
            n(arms['U']['delta_U']),n(arms['SR']['delta_U']),n(arms['ER']['delta_U']),
            ' / '.join(ev(arms[a]) for a in ('U','SR','ER'))))+'|')
        for arm in ('U','SR','ER'):
            row=arms[arm]
            component_table.append('|'+ '|'.join((case,arm,n(row['quality_gain_U']),n(row['distance_gain_U']),
                n(row['refrigeration_gain_U']),n(row['delta_U']),ev(row)))+'|')
            source_refs.append('- '+origin(row)+'；原独立offer：'+row['audit_record']+'；原源状态：'+row['source_record'])
    within=[]
    for witness in F['deterministic_unit_witnesses']:
        A,B=witness['A'],witness['B']
        if A['arm']!='U':continue
        within.append('|'+ '|'.join((A['case']+'/'+str(A['search_seed']),witness['source_group'],
            str(A['iteration'])+'/'+str(B['iteration']),f"{A['source_U']:.6f}",n(A['delta_U']),n(B['delta_U']),
            n(witness['difference_B_minus_A_U']),ev(A)+' / '+ev(B)))+'|')
    coverage=[]
    for case,counts in F['same_source_associations'].items():
        coverage.append('|'+ '|'.join((case,str(counts['same_exact_source_multi_removed_groups']),
            str(counts['multi_removed_multi_complete_route_sets']),str(counts['revisited_same_source_removed_groups'])))+'|')
    first=[]
    for joined in F['first_action_joins']:
        if joined['arm']!='B':continue
        selected=joined['first_selected']
        first.append('|'+ '|'.join((joined['context'],f"{selected['customer']} / {selected['route']} / {selected['position']}",
            n(selected['delta_U']),f"{joined['complete_endpoint_values']['net_benefit_U']:.6f}",
            '明确对接' if joined['first_action_to_actual_endpoint_unambiguous'] else '不明确',
            joined['trace_ref']))+'|')
    witness=F['pool_witness'];result=witness['result']
    pool_table=[]
    for changed in witness['changed_routes']:
        a=changed['archived_amounts'];first_seen=changed['first_seen']
        pool_table.append('|'+ '|'.join((changed['kind'],str(changed['route']),str(changed['column']),
            str(first_seen['history_index'])+'/'+str(first_seen['iteration']),f"{first_seen['elapsed_s']:.6f}",
            f"{a['net_benefit']:.6f}",f"{a['quality_loss_value']:.6f}",f"{a['distance']:.6f}",f"{a['refrigeration_cost']:.6f}",
            changed['column_ref']))+'|')
    cost_table=[]
    for label,key in (('净效益','net_benefit_U'),('品质价值损失','quality_loss_value_U'),('距离费','distance_km'),('制冷费','refrigeration_cost_U'),('车辆数','used_vehicles')):
        newkey='distance_cost_U' if key=='distance_km' else key
        a=result['B30'][key];b=result['R30'][newkey]
        cost_table.append(f'|{label}|{a:.6f}|{b:.6f}|{b-a:+.6f}|')
    b02=E/'results/static_delivery/economic_destroy_region_20261025/b02'
    R=E/'results/static_delivery/route_pool_recombination_20261026/r02'
    post=P/'bottleneck_plan/post_ER_review_20261026'
    replay=P/'bottleneck_plan/repair_reuse_replay_20261025/r03'
    head=E/'results/static_delivery/economic_action_readout_20261025/run03'
    prior_map=HERE.parent/'证据地图.md'
    refs='\n'.join(source_refs)
    ident=f'''# 归档同源机制的可识别范围

**ARCHIVAL_MECHANISM_SIGNAL**。信号限定为：在固定源工作解、固定f0_r0权重和原B修复链下，不同**已访问移除集合**确实对应不同的完整净效益及三费用结果。归档可区分这项已访问候选生成差异；不能识别一个新移除策略的收益，也不能由此选择学习器、联合动作或新训练方案。

## 同源口径

主关联键包括原实例、主条件、f0_r0/seed2000/final1440、完整有向路线及其**原路线顺序**、原U及品质/距离/制冷金额。没有仅凭U相同或相同迭代号匹配。removed按已有客户集合比较；原removed顺序另外保留。源路线集合相同但路线次序不同，另列弱关系，不进入严格同源见证。发现1个这样的路线集合组；没有将它作为修复反事实。

金额直接取b02原score和post_ER原分解。distance_km仅因冻结c_d=1U/km记为距离费；不生成路线、不重排已有解、不重新排程。关联键和每行原引用见{link(HERE/'same_source_evidence.csv')}；checkpoint原身份见{link(b02/'execution.json',line=662)}；冻结距离单价见{link(E/'configs/static_delivery/publication_model_v1.json',line=62)}。

本次关联24个wall60单元（四例×两个原种子×U/SR/ER），不把fixed32首32前缀再作为独立支持；前缀同一性直接继承{link(post/'fixed32_wall_prefix_identity.json')}。原完整候选重复率、接受率、迟到/未完成数及STOP直接引用{link(post/'机制复盘.md')}，没有重新计算这些整体指标。

## 同源、不同removed：可区分的信号

共关联993个严格源组；其中606组具有多个removed且出现不同完整有向路线集合。它们是同状态内的归档分支组，不是606个独立实例。新关联按实例列出：

|原实例|同源多removed组|其中不同完整结果组|同源同mask再访组|
|---|---:|---:|---:|
{chr(10).join(coverage)}

来源：{link(HERE/'association_facts.json')}的same_source_associations；每组原成员由CSV source_group、source_record、selection_record、candidate_record定位。比较保留原搜索1006/1007与R/RC依赖，不增加独立几何数。

### 四例共同初始源：三臂原独立审计端点

确定性选取每例首个含U的严格跨臂源组、seed1006/iteration1，三臂全部保留，不按收益择优。十二条记录均在预算内、原已接受，并各有显式audited_offer记录；原candidate行的independently_audited=false仍单列保留，审计依据来自同迭代/同路线/同金额的offer。

|实例|严格源组|同一源U|U的完整ΔU|SR的完整ΔU|ER的完整ΔU|证据行|
|---|---|---:|---:|---:|---:|---|
{chr(10).join(cross_table)}

这些结果表明同一源解下，已访问不同removed的结果并不相同，且没有一个臂在这四个源解上统一占优。rc101/rc201的SR与ER首次removed只是顺序不同、集合相同，完整结果相同，不能当成两个不同子集的证据。

对应的三费用gain（源损失减候选损失；正数有利）为：

|实例|臂|品质gain/U|距离gain/U|制冷gain/U|完整ΔU|原记录|
|---|---|---:|---:|---:|---:|---|
{chr(10).join(component_table)}

原文件逐条引用：

{refs}

原b02快照{link(b02/'source_snapshot/economic_destroy_worker.py',line=73)}记录同一repair包装与candidate保存，84—92行固定B插入索引并只替换移除接口；{link(E/'scripts/static_profit/timed_search.py',line=72)}保留同一热图—repair—严格改善链，{link(E/'scripts/static_profit/profit_search.py',line=104)}固定sorted(removed)、regret2和稳定选择。源码仅作文本阅读，没有导入。

这能把“已访问removed的完整结果差异”与“换修复算法/换接受规则”区分开。它仍包括removed改变部分输入和热图后的下游作用，不能进一步分解为移除集合、热图质量或逐步regret分别贡献多少。跨臂原时间并不相同，在线选择成本也不同，不能把表内候选ΔU当作新策略的同时间收益。

### 同一U轨迹内的非改善与改善分支

各单元采用“最早出现的合格源组、最早两个不同removed且不同完整结果”作描述性见证，不取最大收益。下表两条分支开始前工作解相同；首条未接受，工作解保留后才产生次条。

|实例/种子|源组|迭代A/B|同一源U|A完整ΔU|B完整ΔU|B−A/U|原证据|
|---|---|---|---:|---:|---:|---:|---|
{chr(10).join(within)}

这些A行仅有原在线严格评价，B行另有原独立audited_offer；不能把两侧都写成独立审计对照。原审计层级、接受、完成时间和预算资格均在CSV原样列出。更强的审计覆盖来自上一节共同初始源十二条，而不是对这些A行补做审计。

严格跨臂源组仅7个：四例初始源，以及r101/1007、rc101/1006、rc201/1006各一个SR/ER仍同源的后继组。其他已经分叉的轨迹没有强行配对。逐组文件引用见association_facts.json exact_source_cross_arm_groups。

## 同源、同removed：没有修复决策反事实

在本次同源/同mask关联中，没有发现**不同完整路线集合**。这只描述已保存的重复输入输出；不证明未访问的重建不存在更优解。b02 candidate没有十步选择日志，因而也不能从“相同终点”倒推出每一步完全相同。没有发现“固定同源同mask，只换某次修复决策并得到另一完整经济终点”的已存对照。

证据为CSV source_group+removed+candidate_record关联及association_facts.json same_source_same_mask_different_outputs（空列表）；原逐点修复语义见profit_search.py:104—127。这里只补同源关联，不重算旧重复率。

## 首次动作可以接上实际终点，但没有替代分支终点

16个旧上下文的B/R各一条十步轨迹，共32条，首次动作与实际完整终点可以无歧义连接。选定客户的首步top8与run03中**B/f0_r0**的shortlists一致，首步所选ΔU或singleton值可在原动作表定位；final与该记录最后一步after一致。关联结果见association_facts.json first_action_joins。

|原上下文|首次客户/route/position|首步插入ΔU|该B完整终点U|对应关系|原JSONL行|
|---|---|---:|---:|---|---|
{chr(10).join(first)}

这些插入ΔU是相对当时不完整解的单次增量，不能与完整工作解的ΔU相混。旧状态来自WM/dev09归档，状态与removed由{link(P/'economic_shortlist_diagnostic_20261024/plan.json')}锁定；本次B排序来自既有f0_r0缓存，依据{link(head/'outputs/P1/cache_reuse_verification.json')}和{link(head/'outputs/P1/identity_readout_checks.json')}，没有使用dev09 H_priority冒充f0_r0结果。

B/R是同一修复决策的工程等价记录，原等价结论直接继承{link(replay/'outputs/equivalence.json')}和{link(replay/'README.md')}。Q/T/S没有P2完整搜索结果，首次其他可行动作只保存了单步真值，没有“换该动作后继续九步”的完整终点。把这些未执行分支补成相同终点或0收益都没有依据。

## 唯一池域外改善见证：两条旧路线换成三条已有路线

rc101/1006的r02端点比B30高6.397512U、比原B60低22.990658U；原p07成员判定false。完整B30与p07源路线逐元组相同，p07实际返回仍与B持平且判据UNKNOWN。引用：{witness['result_ref']}；{witness['p07_context_ref']}；{witness['p07_return_ref']}。

相对B30，唯有以下五条既有路线进入/退出；其他路线未变。这里列的是已有tuple的集合差，不生成联合动作或新路线。

|角色|归档有向路线|池列|首次history/iteration|首次秒数|路线原U|品质损失|距离费|制冷费|原列出处|
|---|---|---:|---|---:|---:|---:|---:|---:|---|
{chr(10).join(pool_table)}

新组合使用[56,91]、[66]（原history30/iteration66、1.879553秒）和[80]（原history1/iteration1、0.107014秒），替代B30中的[66,56]和[91,80]。所有路线均来自该池自己的前30秒归档，未从其他池或后30秒扩充；成本直接来自列内cost_source的原独立审计行。并非证明这三条路线由同一个十客户修复同时提出。

|金额/车辆|B30原值|R30原值|R30−B30|
|---|---:|---:|---:|
{chr(10).join(cost_table)}

品质损失减少约56.7830U，被距离费增加约45.9219U和制冷费增加约4.4636U部分抵消；车辆37→38没有单独奖励。该有限见证不能证明一个廉价k-opt、非贪心回插或片段生成器能够取得它，也没有支付在线30+30预算的收益证据。r02原STOP和p07 UNKNOWN直接保留。

## 推断边界

信号仅支持“已访问移除/候选生成存在同源的经济结果异质性”。未访问子集、替代修复序列、可学习性、达到这些分支的概率与在线机会成本均未识别。四例只属于两个历史可见R/RC几何，搜索重复不增加独立实例；不做优胜显著性检验，不把已访问最高值写成新策略收益。既有整体接受率、重复率、STOP和审计结论沿原报告引用，未重算。
'''
    gaps=f'''# 原归档仍缺少什么

结论为ARCHIVAL_MECHANISM_SIGNAL，范围是已访问移除集合的条件结果差异。以下缺口仍阻止宣布因果机制或新策略优势。

|问题|原件已有内容|缺少内容及影响|定位|
|---|---|---|---|
|同源不同removed|606个严格源组有不同完整结果；四例共同初始源有显式独立offer|未访问removed没有结果；不能估计全部子集价值、密度或可学习性|same_source_evidence.csv source_group/removed；cross_arm_initial_witnesses.json|
|同源同removed不同修复|再访记录可接到完整候选；未见不同完整路线集合|b02没有实际十步修复选择日志，也没有只替换某步动作后的完整分支|{link(b02/'outputs/candidates')}；{link(b02/'source_snapshot/economic_destroy_worker.py',line=73)}|
|首次动作→终点|旧16上下文×B/R的实际32条轨迹明确对接|替代首次动作的后续九步与完整费用缺失；Q/T/S P2未启动|{link(replay/'outputs/records.jsonl')}，id=<context>_equivalence_B/R；{link(head/'RESULTS.md')}|
|旧16源金额|plan保存before_routes和removed；r03保存实际新完整结果及独立审计|本CSV不从源逐路线记录拼算源U；空白仅指本次未作该加总，不宣称所有源金额归档不存在|{link(P/'economic_shortlist_diagnostic_20261024/plan.json')} #contexts；{link(replay/'README.md')}源审计范围|
|wall60未接受候选审计|原candidate严格评价、时间与未接受标志|不能因相同路线在别处通过审计，就把本条升级为独立offer；本次不补审计|{link(b02/'outputs/independent_verification.json')} wall_nonaccepted_candidates；CSV audit_level/audit_record|
|迟到与未完成|原attempt、selection和post_ER资格字段|未完成没有完整终点；迟到候选不能视为有效60秒成绩，均不得填0|CSV completion_status/attempt_within_budget/completion_counter_qualified；{link(post/'机制复盘.md')}原口径|
|同源排序|完整有向路线及车辆顺序均保留|仅业务路线集合相同、车辆次序不同的1组不能当完全相同的修复输入；稳定平分可能受顺序影响|association_facts.json route_set_only_multiple_order_groups；{link(E/'scripts/static_profit/profit_search.py',line=100)}|
|每分支计算成本|attempt起止、选择时间原字段及完整数值资源身份|每轮前向与repair独占分时没有保存；起止在移除之后，不能凭差额分摊经济收益到某组件|CSV时间列、selection_record原selection_s；{link(post/'机制复盘.md')}“在线成本”|
|池外见证动作|[66,56]、[91,80]与三条替代路线及费用来源明确|没有生成这次组合的独立在线动作/取得概率/同时间控制；不是新k-opt策略的收益证明|r02 rc101/1006 pool_result/decoded_endpoint；identifiability.md池见证节|
|域最优与强界|p07原返回及r02原返回、金额和成员判定|有效认证界均null；没有找到其他改善不等于局部最优|{link(E/'results/static_delivery/fixed_skeleton_gap_20261026/p07_5090/RESULTS.md')}；{link(R/'RESULTS.md')}|
|跨几何与公平比较|四例、两种子、同f0_r0；R/RC几何身份|不是未见空间泛化；不能把repeat03/run10或本离线池结果拼成新排名|{link(HERE.parent/'证据地图.md')}共同推断限制|

本次没有给这些空项补标签、补反事实或重算审计。CSV缺失为空，association_facts.json相应字段为null/空列表；它们不是零收益、不可行或方法无效的数值结论。未将观察相关性写成因果效应，没有修改历史材料。
'''
    decision=f'''# 归档同源机制补证决定

**ARCHIVAL_MECHANISM_SIGNAL**

该决定仅针对一个有界命题：固定f0_r0和原B修复链下，已有归档保存了同一源工作解、不同已访问removed及不同完整经济结果，能定位移除/候选生成层面的条件机会。不是新机制已有效，也没有选定学习移除、序列修复或联合动作的实现方案。

## 直接见证

四例共同初始源、seed1006/iteration1的U/SR/ER十二条记录全部在预算内且有原独立audited_offer。各原源路线、条件与权重相同，removed不同的分支费用和完整ΔU不同。候选均已经接受，因此不能把这些候选之间的差距归因为接受规则漏收。

|实例|同源U完整ΔU|同源SR完整ΔU|同源ER完整ΔU|证据|
|---|---:|---:|---:|---|
{chr(10).join('|'+ '|'.join((case,n(arms['U']['delta_U']),n(arms['SR']['delta_U']),n(arms['ER']['delta_U']),' / '.join(ev(arms[a]) for a in ('U','SR','ER'))))+'|' for case,arms in cross.items())}

表中r101的ER候选较好而其余三例U候选较好，原ER总体STOP仍保持，不把这组见证改写为某旧臂有效。三费用和原行号详见identifiability.md与same_source_evidence.csv，全部十二条原来源也列于cross_arm_initial_witnesses.json。

## 覆盖与未识别部分

新增同源关联包含993个严格源组，606组有多removed、多完整结果；只有7组跨U/SR/ER仍同源。种子1006/1007和重复候选不是独立实例。旧16动作的32条实际轨迹可连接首次动作与实际终点，但没有替代动作的完整终点；同源同mask再访也没有提供不同修复结果。因此信号落在**固定重建器下已访问移除选择的结果异质性**，不能单独归因为修复序列、表示能力或接受策略。

rc101/1006的池域外见证只补充“两个旧路线由三个前30秒已有路线替代”的具体来源，改善B30 6.397512U仍低于B60 22.990658U；不构成新动作的准入。p07 UNKNOWN与r02 STOP_FIXED_30S_ROUTE_POOL_RULE原样保留。[原r02]({str((R/'RESULTS.md').resolve()).replace(chr(92),'/')})。

## 决定的行动边界

完成本次补证并停止。没有提出或启用数值矩阵、策略、训练、标签或预算；发现的信号仅供研究负责人重新判断，不能直接变成新策略收益主张。未访问子集价值、状态条件可学习性、稳定覆盖和严格同时间成本仍缺证据，见source_gaps.md。

METHOD_FINAL、12终点、16/5/4/4、冻结对比方法和全部旧STOP保持；validation/正式测试关闭，监控PAUSED，无远端连接、依赖安装、源码修改、提交或推送。
'''
    readme=f'''# 归档同源机制补证

**ARCHIVAL_MECHANISM_SIGNAL：原归档能够区分固定B重建器下，不同已访问移除集合的完整经济结果；尚不能识别新的修复序列效果或新策略的同时间收益。**

## 交付

|文件|用途|
|---|---|
|{link(HERE/'same_source_evidence.csv')}|46,677条关联行，含b02原分支、旧16首次动作对接和池见证路线出处；缺失为空|
|{link(HERE/'identifiability.md')}|严格同源定义、具体见证、三费用、修复反事实与域外见证边界|
|{link(HERE/'source_gaps.md')}|原归档未提供或本次未推算的字段与反事实|
|{link(HERE/'decision.md')}|一次性决定及停止边界|
|{link(HERE/'association_facts.json')}|文本处理计数、原文件清单、原记录ID及阶段成本|
|{link(HERE/'cross_arm_initial_witnesses.json')}|四例首源seed1006/iteration1的十二条已审计分支，三臂全部保留|

source_group=Sxxxxx只是本次文本关联的顺序号，不是新权重身份、哈希或评价真值。csv_evidence_id可直接定位CSV数据行（E000001位于第2行），每行另有原文件行号或JSON记录ID。CSV的source/candidate U和三费用来自原记录；POOL_WITNESS行的金额属于该条原路线而非完整解，由relation区分。

## 覆盖

仅fold0/train的r101/r201/rc101/rc201、冻结主条件。b02/r02/p07沿1006/1007；旧16上下文沿1000/1001、t10/t50。b02固定f0_r0/seed2000/final1440；旧16状态来自WM/dev09，关联的B排序明确使用原f0_r0缓存身份记录，不把dev09 H_priority混入。

本次只补同源关系：993个严格源组，606组具有多removed及不同完整结果，7组跨臂仍同源；旧16×B/R的32条实际完整轨迹可连接首次动作，但不是32个独立反事实。没有重算整体重复率、接受率、STOP或审计；fixed32相同前缀直接引用原证明，不重复计入。原阶段状态和审计层级参见identifiability.md的原件链接。

## 本轮实际文本处理成本

标准库脚本绑定本地CPU0、单线程，CUDA_VISIBLE_DEVICES为空、JAX_PLATFORMS=cpu；没有导入项目模块、评价器、JAX、Torch或第三方库。主关联读取/解析{proc['reading_s']:.6f}秒，关联（不含已计读取）{proc['association_exclusive_reading_s']:.6f}秒，CSV与事实导出{proc['export_s']:.6f}秒，主脚本墙钟{proc['script_wall_s']:.6f}秒。阶段定义为程序内text I/O/JSON解析、关联及导出，不是模型推理或算法性能测量。

主脚本峰值工作集{proc['peak_working_set_bytes']/1024**2:.3f}MiB，低于2GiB；导出CSV约64.86MiB。最终输出及文档阶段成本见processing_completion.json；上限仍100MiB/1200秒，没有延长或重试主关联。复核程序只回读本次新事实文件及小量文本见证，没有重新运行旧summarize/replay/audit/prepare/transport。

新增权重读取、模型前向、拟合/训练、路线评价/审计、求解、repair回放、搜索、标签采集和远端连接均0。路线仅转为已存tuple/集合做相等或差集比较，没有生成新路线或排程。完整指令材料的阅读范围记录在association_facts.json processing.source_files；辅助源码仅文本读取。

## 原件与状态

历史文件、METHOD_FINAL、12终点、16/5/4/4、冻结对比方法及全部旧STOP不变。没有新增ACTIVE策略或数值预算，正式测试关闭、监控PAUSED，无提交推送。补证交付后停止，不自动进入实现、采集、训练、回放或搜索。
'''
    for name,text in (('identifiability.md',ident),('source_gaps.md',gaps),('decision.md',decision),('README.md',readme)):
        (HERE/name).write_text(text,encoding='utf-8')
    total_bytes=sum(p.stat().st_size for p in HERE.iterdir() if p.is_file())
    if total_bytes>100*1024**2:raise RuntimeError('text export exceeds100MiB')
    record=dict(status='COMPLETE_TEXT_REVIEW',decision=F['decision'],read_s=proc['reading_s'],
        association_s=proc['association_exclusive_reading_s'],initial_export_s=proc['export_s'],
        document_export_s=time.perf_counter()-start,main_script_wall_s=proc['script_wall_s'],
        output_bytes=total_bytes,output_limit_bytes=100*1024**2,peak_main_working_set_bytes=proc['peak_working_set_bytes'],
        working_set_limit_bytes=2*1024**3,wall_limit_s=1200,CPU_affinity_mask=1,numeric_threads=1,GPU=False,
        import_policy='standard library only; no project/module/oracle import',
        main_text_association_executions=1,forwards=0,training_updates=0,route_evaluations=0,solvers=0,remote_connections=0,
        completed_utc=datetime.datetime.now(datetime.timezone.utc).isoformat())
    (HERE/'processing_completion.json').write_text(json.dumps(record,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps(record,ensure_ascii=False))


if __name__=='__main__':main()
