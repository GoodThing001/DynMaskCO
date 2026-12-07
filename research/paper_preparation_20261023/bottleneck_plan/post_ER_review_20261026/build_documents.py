"""Build the read-only narrative from archived review tables; standard library only."""
import csv,json,math
from pathlib import Path
O=Path(__file__).resolve().parent;R=O.parents[3];E=R/'C-VRP_Cold-chainVehicleRoutingProblem';B=E/'results/static_delivery/economic_destroy_region_20261025/b02'
def read(p):return json.loads(p.read_text(encoding='utf-8'))
def csvread(p):return list(csv.DictReader(p.open(encoding='utf-8-sig')))
def save(n,x):
 with (O/n).open('x',encoding='utf-8') as f:json.dump(x,f,ensure_ascii=False,indent=2,allow_nan=False)
def write(n,x):
 with (O/n).open('x',encoding='utf-8') as f:f.write(x)
def link(p,label=None):return '['+(label or Path(p).name)+']('+Path(p).resolve().as_posix()+')'
def pct(x):return f'{100*x:.3f}%'
x=read(O/'summary.json');base=read(B/'analysis_summary.json')
mac={(v['regime'],v['arm']):v for v in x['macro']}
stage={(v['regime'],v['arm'],v['grouping'],v['bin']):v for v in x['stage_macro']}
cost={(v['regime'],v['arm']):v for v in base['costs']}
rows=csvread(O/'reconstruction_details.csv');q=[r for r in rows if r['completion_counter_qualified']=='True'];mask=csvread(O/'mask_support48.csv')
assert not any((r['numeric_positive']=='True')!=(r['accepted']=='True') for r in q)
evidence=[
 ('F01','ER按原门槛STOP','已有证据','fixed32 ER−U −310.356437 U；wall60 −241.095747 U',B/'RESULTS.md','四个已见train实例，不能泛化'),
 ('F02','逐轮源工作解可复原','已有证据','47386完整候选、47385计入原预算；分解误差≤1.82e-12',O/'reconstruction_details.csv','只重算归档金额差，不重新评价路线'),
 ('F03','未完成可行性未知','未知','21轮无完整候选，另1条完整候选迟到',O/'unknowns48.csv','未完成不能记为不可行'),
 ('F04','预算内正ΔU提案全部接受','已有证据','正差与实际接受逐条一致，差异0',O/'reconstruction_details.csv','不恢复WM，不证明所有劣解接受策略无效'),
 ('F05','fixed32与wall60首32是相同轨迹','已有证据','768对路线、金额和移除集合完全相同',O/'fixed32_wall_prefix_identity.json','不能当成两份独立支持'),
 ('F06','SR/ER更集中','已有证据','wall60平均涉及原路线U9.214/SR5.672/ER5.663',O/'macro_metrics6.csv','来源状态、时间和集合支持共同混杂'),
 ('F07','相关集合支持至多100种','源码事实','100个锚点确定最近9；实测每单元60—97种',E/'scripts/static_profit/economic_destroy_selection.py','支持集大小不量化其因果效应'),
 ('F08','后期反复处理已知源状态与移除集','已有证据','30—60秒SR/ER无改善接受，重复比例约99.94%/99.45%',O/'stage_macro_metrics.csv','不据此给STOP_ER追加缓存或门控'),
 ('F09','U输入集合新但输出仍重复','已有证据','U同源/同移除集重复0%，完整候选重复约79.98%',O/'macro_metrics6.csv','不证明存在更优联合修复'),
 ('F10','纯加速不足以解释fixed32差距','已有证据','固定32次ER已低于U310.36 U',B/'RESULTS.md','等完整次数不是等候选或等工作状态'),
 ('F11','高当前损失不等于可修复收益','解释假设','g_i只分配当前损失，没有删除ΔU或联合改进界',E/'scripts/static_profit/economic_destroy_selection.py','不能推广为所有经济信号无效'),
 ('F12','固定骨架存在联合改进空间','待验证假设',None,O/'后续方案_DRAFT.md','没有对应局部上界，不能直接选新算法'),
]
ev=[dict(id=a,claim=b,kind=c,value=d,source=str(e.resolve()),limitation=f) for a,b,c,d,e,f in evidence]
with (O/'证据表.csv').open('x',encoding='utf-8-sig',newline='') as f:
 w=csv.DictWriter(f,fieldnames=list(ev[0]));w.writeheader();w.writerows(ev)
