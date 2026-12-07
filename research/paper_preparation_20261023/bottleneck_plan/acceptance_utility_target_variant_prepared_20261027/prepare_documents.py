"""Read archival reference metadata and write an inactive target-variant proposal."""
import csv
import json
import math
from pathlib import Path
import time

OUT=Path(__file__).resolve().parent
ROOT=Path('D:/PyCharm_/MASKCO-Main')
A02=ROOT/'C-VRP_Cold-chainVehicleRoutingProblem/results/static_delivery/archival_removal_ranking_20261026/a02'
OLD=OUT.parent/'archival_removal_ranking_plan_20261026'
CEILING=OUT.parent/'four_feature_ceiling_review_20261026'
CASES=('r101','r201','rc101','rc201')
ID='ARCHIVAL_ACCEPTANCE_UTILITY_TARGET_V1_20261027'

def write_json(name,data):
    with (OUT/name).open('x',encoding='utf-8',newline='\n') as stream:
        json.dump(data,stream,ensure_ascii=False,indent=2,allow_nan=False);stream.write('\n')

def write_csv(name,rows):
    with (OUT/name).open('x',encoding='utf-8-sig',newline='') as stream:
        writer=csv.DictWriter(stream,fieldnames=list(rows[0]));writer.writeheader();writer.writerows(rows)

def text(name,value):
    (OUT/name).write_text(value.strip()+'\n',encoding='utf-8')

def require(ok,message):
    if not ok:raise ValueError(message)