save('evidence.json',ev)
lines=['# 经济相关移除b02：只读机制复盘','',
'ER保持STOP。归档支持：相关区域处理更集中、重复支持较小、改善机会较少；接受规则没有挡住本批预算内正收益提案。在线选择开销存在，但不能单独解释fixed32差距。轨迹没有固定骨架最优界，尚不足以选定新的改进主模型。','',
'## 范围与口径','',
'只读'+link(B/'RESULTS.md','b02报告')+'、CSV、selection_records、完整候选和incumbent。原调研及STOP原件保留。新增权重读取、前向、训练、路线评价、搜索和标签采集均0。','',
'48单元包含47,386条完整候选，其中47,385条计入原预算内完整重建数，1条迟到；21轮无完整候选记录。每轮以开始前最后一个实际接受的incumbent为工作解基准；只有实际接受才更新源状态。不是相对初解或最终解统一作差。','',
'分项gain定义为损失减少，满足ΔU=品质gain+距离gain+制冷gain；保存金额的最大恒等式误差1.82e-12 U。来源行号、源incumbent编号、时间及资格均保存在reconstruction_details.csv。这里只复原归档，不重新调用评价器。','',
'单元内先计算指标，再平均实例内两个搜索种子，最后四实例等权。中位数是单元中位数的宏平均；接受幅度是各单元已接受增量均值的宏平均，不是所有接受事件的总条件均值。47,386条提案不是独立样本；分组为事后描述，不是新的预注册或成功标准。','',
'## 提案质量','',
'|制度|臂|预算内完整数|平均ΔU|中位数宏均值|品质gain|距离gain|制冷gain|正差比例|零差比例|负差比例|',
'|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|']
for regime in ('fixed32','wall60'):
 for a in ('U','SR','ER'):
  v=mac[regime,a]
  lines.append(f"|{regime}|{a}|{v['n']}|{v['mean_delta_U']:.4f}|{v['median_delta_U']:.4f}|{v['mean_quality_gain_U']:.4f}|{v['mean_distance_gain_U']:.4f}|{v['mean_refrigeration_gain_U']:.4f}|{pct(v['positive_rate'])}|{pct(v['zero_rate'])}|{pct(v['negative_rate'])}|")
lines += ['',
'fixed32下ER平均单次提案ΔU低于U，品质gain也较低。wall60全程平均提案ΔU均负，是从已改善的工作解继续发起、并拒绝多数不改善重建的结果，不表示工作解发生劣化。','',
'已记录完整候选均通过原评价器硬约束检查，条件可行率47,386/47,386。21轮未完成不能标不可行；精评位置的可行比例未记录。fixed32完整候选和有效incumbent属于b02既有独立审计集合；wall60未接受候选只沿用原评价记录，本轮未新增独立审计。','',
'## 接受行为与改善幅度','',
'|制度|臂|改善接受数|宏平均接受率|总接受数/总完整数|已接受增量均值宏平均/U|每单元接受增量总和宏平均/U|',
'|---|---|---:|---:|---:|---:|---:|']
for regime in ('fixed32','wall60'):
 for a in ('U','SR','ER'):
  v=mac[regime,a];c=cost[regime,a]
  lines.append(f"|{regime}|{a}|{c['accepted_improvements']}|{pct(v['acceptance_rate'])}|{pct(c['acceptance_rate'])}|{v['accepted_gain_mean_U']:.4f}|{v['accepted_gain_total_U']:.4f}|")
lines += ['',
'预算内正差提案与实际接受逐条一致，没有正收益提案被严格改善拒绝。ER被接受时改善往往较大，但次数较少，累计改善仍低于U。wall60平均累计改善U=7562.9853、ER=7321.8895，相差241.0957 U，与共同初解下终点差一致。不恢复WM或SA，也不把本观察推广为所有劣解接受策略无效。','',
'宏平均接受率与原报告的总数比略不同，因为各wall60单元完成数不同；两种口径并列保留。','',
'## 重建序号与时间阶段','',
'|wall60重建段|U平均ΔU/接受率|SR平均ΔU/接受率|ER平均ΔU/接受率|','|---|---:|---:|---:|']
for name in ('01-08','09-16','17-32','033-128','129-512','513+'):
 v=[stage['wall60',a,'sequence_bin',name] for a in ('U','SR','ER')]
 lines.append('|'+name+'|'+'|'.join(f"{t['mean_delta_U']:.3f}/{pct(t['acceptance_rate'])}" for t in v)+'|')
lines += ['', '|wall60时间段（移除后轮次开始）|U平均ΔU/接受率|SR平均ΔU/接受率|ER平均ΔU/接受率|','|---|---:|---:|---:|']
for name in ('[0,1)','[1,10)','[10,30)','[30,60)'):
 v=[stage['wall60',a,'time_bin',name] for a in ('U','SR','ER')]
 lines.append('|'+name+'|'+'|'.join(f"{t['mean_delta_U']:.3f}/{pct(t['acceptance_rate'])}" for t in v)+'|')
lines += ['',
'30—60秒，U的8051条预算内完整提案仍有13次改善接受，SR的7862条与ER的7722条均无接受。时间以attempt.started_s为准，该字段在移除后记录；选择、候选输出前、轮次结束和接受时间另存。','',
'逐件比较发现：fixed32与wall60首32，24对单元×32条共768对候选路线、金额和移除集合完全相同。不能把这两个前缀作为两份独立支持。wall60额外后期行为单独保留。','',
'## 原路线覆盖与集中度','',
'令k_r为当前原路线r中移除的客户数，HHI=Σ(k_r/10)²。原路线、客户归属和有向顺序均来自已存工作解；没有读取新坐标或计算路线。','',
'|wall60臂|涉及路线数|HHI|单元内HHI—ΔU相关宏均值|路线数—ΔU相关宏均值|不同移除集合/单元|',
'|---|---:|---:|---:|---:|---:|']
for a in ('U','SR','ER'):
 v=mac['wall60',a];m=[int(t['distinct_removed_sets']) for t in mask if (t['regime'],t['arm'])==('wall60',a)]
 lines.append(f"|{a}|{v['mean_affected_routes']:.4f}|{v['mean_HHI']:.4f}|{v['corr_HHI_delta']:.4f}|{v['corr_routes_delta']:.4f}|{sum(m)/len(m):.3f}|")
lines += ['',
'SR/ER覆盖约5.7条原路线，U约9.2条；SR/ER内集中程度与较差ΔU呈负相关。分到10—30秒，HHI—ΔU相关宏均值U=-0.1189、SR=-0.4280、ER=-0.2946，仍不能解释成因果效应。U没有1—3路线组，ER该组只涉及1个实例；分组缺失不填0，不跨不重叠组比较。细分支持数见stage_unit_metrics.csv。','',
'## 输入支持集与完整提案重复','',
'|wall60臂|重复同源/同移除比例|重复完整候选比例|返回当前完整解比例|30—60秒重复同源/同移除比例|','|---|---:|---:|---:|---:|']
for a in ('U','SR','ER'):
 v=mac['wall60',a];t=stage['wall60',a,'time_bin','[30,60)']
 lines.append(f"|{a}|{pct(v['repeated_source_mask_rate'])}|{pct(v['duplicate_candidate_rate'])}|{pct(v['source_equal_rate'])}|{pct(t['repeated_source_mask_rate'])}|")
lines += ['',
'SR/ER的100个锚点各决定一个最近9集合，因而各至多100种移除集合；实测60—97种/单元，均值78.5。经济权重改变采样概率，不扩大这个静态支持集。这是源码结构事实，不等于证明终点差全由支持集导致。','',
'SR有13,097条、ER有12,931条预算内提案重复了同一源状态和移除集合，这些重复提案无正收益或接受。去重后的条件接受率更高，但不能以事后删除重复提案的统计替换原48项门槛或改判ER有效。','',
'U没有重复移除集合，但约80%完整候选重复、约51.3%直接返回当前完整路线集合。重复输出不等于重复输入，也不能据此提前跳过未知修复；更不能证明存在更优联合重建。这里只保留该诊断缺口。','',
'## 在线成本与最终业务分解','',
'|wall60臂（8单元合计）|选择本体/s|前向同步/s|repair包含耗时/s|完整重建|改善接受|','|---|---:|---:|---:|---:|---:|']
for a in ('U','SR','ER'):
 c=cost['wall60',a];lines.append(f"|{a}|{c['selection_s']:.4f}|{c['forward_sync_s']:.4f}|{c['repair_s']:.4f}|{c['complete_reconstructions']}|{c['accepted_improvements']}|")