def main():
    started=time.perf_counter()
    try:
        admission=json.loads((A02/'admission.json').read_text(encoding='utf-8'))
        original=json.loads((OLD/'plan_DRAFT.json').read_text(encoding='utf-8'))
        require(admission['status']=='PASS' and admission['supported_groups']==146,'a02 admission reference mismatch')
        groups={};controls=[]
        with (A02/'group_metrics.csv').open(encoding='utf-8-sig',newline='') as stream:
            for line,row in enumerate(csv.DictReader(stream),2):
                if row['arm']=='R':
                    ids=row['selected_evidence_ids'].split(';')
                    require(len(ids)==int(row['candidates']) and len(set(ids))==len(ids),'a02 candidate order identity missing')
                    require(row['source_group'] not in groups,'duplicate original group reference')
                    groups[row['source_group']]=dict(case=row['case'],candidate_count=len(ids),
                        group_metrics_R_line=line,first_evidence_id=ids[0],last_evidence_id=ids[-1])
        require(len(groups)==146 and sum(group['candidate_count'] for group in groups.values())==15864,
                'a02 supported panel reference mismatch')
        with (A02/'case_metrics.csv').open(encoding='utf-8-sig',newline='') as stream:
            for line,row in enumerate(csv.DictReader(stream),2):
                if row['arm'] in ('L','R','F','O'):
                    controls.append(dict(case=row['case'],arm=row['arm'],line=line,
                        reference=f'{(A02/"case_metrics.csv").as_posix()}:{line}'))
        require(len(controls)==16,'missing fixed case control references')
        refs=[];matrix=[]
        for index,case in enumerate(CASES):
            lp=A02/f'parameters_{case}_L.json';sp=A02/f'parameters_{case}_S.json'
            L=json.loads(lp.read_text(encoding='utf-8'));S=json.loads(sp.read_text(encoding='utf-8'))
            require(L['heldout_case']==S['heldout_case']==case and L['arm']=='L' and S['arm']=='S','parameter holdout mismatch')
            require(all(L[key]==S[key] for key in ('mean','std','target_RMS','train_group_ids','training_row_count','ridge_lambda','intercept')),
                    'L/S train statistics or membership differs')
            require(len(L['mean'])==len(L['std'])==4 and all(math.isfinite(value) for value in L['mean'])
                and all(math.isfinite(value) and value>0 for value in L['std'])
                and math.isfinite(L['target_RMS']) and L['target_RMS']>0,'missing reusable scale')
            require(L['ridge_lambda']==1 and L['intercept'] is False and S['shuffle_seed']==41000+index,'recipe mismatch')
            train_ids=L['train_group_ids'];evaluation_ids=sorted(gid for gid,group in groups.items() if group['case']==case)
            expected_train=set(groups)-set(evaluation_ids)-set(admission['splits'][index]['purged_groups'])
            require(set(train_ids)==expected_train and len(train_ids)==len(set(train_ids)),'frozen train membership mismatch')
            require(set(S['label_tuple_permutations'])==set(train_ids),'missing fixed permutation group')
            for gid,order in S['label_tuple_permutations'].items():
                require(sorted(order)==list(range(groups[gid]['candidate_count'])),'archived permutation dimension or bijection mismatch')
            require(sum(groups[gid]['candidate_count'] for gid in train_ids)==L['training_row_count'],'training row reference mismatch')
            refs.append(dict(heldout_case=case,train_cases=[other for other in CASES if other!=case],
                training_group_ids=train_ids,evaluation_group_ids=evaluation_ids,
                training_groups=len(train_ids),evaluation_groups=len(evaluation_ids),training_rows=L['training_row_count'],
                evaluation_rows=sum(groups[gid]['candidate_count'] for gid in evaluation_ids),
                L_parameter_record=lp.as_posix(),S_parameter_record=sp.as_posix(),
                feature_mean_reference=lp.as_posix()+'#/mean',feature_std_reference=lp.as_posix()+'#/std',
                raw_target_scale_reference=lp.as_posix()+'#/target_RMS',
                feature_mean=L['mean'],feature_std=L['std'],raw_target_scale=L['target_RMS'],
                permutation_reference=sp.as_posix()+'#/label_tuple_permutations',
                permutation_groups=len(S['label_tuple_permutations']),permutation_seed=S['shuffle_seed'],
                permutation_orientation='destination j receives source item order[j]; reuse stored mapping, no RNG regeneration',
                candidate_order_reference=(A02/'group_metrics.csv').as_posix()+'#arm=R/selected_evidence_ids',
                training_group_order='source_group lexicographic, same as a02 source_snapshot worker lines310-332'))
            for arm in ('A','S_A'):
                matrix.append(dict(order=len(matrix)+1,heldout_case=case,arm=arm,fit_count=1,
                    training_cases=';'.join(other for other in CASES if other!=case),
                    training_groups=len(train_ids),training_rows=L['training_row_count'],
                    evaluation_groups=len(evaluation_ids),evaluation_rows=refs[-1]['evaluation_rows'],
                    scale_record=lp.as_posix(),permutation_record=sp.as_posix() if arm=='S_A' else '',
                    shuffle_seed=S['shuffle_seed'] if arm=='S_A' else '',status='NOT_ENABLED'))
        write_json('reference_inventory.json',dict(status='REFERENCES_AVAILABLE',
            review_type='read existing record metadata only; no target transformation or estimator calls',
            admission=(A02/'admission.json').as_posix(),supported_data=(A02/'admitted_candidates.jsonl').as_posix(),
            groups=146,candidates=15864,split_scale_permutation_references=refs,
            control_case_records=controls,group_inventory=groups,
            original_label_arrays_opened=False,permutation_arrays_regenerated=False))
        write_csv('matrix8_DRAFT.csv',matrix)
        write_csv('split_scale_references.csv',[dict(heldout_case=r['heldout_case'],
            training_cases=';'.join(r['train_cases']),training_groups=r['training_groups'],training_rows=r['training_rows'],
            evaluation_groups=r['evaluation_groups'],evaluation_rows=r['evaluation_rows'],
            mean_record=r['feature_mean_reference'],std_record=r['feature_std_reference'],
            s_y=r['raw_target_scale'],s_y_record=r['raw_target_scale_reference'],
            permutation_seed=r['permutation_seed'],permutation_record=r['permutation_reference']) for r in refs])
        limits=original['requested_limits'].copy()
        limits.update(raw_index_rows=0,real_feature_extractions=0,admitted_jsonl_rows_read_max=20000,
            supported_candidates_exact=15864,supported_source_groups_exact=146,
            main_fits=4,negative_fits=4,total_fits=8,neural_weight_reads=0,neural_updates=0)
        specification=dict(proposal_id=ID,status='PREPARED_NOT_AUTHORIZED',enabled=False,registered=False,
            numerical_execution_authorized=False,execution_entry_prepared=False,
            parent_lineage='maskco_base',variant_of='ARCHIVAL_REMOVAL_RANKING_LOO4_V1_20261026/a02',
            stopped_parent_recipe='STOP_FIXED_FOUR_FEATURE_RIDGE_RULE',parent_STOP_released=False,
            single_change=dict(original_target='raw complete delta y',variant_target='u=a(y)=y if y>1e-7 else 0',
                target_threshold_U=1e-7,centering='training source-group mean of a(y)',
                target_scale='unchanged original a02 raw-y target_RMS; no a(y) renormalization'),
            features=original['features'],model=dict(original['model'],
                loss='case/group/candidate-balanced squared centered a(y) using original raw-y target_RMS + 1.0*l2',
                scaling_policy='reuse stored a02 statistics; no new target RMS or fallback estimation'),
            data=dict(source=(A02/'admitted_candidates.jsonl').as_posix(),filter='existing group_supported=true only',
                groups=146,candidates=15864,fold=0,role='train',cases=list(CASES),search_seeds=[1006,1007],
                weight_identity='f0_r0:seed2000:step1440',condition='main_Product1/.8/value1',
                read_neural_checkpoint=False,re_admission=False,new_deduplication=False,new_purging=False,
                candidate_order='a02 R group selected_evidence_ids; item refs[0] exact identity'),
            training=dict(arms=['A','S_A'],fits=8,dtype='float64',parameters=4,intercept=False,ridge_lambda=1.0,
                loss='case/group/candidate weighted squared centered a(y)/old_s_y error + 1.0*||w||^2',
                statistics_source='reference_inventory.json; a02 heldout-specific L records',
                shuffle_source='a02 heldout-specific S stored permutations; no new draws',
                train_group_and_candidate_order='same as a02; use explicit evidence identity mapping',
                matrix='matrix8_DRAFT.csv',all_data_refit=False,search_hyperparameters=False,
                predictions='w^T((x-old_mean)/old_std); do not clip scores or use heldout group label means'),
            controls=dict(inherited=['L','R','F','O'],refit_inherited=False,rescore_inherited=False,
                new_negative='S_A',old_S_not_substitute_for_new_S_A=True,
                T_reference=(CEILING/'README.md').as_posix(),O_and_T_retrospective_only=True),
            metrics=dict(primary='D_accept(A-R), source groups -> case -> four cases equal',
                additional=['A-L','A-F','A-S_A','raw complete delta','raw delta regret','quality/distance/refrigeration',
                    'vehicles','coverage','original audit levels','ties','feature collisions','per-case results'],
                acceptance_components='same 1[y>1e-7] on original cost gains, same chosen candidate weights',
                raw_y_and_cost_labels_preserved=True,tie_absolute_score_tolerance=1e-12,
                tie_policy='uniform expectation over all top-score ties; no label/ID/order tie break'),
            continuation=dict(all_four_holdouts_eight_fits_complete=True,no_leakage_or_scope_change=True,
                mean_A_minus_R_strictly_gt_U=1.0,positive_cases_min=3,mean_A_minus_F_ge_U=0.0,
                mean_A_minus_S_A_strictly_gt_U=0.0,raw_regret_A_le_R=True,
                A_minus_L='report only; not a replacement or extra tuned gate',
                fail='STOP_ACCEPTANCE_UTILITY_TARGET_VARIANT_RULE',
                pass_action='request only; no automatic online stage'),
            requested_limits=limits,
            reference_integrity_failure='NOT_READY; no re-admission, scale repair, membership change or fallback',
            runtime_failure='NOT_COMPLETE; stop and preserve; no retries',
            current_actual=dict(real_target_arrays=0,model_fits=0,linear_scores=0,new_interface_tests=0,
                old_tests_rerun=0,ceiling_reruns=0,neural_weight_reads=0,forwards=0,route_evaluations=0,
                independent_recomputations=0,solvers=0,repair=0,searches=0,new_labels=0,remote_connections=0),
            budget=dict(base_before=[16,5,4,4],base_after=[16,5,4,4],new_registration=0,new_reservation=0,
                new_validation_configurations=0,requested_variant_fits_only=8),
            closure=dict(METHOD_FINAL_unchanged=True,original12_checkpoints_unchanged=True,
                all_old_STOPs_preserved=True,monitor='PAUSED',formal_tests=False,commit=False,push=False))
        write_json('specification_DRAFT.json',specification)
        text('differences.md',r'''
# 原配方与接受收益目标变体

|项目|原a02 L/S|本变体A/S_A|状态|
|---|---|---|---|
|主训练监督|完整重建ΔU：y|a(y)=y（y>1e−7U），否则0|唯一主动变化|
|源组目标中心化|y−组内平均y|a(y)−组内平均a(y)|由目标变更直接决定|
|输入统计|对应留出训练侧mean/std|原值逐项引用，不重估|固定|
|目标尺度|对应训练侧原始y的target_RMS|仍用该原值，不改为a(y)的RMS|固定|
|模型/损失形式|四参数、无截距、组中心化平方误差+λ‖w‖²|相同，λ=1.0、float64、一次4×4闭式解|固定|
|样本/权重|146组、15864候选；实例→源组→候选等权|相同，不增删、不重做准入或隔离|固定|
|四维输入|touched_route_fraction、removed_route_HHI、emptied_route_fraction、removed_adjacent_pair_fraction|复用原存储x，无新特征提取|固定|
|阴性对照|组内打乱原y|同一原置换映射用于a(y)|仅监督对象变更|
|选择分数|wᵀz|仍为wᵀz，不裁剪分数、不加非负约束|固定|
|评估与接受机会|原始y及a(y)、原费用、原审计|相同，原y和费用不改写|固定|
|在线B/神经模型|原冻结B|保持，不进入在线路径|固定|

目标尺度不随a(y)重新归一化，因此监督幅度与原y不同。这是锁定的单因素定义，不据结果调整λ或额外增大目标。

原STOP_FIXED_FOUR_FEATURE_RIDGE_RULE保留。A不是原L的重跑；它是仅目标变化的新离线申请，不恢复ER、旧插入校准、Q/K或其他已STOP处理。
''')
        text('validation_protocol.md',r'''
# 固定验证协议：接受收益目标变体

状态PREPARED_NOT_AUTHORIZED。仅准备，8次拟合均未启用。

## 假设与模型

在相同归档支持、表示、容量及训练尺度下，将原完整ΔU监督改为a(y)监督，是否提高原接受机会指标。T−L只是逐源事后最佳特征类与原L的差距，不是损失函数导致失败的证据。

对留出h，其余三个训练实例c具有G_c个原准入源组，组g有m_g个原候选。复用a02对应训练侧μ_h、σ_h及原始y尺度s_y,h；令z=(x−μ_h)/σ_h，ū_g为训练组内a(y)均值：

```text
α_gj = 1 / (3 G_c m_g)
u_gj = y_gj if y_gj > 1e-7 U else 0
J_A(w) = Σ_training c,g,j α_gj [ wᵀ(z_gj−z̄_g)
           − (u_gj−ū_g)/s_y,h ]² + 1.0 ||w||²
```

四参数、无截距、float64；每留出一次4×4正规方程，不选择中间终点。σ及s_y取原记录有效值，不重新估计、修补或添加新的缩放。z̄_g由原训练侧同一组x及固定μ/σ得到，不用留出标签。

S_A使用原S参数记录中的π_g：目标为(u_g,π_g(j)−ū_g)/s_y,h。明确约定目标位置j接收原顺序中order[j]项，使用已存数组，不重新洗牌。组内置换不改变ū_g；原组顺序、候选顺序及置换种子41000—41003全部保留。打乱只作用于训练监督对应关系，不打乱评估真值，也不覆盖原y/费用。

评估分数仍为wᵀz；不对分数取a、不裁剪负分、不使用留出组的目标均值。不输入实例/客户ID数值、组大小、接受标志、候选费用、完成时间或访问序号。

## 数据、顺序与对照

沿a02的group_supported=true固定146组/15864候选；四例均为原fold0/train，1006/1007仅为归档搜索来源。按matrix8_DRAFT.csv执行r101 A/S_A、r201 A/S_A、rc101 A/S_A、rc201 A/S_A。留出隔离只作用于新的线性参数；预训练B已见这些实例。

不重新准入、同mask排重、隔离或抽样。按reference_inventory.json固定训练组及评估组；不重算新的划分。输入x直接复用存储值。正、负、全零组全部保留，不按原接受或独立offer筛样本。

L/R/F/O的逐组、逐实例结果直接引用a02 group_metrics.csv和case_metrics.csv，不重新拟合或打分。S_A须新拟合，不能用旧S代替。F仍是触及路线比例最大，R仍是已访问不同removed的均匀期望；O按原a02完整ΔU最好候选及原平分口径引用。T只引用上界诊断；O/T都不是部署对照。

A/S_A最高分绝对差≤1e−12的全部平分候选取均匀期望，不按真实U、费用、客户ID或文件位置打破平分。原y保留用于完整ΔU遗憾：max_j y_gj−E_selected[y_gj]。

## 指标与一次性条件

唯一主要指标为D_accept(A−R)：先组内计算E_A[a(y)]−E_R[a(y)]，再对源组等权、实例等权，最后四实例等权。同步报告A−原L、A−F、A−S_A、完整ΔU及遗憾、品质/距离/制冷gain、车辆数、原审计层级、平分、碰撞和逐实例覆盖。

费用必须沿同一选择集合和权重；接受机会分解为E[1[y>1e−7]g_q/g_d/g_c]，原完整ΔU费用分解同时保留。缺失值不填0；截断目标的0是明确数学定义，不是对缺失记录的填补。

继续条件须全部满足：

1. 固定四留出、8拟合完整，无泄漏或任何范围变化。
2. D_accept(A−R)四实例等权均值>1U，至少3/4实例>0。
3. D_accept(A−F)均值≥0。
4. D_accept(A−S_A)均值>0。
5. A的原完整ΔU平均遗憾不高于R。

A−L是目标变更的直接配对报告，不替代上述门槛，不据它增设事后判据。指标接近容差时保留完整数值及边界，不能通过四舍五入改写通过状态。

未过则STOP_ACCEPTANCE_UTILITY_TARGET_VARIANT_RULE，不追加特征、模型、正则、种子、置换或全数据重拟合。工程/资源失败NOT_COMPLETE，引用不全或单因素隔离不成立NOT_READY；保持缺项，零自动重试。全部通过也只提交后续验证申请。

## 允许推断

本方案由已观察的a02负结果和表示上界引出，是四个历史可见实例、历史停止式候选池内的目标变体诊断。源状态因接受而转移、候选数不等和最低支持量选择偏差仍在。搜索种子、源组和候选不是独立实例；不报告未见几何、正式检验或在线策略价值。

即使A改善，也只能描述在此固定配方中改变目标的条件性差异，不能把原失败全部归因为损失函数。a(y)的事后机会金额不授予原严格层级候选新的独立审计或在线接受资格。
''')
        text('resource_request_DRAFT.md',r'''
# 未启用资源申请

独立申请标识ARCHIVAL_ACCEPTANCE_UTILITY_TARGET_V1_20261027。当前登记、预留、消耗均0，基础16/5/4/4不变；不是基础父谱系validation余额。

|项目|未来固定数量/上限|
|---|---:|
|原已支持面板|146组/15864候选，必须完全相同|
|读取a02 admitted JSONL|≤20000行，仅沿原group_supported标记取固定记录|
|新归档准入、排重、隔离、真实特征提取|0|
|A拟合/S_A拟合|4/4，共≤8次|
|拟合行曝光|≤160000次，原相同面板预计95184次|
|留出线性点积|≤40000次，原相同面板预计31728次|
|继承L/R/F/O拟合或打分|0|
|特征/超参数/置换搜索、全数据重拟合|0|
|权重、前向、神经训练、路线评价、独立复算、求解、repair、搜索、新标签、远端|全部0|

本地单逻辑CPU、数值线程1、GPU禁用；工作集≤2GiB、输出≤100MiB。不安装依赖。未来若获批，使用既有NumPy float64闭式解并记录版本、CPU亲和性和实际峰值；本轮不导入拟合器或数值库。

|阶段|上限/秒|
|---|---:|
|固定引用读取与身份对接、加载原x/目标、固定训练输入准备|180|
|8次拟合，每次≤30秒|240|
|四留出新A/S_A打分、原对照对接及费用分解|120|
|保存汇总|60|
|仅用于保护、不得用于增加拟合或重试的余量|300|
|总保护|900|

原申请50000行索引、20000候选、1000源组上包络不用于扩面；原索引扫描为0，本批必须正好继承146组/15864候选，不能因剩余容量加入旧393候选或SR/ER。

输入mean/std、原s_y或置换缺失/不一致即NOT_READY，不重新估计或重做准入。主错误或触限NOT_COMPLETE并停止，零自动重试；未启动项不补0。本申请须另获明确数值授权后才执行，旧批失败成本和旧8次拟合不退款、不重置。
''')
        rows=['# 数据、划分、尺度及置换引用','',
            '本次只读既有参数/索引元数据，未打开admitted_candidates.jsonl生成真实目标或特征数组。原记录参数齐备，可形成单因素方案。',
            '',f'原准入：[admission.json]({(A02/"admission.json").as_posix()})。',
            f'固定数据：[admitted_candidates.jsonl]({(A02/"admitted_candidates.jsonl").as_posix()})，仅原group_supported=true。',
            f'锁定协议：[validation_protocol.md]({(OLD/"validation_protocol.md").as_posix()})。','',
            '|留出|训练组/候选|评估组/候选|固定原s_y|原置换种子|',
            '|---|---:|---:|---:|---:|']
        for r in refs:rows.append(f"|{r['heldout_case']}|{r['training_groups']}/{r['training_rows']}|{r['evaluation_groups']}/{r['evaluation_rows']}|{r['raw_target_scale']!r}|{r['permutation_seed']}|")
        rows+=['','完整mean/std值、训练/评估source_group清单、参数路径及JSON字段见reference_inventory.json；表格机器引用见split_scale_references.csv。没有新增估计值或a(y)尺度。','',
            '## 候选顺序与映射语义','',
            'a02 source_snapshot/run_archival_removal_ranking_v1.py第248行以refs[0]排序组内候选，第310行按source_group排序训练组，第330—332行保存并使用order映射。此处仅文本阅读，不执行该入口。',
            'a02 group_metrics.csv每组R行的selected_evidence_ids列包含原组内全体候选的有序refs[0]。未来读取原admitted记录时按这些ID对接，而不是按当前磁盘行次序或收益重排。字段中的候选数、索引长度、原S置换长度及双射均能从既有元数据直接核对。',
            'π_g[j]=order[j]意味着训练位置j使用原顺序第order[j]条监督；A不置换，S_A使用同一映射作用于a(y)。随机种子只作原来源身份，不再次调用random.shuffle。原同源、同mask去重及隔离结论继承，不重构路线签名或重新判准入。','',
            '## 原对照及上界','',
            f'逐组控制来自[{(A02/"group_metrics.csv").name}]({(A02/"group_metrics.csv").as_posix()})；逐实例控制来自[case_metrics.csv]({(A02/"case_metrics.csv").as_posix()})，L/R/F/O对应行号见reference_inventory.json。',
            f'原负结论：[REPORT.md]({(A02/"REPORT.md").as_posix()})，D_accept(L−R)=−0.703518U，STOP保持。',
            f'表示上界：[README.md]({(CEILING/"README.md").as_posix()})，T−R=9.387277U、T−L=10.090795U仅引用，不重算；不能证明训练目标导致旧失败。','',
            '当前引用清单核对仅限元数据的可用性和对应关系，不是重新准入、效果复算、拟合测试或数值试跑。没有新增接口，因而本轮没有运行人工或旧测试。关键引用若后续缺失，则NOT_READY，不通过生成新统计或置换恢复。']
        text('references.md','\n'.join(rows))
        future_worker=OUT/'run_acceptance_utility_variant_v1.py'
        future_output=ROOT/'C-VRP_Cold-chainVehicleRoutingProblem/results/static_delivery/acceptance_utility_target_variant_20261027/v01'
        text('pending_execution_DRAFT.txt',f'''
接受收益目标变体：待审批执行指令

状态PREPARED_NOT_AUTHORIZED；不是数值授权。

拟申请一次独立离线目标变体，严格沿specification_DRAFT.json、matrix8_DRAFT.csv和reference_inventory.json。仅在用户另行明确批准后补最小独立工作器、受影响的人工无数据接口检查，再单次执行。

预定入口{future_worker}当前不存在；以下命令未执行，也不是当前可运行交付：

python -B "{future_worker}" --request "{OUT/'specification_DRAFT.json'}" --output "{future_output}"

输出目录必须独占，已存在即停止；不改写a01/a02、原准备或上界原件。不得执行旧拟合/上界入口，不扫描原同源CSV重新准入。

只取a02已支持146组/15864候选；固定原分割、候选ID顺序、mean/std、原y的s_y及S置换数组。缺失或单因素隔离不成立即NOT_READY，不能重估、重排筛样或补标签。

未来只生成本变体所需训练侧u=a(y)数组并按组中心化，保留原y与费用；A/S_A各四次。S_A使用原order映射，不重新抽置换。其余容量、λ=1、float64、闭式终点、平分规则与原配方相同。

L/R/F/O直接对接原同面板结果，不拟合、不重新打分；T只引用。报告D_accept(A−R)、A−L及所有规定费用/覆盖/审计/平分指标，按validation_protocol.md五项门槛一次判定。失败STOP_ACCEPTANCE_UTILITY_TARGET_VARIANT_RULE，全部通过也只提后续申请。

900秒总保护，单CPU/线程1、GPU关闭、2GiB/100MiB、8次拟合且各≤30秒；阶段和容量沿资源草案。错误或触限停止，零自动重试，不扩面、不补跑。

基础16/5/4/4、METHOD_FINAL、12终点、全部STOP保持；不增加validation、不在线搜索、不远端部署、不改监控，不提交推送。报告后停止。
''')
        text('README.md',f'''
# 接受收益目标变体：独立准备

**PREPARED_NOT_AUTHORIZED**。方案标识`{ID}`；enabled=false、registered=false。当前拟合、真实目标数组生成和打分均为0。

唯一假设：保持原四维表示、四参数线性容量、原面板及全部超参数，只将训练监督从原完整ΔU替换为a(y)=y（y>1e−7U），否则0，是否提高原主要接受机会指标。

对应训练侧的原mean/std、原y尺度s_y和组内置换记录齐备。单因素隔离可按既有文件引用实现；本轮只核对引用元数据，不重新准入或计算目标。

|交付|用途|
|---|---|
|[differences.md](differences.md)|原L/S与新A/S_A的唯一差异及固定项|
|[validation_protocol.md](validation_protocol.md)|目标、损失、对照、费用与原继续/停止门槛|
|[references.md](references.md)|固定面板/划分/尺度/置换与原对照引用|
|[reference_inventory.json](reference_inventory.json)|原参数JSON字段、组ID、候选顺序来源及控制记录行号|
|[split_scale_references.csv](split_scale_references.csv)|四留出的固定尺度及记录路径|
|[matrix8_DRAFT.csv](matrix8_DRAFT.csv)|未来A/S_A各四次拟合顺序，未启用|
|[resource_request_DRAFT.md](resource_request_DRAFT.md)|未来资源与数量上限，当前未登记|
|[pending_execution_DRAFT.txt](pending_execution_DRAFT.txt)|待明确数值授权后的执行指令，数值工作器尚不存在|
|[specification_DRAFT.json](specification_DRAFT.json)|未启用机器规格|

未来唯一主要指标为D_accept(A−R)，先源组、再实例、最后四实例等权。须均值>1U、至少3/4实例改善，同时A不低于F、优于S_A、原完整ΔU遗憾不高于R，并满足完整性和隔离要求。A−原L同步报告，不用作替换门槛。

原L/R/F/O直接引用同面板结果，不重新拟合；O/T仅为回顾性参照。T−L没有识别旧失败的损失函数原因，表示上界也不证明本变体可学习或具有在线收益。四实例与R/RC几何均历史可见，归档候选具有停止式选择偏差。

原STOP_FIXED_FOUR_FEATURE_RIDGE_RULE不解除；本变体失败则按独立规则停止。未来最多8次拟合另行申请，不从原16/5/4/4取得自动额度。

本轮不读取神经权重、不生成真实目标数组、不拟合或打分，不执行旧测试、上界、评价器或实验入口。没有新增接口，因此新增接口测试为0。METHOD_FINAL、12终点、16/5/4/4及全部旧STOP保持；正式测试关闭、监控PAUSED，不提交或推送。准备交付后停止。
''')
        write_json('preparation_record.json',dict(status='PREPARED_NOT_AUTHORIZED',proposal_id=ID,
            reference_metadata_review='PASS',parameter_JSON_records_read=8,old_tests_rerun=0,new_interface_tests=0,
            admitted_candidate_JSONL_opened=False,real_target_arrays_generated=0,model_fits=0,linear_scores=0,
            neural_weights_read=0,neural_forwards=0,route_evaluations=0,independent_recomputations=0,
            solver_calls=0,repair_calls=0,searches=0,new_labels=0,remote_connections=0,
            new_budget_registration=0,new_budget_reservation=0,validation_added=0,
            elapsed_read_and_document_generation_s=time.perf_counter()-started,
            numerical_worker_exists=future_worker.exists()))
        print(json.dumps(dict(status='PREPARED_NOT_AUTHORIZED',reference_metadata='PASS',
            groups=146,candidates=15864,requested_fits=8,actual_fits=0,actual_target_arrays=0),ensure_ascii=False))
    except Exception as error:
        write_json('preparation_failure.json',dict(status='NOT_READY',reason=repr(error),model_fits=0,real_target_arrays=0))
        text('README.md','# 接受收益目标变体\n\nNOT_READY\n\n'+repr(error))
        raise

if __name__=='__main__':main()