lines += ['',
'ER选择31.1092秒，U1.4421秒；ER/U完整重建比0.9204。缓存命中、miss、初始化直接调用和独立审计沿用b02 costs6.csv与phase_costs.csv；请求数不等于底层计算数，包含计时不能逐列相加。每条提案的前向/repair分段成本未记录，保持未知。','',
'CPU耗时不直接从业务U扣费，而是消耗搜索机会。fixed32下ER已落后U，故单纯省选择耗时不是本批差距的充分解释。终点ER相对U：品质损失+299.9248 U，距离费−50.4394 U，制冷费−8.3897 U。这是最终解分解，不与单轮ΔU分解混用，也不线性外推省几秒能增加多少U。','',
'## 判断与未知','',
'已有证据：ER原门槛未过；区域更集中且后期重复多；预算内正差全部接受；固定次数已落后。解释假设：有限支持、集中度、确定性短名单或贪心组合导致损失。未知：逐位置可行密度、每轮网络/repair分段成本、最优固定骨架收益及其他训练根的行为。','',
'三臂工作解随接受而分化；集中度与状态、时间、移除支持及实例相关。分组和相关系数不能作为同源反事实。少量分组没有共同支持，重复提案也不是新独立样本。没有重新审计全部wall60未接受候选。','',
'现有轨迹不足以选定新的在线主模型。唯一保留的诊断假设和P0准备草案见'+link(O/'后续方案_DRAFT.md')+'；原调研六方向核对见'+link(O/'原方向核对.md')+'。不提出b03或新性能矩阵申请。','',
'METHOD_FINAL、12终点、16/5/4/4、冻结对比方法与全部STOP保持。正式测试关闭、监控PAUSED，无提交推送。']
write('机制复盘.md','\n'.join(lines)+'\n')
statuses=[
('一：训练执行与固定配方','分阶段编译/训练工程和repeat03重复评估已完成','不因本复盘重启旧失败或改训练配方','fixed_adapt_repeat03_20261022/RESULTS.md'),
('二：经济插入排序','E阶段B、C/N/A及冻结Q/K头已研究且对应配方STOP','当前晚期U状态的联合修复最优差距未知；不复活E/C/QK','economic_action_readout_20261025/run03/RESULTS.md'),
('三：精确增量评价','GVNS N1复用有工程收益但仍落后；B repair复用未提速且STOP','新的严格子序列摘要未验证；缓存请求多不能证明昂贵oracle主导','gvns_reuse_search_20261022/RESULTS.md'),
('四：区域与预算','ER/SR相关区域原48项已验证，ER STOP；m1外层ALNS另有STOP','修复困难/不确定性区域及动态候选预算未验证；b02无评分间隔/位置可行密度','economic_destroy_region_20261025/b02/RESULTS.md'),
('五：固定骨架精确修复','top8精评单个插入，regret2没有联合最优证书','未见当前八个晚期U状态的局部上界；唯一保留的诊断缺口','economic_destroy_region_20261025/b02/outputs/independent_verification.json'),
('六：监督改造','教师/掩码诊断、四标签、偏好采集、动作Q/K各有局部结果','损失占比不等于梯度贡献；b02不足以选择新训练目标','training_signal_20261022/RESULTS.md')]
s=['# 原调研方向核对','',link(R/'research/survey_20261022/report_content.json','原调研第七节')+'为本表来源；未验证不等于值得立即运行。','','|方向|已有证据覆盖|尚未回答/处理|档案|','|---|---|---|---|']
for a,b,c,path in statuses:s.append('|'+a+'|'+b+'|'+c+'|'+link(E/'results/static_delivery'/path)+'|')
s += ['', '其他STOP原件：'+ '、'.join(link(E/'results/static_delivery'/p) for p in ('wm_mechanism_20261021/RESULTS.md','alns_mechanism_20261021/RESULTS.md','teacher4_pair_20261022/RESULTS.md','heatmap_refresh_20261022/RESULTS.md','profit_preference_collection_20261022/RESULTS.md','action_utility_calibration_20261024/t3_vectorized_v2_01/RESULTS.md'))+'。各批成绩不拼成统一排名。','',
'四标签替换60秒−13.887784U只否定该局部配方，不能推出全部教师升级无效。偏好采集是STOP_COLLECTION_V1，训练是NOT_TRAINED，不是偏好训练失败。冻结Q/K run03在P1未准入，不能引用不存在的64项搜索结果。','',
'方向四的修复困难、不确定性和边际删除收益并未由当前损失g_i代替；但“未验证”不能作为给ER追加比例、门控或新距离的理由。动态topk缺少分值间隔及未选位置真值，不能由总体负差直接选定。','',
'方向五问同一骨架是否存在更好联合重建，与保持B离散决策的repair加速不同。阶段A单位置真值、m1热图探针和完整解偏好池都不是当前晚期U上下文的联合上界。','',
'现有证据不足以选定新在线算法；只建议保留方向五的数学与可识别性准备，不恢复STOP，不直接提出数值矩阵。']
write('原方向核对.md','\n'.join(s)+'\n')
contexts=read(O/'archived_contexts8_DRAFT.json')['contexts']
hyp=dict(id='FIXED_SKELETON_GAP_IDENTIFIABILITY_DRAFT_20261026',status='DRAFT_PENDING_APPROVAL',execution_authorized=False,budget_registered=False,
 hypothesis='在锁定八条晚期U归档上下文中，相同十客户和可见骨架内仍存在>1U的联合可行改进，至少涉及3/4实例、每个实例至少一条上下文',
 selected_online_method=None,next_request='仅P0数学定义、等价性证明要求与测试设计准备，不含真实数值求解',
 contexts='archived_contexts8_DRAFT.json',context_count=8,P0_numeric_calls=dict(weight_loads=0,forwards=0,training_updates=0,route_evaluations=0,searches=0,labels=0),
 P1_status='NOT_REQUESTED_NOT_AUTHORIZED',numerical_budget=None,
 future_falsification_DRAFT=dict(gap_U=1,cases=3,active=False,
  support='至少3/4实例各有一份经独立审计、同源B之上>1U的联合可行解，只支持局部缺口存在',
  refute='至少2/4实例的两归档上下文都有有效上界≤B+1U，则不支持3/4实例缺口假设',
  unknown='模型未等价、界无效或超时界差跨阈值时未知，不把未找到解当作局部最优'),
 base_budget=[16,5,4,4],validation_added=0,monitor='PAUSED')
save('后续方案_DRAFT.json',hyp)
s=['# 后续方案草案：固定骨架局部差距的可识别性准备','',
'状态：**DRAFT_PENDING_APPROVAL**。未选择新在线主模型，未登记预算，不申请b03；用户另行批准前不开展P0实现或数值工作。','',
'## 唯一待证伪假设','',hyp['hypothesis']+'。','',
'这是假设，不是b02事实。U没有重复移除集合，仍有约80%重复完整候选及约51.3%返回当前解。原因可能是组合顺序、短名单，或该局部邻域已足够好；没有上界就不能区分。当前证据足以识别一个应澄清的缺口，不足以决定采用精确修复、分支、拓宽topk或新训练。','',
'## 与STOP的区别','',
'不为ER/SR增加缓存、门控、随机比例或新距离，不事后提升SR为主方法；不恢复repair内部复用、线性校准、Q/K、WM或刷新。只准备固定上下文的局部子问题与界的定义，在线基础B不改变。','',
'## 八条旧上下文','',
'每实例×种子1006/1007，从U/wall60按时间顺序选第一条attempt.started_s≥30、完整且计入原预算、返回同一有向路线集合的记录。source_routes、removed、原B金额及原件行号保存在archived_contexts8_DRAFT.json；未生成客户、标签或新路线。这是有目的的停滞诊断，不能作为一般性能抽样。','',
'|实例/种子|重建序号|源incumbent序号|','|---|---:|---:|']
for c in contexts:s.append(f"|{c['case']}/{c['seed']}|{c['reconstruction_iteration']}|{c['source_incumbent_iteration']}|")
s += ['', '## 待审批P0任务','',
'1. 形式化每条非空可见路线的固定客户顺序和对应车辆；十个原移除客户可重新分配/插入，允许仅由移除客户构成的新路线。仍评价完整原100客户，不另造小实例。',
'2. 写出原连续时间、规范最晚可行出库、等待、品质、容量、回仓与总净效益的等价子问题。不得取整旅行时间、增加车辆优先或罚金。',
'3. 证明原B候选属于该局部可行域；定义已知可行值、有效上界、界差和超时状态，只称固定骨架局部界，不称原问题BKS。',
'4. 准备数学/接口检查设计和求解器身份；不启动真实求解器、模型、评价器或标签采集。数学身份明确后，才可另行提交数值诊断的时间、调用和审计预算。','',
'## 将来证伪方式，未启用','',
'草案将>1U和至少3/4实例作为局部缺口的拟议筛查尺度，不是改写旧门槛。将来若至少三个实例各有一份独立审计可行解高于同源B超过1U，只支持存在局部联合改进空间，不支持同时间算法优势。','',
'若至少两个实例的两份旧上下文都有可靠上界≤B+1U，则该3/4实例缺口假设不成立。模型未等价、界无效或超时上下界跨阈值时保持未知；未找到解不等于局部最优。','',
'现有轨迹不足以指定新在线处理，本次不提交P1真实矩阵或路线请求、求解秒数预算；numerical_budget=null。基础16/5/4/4不是可自动使用的余量。P0准备待审批，P1/P2未申请未授权。','',
'METHOD_FINAL、12终点、全部旧STOP及冻结对比方法不变；新增训练、前向、评价、搜索、标签、validation均0。正式测试关闭、监控PAUSED，无提交推送。']
write('后续方案_DRAFT.md','\n'.join(s)+'\n')
readme=['# post_ER_review_20261026','', '只读机制复盘完成；未启动b03或任何数值实验，ER维持STOP。','',
'- '+link(O/'机制复盘.md','机制复盘'),'- '+link(O/'证据表.csv','证据表')+' / '+link(O/'evidence.json','JSON证据'),
'- '+link(O/'原方向核对.md','原调研方向及STOP覆盖'),'- '+link(O/'后续方案_DRAFT.md','唯一假设与待审批P0草案'),'- '+link(O/'summary.json','全量汇总'),'',
'|数据文件|内容|','|---|---|',
'|reconstruction_details.csv|47,386条完整候选的同工作解差额、接受、集中度、时间及来源|',
'|unit_metrics48.csv / per_case_metrics24.csv / macro_metrics6.csv|逐单元、逐实例、四实例等权|',
'|stage_unit_metrics.csv / stage_macro_metrics.csv|重建序号、时间、路线数、HHI分组及支持数|',
'|stage_within_unit_associations.csv / association_macro_by_time.csv|按时间的单元内关联，不是因果效应|',
'|novelty_unit_metrics.csv / novelty_macro_metrics12.csv|同源同移除集首次/重复提案的辅助描述|',
'|mask_support48.csv|不同移除集合和锚点数|',
'|unknowns48.csv|21轮未完成、1条迟到和字段缺失|',
'|fixed32_wall_prefix_identity.json|768对首32候选相同，不是独立重复|',
'|archived_contexts8_DRAFT.json|八条旧U停滞上下文，仅摘录未评价|','',
'分析入口review_archive.py、supplement_archive.py和build_documents.py只导入标准库并读取归档，采用独立写出、不覆盖。复查表格和来源指针，无需求解器或网络。association_macro_by_time.csv为读取相关表后的直接描述汇总。','',
'只读结果不足以选定新在线算法。唯一待证伪假设及P0数学准备仍待批准，未提交数值矩阵；预算16/5/4/4、METHOD_FINAL、12终点、全部STOP与监控PAUSED保持。']
write('README.md','\n'.join(readme)+'\n')
save('review_completion.json',dict(status='COMPLETE_READONLY_REVIEW',source_batch='b02',ER_decision='STOP_ECONOMIC_DESTROY_RULE',
 complete_records=len(rows),qualified_records=len(q),positive_acceptance_mismatches=0,prefix_pairs=768,late_complete=1,unknown_incomplete=21,
 next_plan='DRAFT_PENDING_APPROVAL',next_numerical_matrix=None,weight_loads=0,forwards=0,training_updates=0,route_evaluations=0,searches=0,labels=0,
 remote_preflights=0,validation_added=0,budget_registered=False,base_budget=[16,5,4,4],monitor_changed=False,submitted=False,pushed=False))
print(json.dumps(dict(status='COMPLETE_READONLY_REVIEW',root=str(O),next='P0_DRAFT_ONLY'),ensure_ascii=False))
