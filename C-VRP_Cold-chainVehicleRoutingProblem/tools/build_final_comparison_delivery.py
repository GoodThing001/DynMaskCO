"""Assemble the fixed run10 development evidence and publication text."""
import copy
import csv
import datetime as dt
import json
from collections import Counter
from pathlib import Path
import statistics as stats

ROOT = Path(__file__).resolve().parents[2]
BASE = ROOT / 'CC_Compare/results/ten_methods_20261021'
RUN = BASE / 'run10_six_methods_dev72'
OUT = BASE / 'final_dev_delivery_20261024'
METHODS = ['ALNS', 'VNS', 'AttentionModel', 'POMO', 'DeepACO', 'CaR']
NEURAL = METHODS[2:]
CASES = ['c205', 'c206', 'c207', 'c208']
SEEDS = [1000, 1001, 1002]
EXT = 'C-VRP_Cold-chainVehicleRoutingProblem'


def read(p):
    return json.loads(p.read_text(encoding='utf-8'))


def rel(p):
    return p.relative_to(ROOT).as_posix()


def link(label, p):
    return f'[{label}]({p.as_posix()})'


def number(value):
    return f'{value:,.2f}'


def main():
    if OUT.exists():
        raise FileExistsError(OUT)
    # One pass over the 72 source rows supplies every numerical deliverable.
    with (RUN / 'units.csv').open(encoding='utf-8-sig', newline='') as f:
        rows = list(csv.DictReader(f))
    expected = {(m, c, s) for m in METHODS for c in CASES for s in SEEDS}
    keys = [(x['method'], x['case'], int(x['seed'])) for x in rows]
    assert len(rows) == 72 and len(set(keys)) == 72 and set(keys) == expected
    assert all(x['eligible'] == 'True' and x['hard_feasible'] == 'True' for x in rows)
    lookup = dict(zip(keys, rows))
    metrics = ['profit_U', 'quality_loss_U', 'distance_km', 'distance_cost_U',
               'cooling_U', 'vehicles', 'initial_U', 'online_total_s', 'process_wall_s',
               'incumbent_1_U', 'incumbent_10_U', 'incumbent_60_U']
    summaries = []
    old_summary = {x['method']: x for x in read(RUN / 'delivery_data.json')['methods']}
    for method in METHODS:
        group = [x for x in rows if x['method'] == method]
        means = {name: stats.fmean(stats.fmean(float(lookup[method, c, s][name])
                         for s in SEEDS) for c in CASES) for name in metrics}
        pairs = {c: [float(lookup[method, c, s]['profit_U']) -
                     float(lookup['ALNS', c, s]['profit_U']) for s in SEEDS] for c in CASES}
        for c in CASES:
            for s, delta in zip(SEEDS, pairs[c]):
                assert abs(delta - float(lookup[method, c, s]['paired_minus_ALNS_U'])) < 1e-6
        sample_sd = stats.fmean(stats.stdev(float(lookup[method, c, s]['profit_U'])
                                    for s in SEEDS) for c in CASES)
        pair_mean = stats.fmean(stats.fmean(pairs[c]) for c in CASES)
        fallback = sum(x['fallback'] == 'True' for x in group)
        origin = Counter(x['selected_origin'] for x in group)
        model_best = stats.fmean(float(x['model_best_U']) for x in group) if method in NEURAL else None
        summary = dict(method=method, instances=4, search_seeds_per_instance=3,
            valid_units=12, feasible_units=12, feasible_fraction=1.0,
            mean_profit_U=means['profit_U'], mean_within_instance_search_sd_U=sample_sd,
            max_within_instance_search_range_U=max(max(float(lookup[method, c, s]['profit_U']) for s in SEEDS) -
                                                  min(float(lookup[method, c, s]['profit_U']) for s in SEEDS) for c in CASES),
            paired_minus_ALNS_U=pair_mean,
            mean_within_instance_paired_difference_sd_U=stats.fmean(stats.stdev(pairs[c]) for c in CASES),
            mean_quality_loss_U=means['quality_loss_U'], mean_distance_km=means['distance_km'],
            mean_distance_cost_U=means['distance_cost_U'], mean_cooling_U=means['cooling_U'],
            mean_vehicles=means['vehicles'], mean_common_initial_U=means['initial_U'],
            mean_model_best_U=model_best, model_best_applicability='APPLICABLE' if method in NEURAL else 'NOT_APPLICABLE',
            fallback_units=fallback, fallback_fraction=fallback / 12,
            final_classical_search_units=origin['CLASSICAL_SEARCH'],
            final_model_construction_units=origin['MODEL_CONSTRUCTION'],
            final_model_native_improvement_units=origin['MODEL_NATIVE_IMPROVEMENT'],
            mean_incumbent_1_U=means['incumbent_1_U'], mean_incumbent_10_U=means['incumbent_10_U'],
            mean_incumbent_60_U=means['incumbent_60_U'], mean_online_total_s=means['online_total_s'],
            mean_process_wall_s=means['process_wall_s'],
            data_role='fold0_C2_validation_development', independent_training_repetitions=0,
            formal_comparison_qualified=False, source_csv=rel(RUN / 'units.csv'))
        old = old_summary[method]
        for new_key, old_key in [('mean_profit_U', 'main_mean_profit_U'),
                                 ('mean_within_instance_search_sd_U', 'mean_within_case_search_sd_U'),
                                 ('paired_minus_ALNS_U', 'paired_minus_ALNS_U'),
                                 ('mean_quality_loss_U', 'mean_quality_loss_U'),
                                 ('mean_distance_cost_U', 'mean_distance_cost_U'),
                                 ('mean_cooling_U', 'mean_cooling_U')]:
            assert abs(summary[new_key] - old[old_key]) < 1e-6, (method, new_key)
        summaries.append(summary)
    summary = {x['method']: x for x in summaries}
    metadata_path = ROOT / 'CC_Compare/configs/methods.json'
    metadata = read(metadata_path)
    pins = {x['method']: x for x in read(ROOT / 'CC_Compare/configs/SOURCE_PINS.json')}
    identities = read(RUN / 'source_and_checkpoint_identity.json')
    ledger = read(ROOT / 'CC_Compare/configs/validation_budget_global_v2.json')
    used = {}
    for method in METHODS:
        bucket = ledger['buckets'].get(method + '|0', {})
        used[method] = max(bucket.get('legacy_floor', 0), len(bucket.get('legacy', []))) + len(
            set(bucket.get('reservations', [])) - set(bucket.get('legacy', [])))
    book = next((RUN / 'workbook/outputs/01a15de6').glob('*_v9.xlsx'))
    assert book.exists()
    assert read(RUN / 'visual_review.json')['status'] == 'PASS'
    assert read(RUN / 'recovery_r1/remote/audit_complete.json')['passed']

    descriptions = {
        'ALNS': '官方ALNS库；random/related/worst三种移除（每次10客户），greedy/regret-2两种插入修复；RouletteWheel自适应选择与模拟退火接受。',
        'VNS': '本项目四邻域随机搜索：客户重定位（可新开合法路线）、客户交换、单路线子段逆序、两路线连接；严格改进接受后回到首邻域，否则循环到下一邻域。',
        'AttentionModel': '作者CVRP attention构造网络，冻结冷链状态与硬可行性掩码，四起点构造。',
        'POMO': '作者2021 NEW_py_ver CVRP多起点网络，四个真实首客户起点及实例内均值基线。',
        'DeepACO': '作者CVRP图网络与基本ACO桥接，四蚂蚁，完整可变长度有向路径信息素更新。',
        'CaR': '作者SINGLEModel构造及rm_n_insert原生改进算子，四起点。',
    }
    records = []
    changed_fields = ['status', 'current_evidence', 'current_result', 'runtime_implementation',
                      'development_baseline_usable', 'formal_comparison_qualified',
                      'final_development_status', 'final_development_role', 'final_development_manifest',
                      'core_algorithm_implementation']
    for method in metadata['methods']:
        name = method['method']
        before = {k: copy.deepcopy(method.get(k)) for k in changed_fields}
        if name in METHODS:
            role = 'main_full_profit_development_baseline'
            status = 'development_baseline_complete_run10'
            if name in ['ALNS', 'VNS']:
                method.setdefault('core_algorithm_implementation', method['runtime_implementation'])
            method.update(status=status, current_evidence=rel(RUN / 'RESULTS.md'),
                current_result=rel(RUN / 'RESULTS.md'),
                runtime_implementation=f'{EXT}/tools/run_dev72_unit.py', development_baseline_usable=True)
        elif name == 'RouteFinder':
            role, status = 'development_adaptation_incomplete', 'development_adaptation_incomplete'
            method.update(status=status, development_baseline_usable=False)
        elif name == 'CaDA':
            role, status = 'training_acceptance_failed', 'training_acceptance_failed'
            method.update(status=status, development_baseline_usable=False,
                current_evidence=rel(BASE / 'run07_cada_acceptance_rf_analysis/RESULTS.md'),
                current_result=rel(BASE / 'run07_cada_acceptance_rf_analysis/RESULTS.md'))
        else:
            role, status = 'distance_proxy_control', 'distance_proxy_control_not_full_profit_baseline'
            method.update(status=status, development_baseline_usable=False)
        method.update(formal_comparison_qualified=False, final_development_status=status,
            final_development_role=role, final_development_manifest=rel(OUT / 'METHODS_FINAL.json'))
        method.setdefault('history', []).append(dict(study='before_final_dev_delivery_20261024',
            record=before))
        record = dict(method=name, final_status=status, role=role,
            main_profit_ranking_eligible=name in METHODS, formal_comparison_qualified=False,
            implementation=method.get('runtime_implementation'),
            core_algorithm_implementation=method.get('core_algorithm_implementation'),
            implementation_description=descriptions.get(name),
            source_pin_reference='CC_Compare/configs/SOURCE_PINS.json',
            author_source=pins.get(name), source_identity_reference=rel(RUN / 'source_and_checkpoint_identity.json') if name in METHODS else method.get('effective_training_identity'),
            author_deviation=method.get('author_deviation'),
            original_paper_training_replicated=False,
            evidence=method.get('current_evidence'), current_result=method.get('current_result'),
            historical_evidence_reference='CC_Compare/configs/methods.json#methods/history',
            training=dict(checkpoint=method.get('trained_checkpoint'),
                identity_reference=rel(RUN / 'source_and_checkpoint_identity.json') + '#' + name if name in NEURAL else None,
                updates=method.get('training_updates'), epochs=method.get('training_epochs'),
                role='train_only' if name in NEURAL or name in ['RouteFinder', 'CaDA'] else 'not_applicable',
                usable_for_current_main_comparison=name in NEURAL),
            current_main_result=summary.get(name))
        if name == 'RouteFinder':
            record['historical_branches'] = method.get('current_branches', [])
            record['training'].update(actual_cursor=method.get('actual_cursor'),
                parent_recipe_updates=method.get('parent_recipe_updates'),
                current_recipe_updates=method.get('training_updates'),
                selection_for_main_comparison='NONE')
        if name == 'CaDA':
            record['training'].update(recipe=method.get('repair_recipe'),
                acceptance_status='FAILED', failure_stages=method.get('failure_stages'))
        if name in METHODS:
            identity = identities[name]
            record['runtime_binding_reference'] = {str(seed): rel(RUN / 'recovery_r1/budget' / f'{name}_{seed}/configuration.json') for seed in SEEDS}
            record['inference'] = dict(backend='cpu', server='172.18.138.236', cpu='Intel Xeon Platinum 8455C',
                logical_thread=26, torch_openmp_blas_threads=1, shared=True, gpu=False,
                wall_seconds_per_unit=60, starts=1 if name in ['ALNS', 'VNS'] else 4,
                search_seeds=SEEDS, run_order_seed=20261023,
                first_neural_iteration='greedy construction', later_neural_iterations='stochastic sampling',
                model_best_and_common_initial_separate=True)
            record['evaluation_data'] = dict(role='validation_development', fold=0, geometry='C2',
                cases=CASES, customers_per_case=100, profile='main_Product1', minimum_quality=.8,
                reference_value_multiplier=1, formal_test=False)
            if name in NEURAL:
                record['training'].update(recipe=identity['identity']['recipe'], seed=identity['identity']['seed'],
                    cases=38, conditions=identity['identity']['conditions'], epochs=50, updates=11400,
                    remote_checkpoint=identity['checkpoint'], checkpoint_rule='fixed_run04_epoch50_no_reselection',
                    independent_training_repetitions_in_run10=0)
            else:
                record['training'].update(checkpoint=None, recipe='not_applicable_classical')
                record['inference'].pop('first_neural_iteration')
                record['inference'].pop('later_neural_iterations')
                record['search_recipe'] = (dict(destroy=['random', 'related', 'worst'], remove_count=10,
                    repair=['greedy', 'regret2'], selection='RouletteWheel', selection_scores=[25, 5, 1, 0],
                    selection_decay=.8, acceptance='SimulatedAnnealing',
                    temperature_start='max(1,0.02*initial_equivalent_loss)', temperature_end=.01, cooling=.98)
                    if name == 'ALNS' else dict(neighborhoods=['relocate', 'swap', 'intra_route_reverse', 'route_concatenation'],
                    acceptance='strict net-benefit improvement > 1e-7 U; reset on improvement, otherwise cycle'))
        records.append(record)

    OUT.mkdir()
    with (OUT / 'comparison_results.csv').open('w', encoding='utf-8-sig', newline='') as f:
        writer = csv.DictWriter(f, fieldnames=list(summaries[0]))
        writer.writeheader()
        writer.writerows(summaries)
    now = dt.datetime.now(dt.timezone.utc).isoformat()
    manifest = dict(date='2026-10-24', created_utc=now, workspace_root=ROOT.as_posix(),
        status='FINAL_DEVELOPMENT_DELIVERY', candidates=10, main_methods=METHODS,
        unique_current_main_study=rel(RUN / 'RESULTS.md'), unique_current_main_units=rel(RUN / 'units.csv'),
        excel_v9=rel(book), all_formal_comparison_qualified=False,
        objective='quality_adjusted_delivery_value_minus_distance_and_refrigeration_U',
        hard_constraints=['coverage_exactly_once', 'capacity', 'time_windows', 'minimum_quality', 'return_to_depot'],
        frozen_model=f'{EXT}/configs/static_delivery/publication_model_v1.json',
        frozen_analysis_plan=f'{EXT}/configs/static_delivery/publication_experiment_freeze_v1.json',
        geometry_roles=f'{EXT}/results/static_delivery/publication_protocol_v1_preflight_20261021/geometry_folds.json',
        numerical_summary_check=dict(source=rel(RUN / 'units.csv'), source_reads=1, expected_units=72,
            observed_units=72, complete_expected_keys=True, hard_feasible_units=72,
            aggregation='mean over 3 search seeds within case, then equal mean over 4 cases',
            search_sd='mean of 4 within-case sample standard deviations (n=3 each)',
            paired_difference='same case and same search seed minus ALNS; then case-equal mean',
            agreement_with_existing_run10_summary_U=1e-6, passed=True),
        existing_evidence=dict(route_replay=rel(RUN / 'recovery_r1/remote/audit_complete.json'),
            unique_solution_replays=269, reported_references_checked=408,
            workbook_visual_review=rel(RUN / 'visual_review.json'), repeated_this_delivery=False),
        new_work=dict(training_runs=0, solve_units=0, validation_configurations=0,
            route_replays=0, periodic_monitoring=False, formal_tests=False, commits=False, pushes=False),
        methods=records)
    (OUT / 'METHODS_FINAL.json').write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')

    def main_table():
        text = ['|方法|净效益均值 U|实例内搜索SD均值 U|配对ALNS差额 U|最终初解回退|',
                '|---|---:|---:|---:|---:|']
        for x in summaries:
            text.append(f'|{x["method"]}|{number(x["mean_profit_U"])}|{number(x["mean_within_instance_search_sd_U"])}|{number(x["paired_minus_ALNS_U"])}|{x["fallback_units"]}/12|')
        return '\n'.join(text)

    readme = f'''# 六方法最终开发交付

当前主比较固定为ALNS、VNS、AttentionModel、POMO、DeepACO和CaR，唯一数值来源为run10的72单元。RouteFinder为未完成开发适配，CaDA为训练验收未通过；OR-Tools/PyVRP为距离代理控制，不进入净效益排名。

## 配置与数据

fold0的C2开发面板c205—c208，每例保留原始100客户；搜索种子1000、1001、1002。main_Product1、品质下限80%、名义货值；容量20吨、车辆数上界100，覆盖、容量、时窗、品质和回仓均为硬约束。业务目标为品质折算交付价值减距离及制冷费用，单位U。47例原始集合及四组几何角色沿用{link('冻结数据划分', ROOT / EXT / 'results/static_delivery/publication_protocol_v1_preflight_20261021/geometry_folds.json')}，本批只评价其中四例开发面板。

同一服务器172.18.138.236、Intel Xeon Platinum 8455C、共享逻辑CPU26；Torch/OpenMP/BLAS均为1线程，GPU关闭。每单元60秒在线预算包含实例/特征准备、共同初解、候选生成、严格评分和接受；模型加载及train r101暖机另报。神经方法在暖机后设置搜索随机状态，每单元使用新的实例和缓存。只采用预算内完成接受的方案，保留1/10/60秒incumbent。

主均值先求每例三搜索种子均值，再对四例等权。搜索SD是每例三个种子的样本标准差再对四例平均；ALNS差额按相同实例、相同搜索种子配对。四个神经方法固定run04 epoch50/cursor11400，三个搜索种子共用相同权重。

## 主结果

{main_table()}

72/72单元硬可行；48个神经单元最终采用模型最好解，24个经典单元采用搜索解，最终共同初解回退0/72。ALNS为本批最高，DeepACO为四神经方法最高。品质折损、费用、车辆、搜索波动和解来源保存在{link('六方法汇总CSV', OUT / 'comparison_results.csv')}；逐实例、逐种子和各时点数据见{link('原始逐单元CSV', RUN / 'units.csv')}及{link('含最终路线的JSON', RUN / 'units.json')}。

## 结果、实现与检查点入口

|交付内容|入口|
|---|---|
|本批完整结果|{link('run10 RESULTS', RUN / 'RESULTS.md')}|
|唯一数值工作簿，保留全部历史版本|{link('Excel v9', book)}|
|十项最终状态及六项实现/训练/检查点|{link('METHODS_FINAL.json', OUT / 'METHODS_FINAL.json')}|
|论文方法、设置、结果与局限|{link('论文文字', OUT / '论文_对比方法与实验设置.md')}|
|未预约、未执行的下一阶段矩阵|{link('后续评估计划', OUT / '后续评估计划.md')}|
|现行方法登记|{link('methods.json', metadata_path)}|
|作者来源commit和原始身份|{link('SOURCE_PINS.json', ROOT / 'CC_Compare/configs/SOURCE_PINS.json')}|
|四个固定权重的完整身份及远端位置|{link('run10既有检查点清单', RUN / 'source_and_checkpoint_identity.json')}|
|实际推理源码、配置及预算收据|{link('run10 recovery_r1', RUN / 'recovery_r1')}，每方法×种子configuration.json|

权重入口为run04/outputs/AttentionModel、POMO、DeepACO、CaR下的epoch50.pt；精确远端路径及已有SHA以原清单为准。交付包只引用权重及来源，不复制大型文件，不重新生成身份摘要。ALNS/VNS无训练权重。

现有独立严格评价已重放269份不同单元内方案、核对408个报告引用，证据为{link('原路线重放结果', RUN / 'recovery_r1/remote/audit_complete.json')}；Excel的23份实际预览证据为{link('原预览记录', RUN / 'visual_review.json')}。本次仅从units.csv进行一次数值汇总核对，六项主均值、配对差额和成本与run10既有汇总在1e-6 U内一致，未重复路线审计或预览。

## 适用范围

这是同一固定检查点上的搜索重复开发比较，支持当前C2四例面板的描述性比较。三个搜索种子不是三个独立训练重复；不能解释为跨几何泛化、正式测试或收敛证据。适配偏离和物理经济假设见论文文字“局限”。本表不拼接历史批次排名，不评价MASKCO及其repeat实验。

本轮新增训练0、求解0、验证配置0；后续计划未预约、未执行。正式测试与周期监控关闭，无提交或推送。原历史结果、失败、预算及Excel版本均保留。
'''
    (OUT / 'README.md').write_text(readme, encoding='utf-8')

    a, deep = summary['ALNS'], summary['DeepACO']
    costs = ['|方法|品质折损 U|距离 km|距离费用 U|制冷费用 U|车辆均值|', '|---|---:|---:|---:|---:|---:|']
    anytime = ['|方法|1秒净效益 U|10秒净效益 U|60秒净效益 U|', '|---|---:|---:|---:|']
    for x in summaries:
        costs.append('|' + '|'.join([x['method']] + [number(x[k]) for k in ['mean_quality_loss_U', 'mean_distance_km', 'mean_distance_cost_U', 'mean_cooling_U', 'mean_vehicles']]) + '|')
        anytime.append('|' + '|'.join([x['method']] + [number(x[k]) for k in ['mean_incumbent_1_U', 'mean_incumbent_10_U', 'mean_incumbent_60_U']]) + '|')
    recipes = ['|方法|优化器|学习率|weight decay|固定终点|', '|---|---|---:|---:|---|']
    for name in NEURAL:
        recipe = identities[name]['identity']['recipe']
        recipes.append(f'|{name}|{recipe["optimizer"]}|{recipe["lr"]}|{recipe["weight_decay"]}|epoch50，11400更新|')
    paper = r'''# 冷链路径对比方法与实验设置

## 对比方法

主比较纳入ALNS、VNS、Attention Model（AM）、POMO、DeepACO和Construct-and-Refine（CaR）六种方法，覆盖自适应大邻域搜索、邻域随机搜索、注意力构造、多起点策略优化、神经蚁群和构造后改进。方法均针对同一静态冷链净效益任务进行适配，原始客户、物理参数、硬约束和完整方案评价保持一致。

ALNS采用Wouda和Lan的开源自适应大邻域搜索库[1]，配置随机、相关和最差贡献三种移除算子，每次移除10个客户，随后使用贪心或regret-2插入修复。算子选择采用自适应轮盘赌，候选接受采用模拟退火。搜索以名义交付价值减净效益的等价损失为最小化目标，该仿射变换保持净效益排序。

VNS为本项目实现。四个随机邻域依次为客户重定位、客户交换、单条路线子段逆序和两条路线连接；重定位允许增加一条满足约束的路线。每次抽取一个邻域候选并进行严格评价，净效益严格提高时接受并回到首邻域，否则循环至下一邻域。不满足硬约束的候选不被接受。

AM采用作者的CVRP注意力编码与自回归构造网络[2]。POMO采用作者2021年重构的NEW_py_ver CVRP实现，通过不同首客户形成多起点构造，并使用实例内均值基线[3]。两者在冷链状态与合法动作集合上生成完整路线。

DeepACO使用作者CVRP图网络提供蚁群启发信息，并与基本蚁群构造和信息素更新结合[4]。冷链桥接保留包含返仓边的完整可变长度有向路径，对每条实际路径更新信息素。CaR使用作者SINGLEModel构造网络及rm_n_insert改进算子[5]，在构造方案上产生可行改进候选。四个神经方法推理均采用四起点；DeepACO对应四只蚂蚁。首次构造使用贪心动作，后续构造使用随机采样；各方法保留自身搜索机制。

## 统一业务模型与数据角色

目标为所有车辆的品质折算交付价值减距离及制冷费用：

\[
\max \Pi=P\sum_i m_iq_i-c_d\sum_r D_r-c_r\sum_r(T_r-d_r).
\]

其中，\(m_i\)为客户需求，\(q_i\)为完成交付服务时的运输品质保持率，\(D_r\)为路线距离，\(d_r\)和\(T_r\)分别为车辆出库及返仓时刻。每个客户必须恰好覆盖一次，容量、服务开始时间窗、最低交付品质和按时回仓均为硬约束。固定路序采用统一连续出库排程，独立严格评价器重新计算品质、费用和可行性。

本批使用原始100客户数据[6]，容量20000 kg，车辆数上界为100；沿用原始需求、坐标、服务时间及时间窗。主条件为main_Product1、最低品质80%、名义货值。距离费用为1 U/km，名义货值为5/3 U/kg，制冷费用为0.0972 U/(车·min)。恒温275 K下采用冻结的零阶运输品质模型，货龄从各车出库时刻计至服务完成时刻。

数据来自冻结47例数值基准的几何划分，本批限于fold0 validation角色的C2面板c205、c206、c207和c208。四个神经检查点均来自run04的固定epoch50，使用38个原train实例、三种品质速率与80%/85%两阈值组成的六条件训练面板，每轮228任务，累计11400更新。固定训练种子为1000，训练优化器配置见表1。开发求解不重新训练或挑选检查点。

表1　四个神经方法的既有训练配置。

@@RECIPES@@

## 搜索重复、计时与指标

每方法在四个开发实例上分别使用1000、1001和1002三个搜索种子，形成6×4×3＝72个求解单元。相同神经方法的三个搜索种子共用一个固定检查点。以实例×搜索种子构成12个运行块，用独立的运行顺序种子20261023预先打乱块顺序及块内方法顺序。搜索种子实际作用于Python、NumPy及Torch相应随机流；神经方法在加载模型及train r101暖机之后、正式搜索之前设置搜索状态。每单元使用新的进程、实例及路线缓存。

全部求解在同一服务器172.18.138.236的Intel Xeon Platinum 8455C共享逻辑CPU26上串行执行，Torch、OpenMP和BLAS均限制为单线程，GPU不参与本批推理。每单元60秒在线预算包含实例与特征准备、共同可行初解、候选生成与排程、严格评分及接受。模型加载和train暖机另报。只有预算内完成严格评价和接受的方案进入成绩，逾时候选不计入；最终核对与进程退出时间另列。各方法均保存1、10、60秒的可行incumbent、模型本身最好解、共同初解及最终采用来源。

设\(\Pi_{m,i,s}\)为方法\(m\)在实例\(i\)、搜索种子\(s\)的60秒净效益，则主均值为

\[
\overline\Pi_m=\frac14\sum_{i=1}^{4}\left(\frac13\sum_{s\in\{1000,1001,1002\}}\Pi_{m,i,s}\right).
\]

相对ALNS的配对差额在相同实例和搜索种子内相减，再按上述顺序汇总。搜索波动为各实例三个种子净效益的样本标准差，再对四实例等权平均，表示搜索随机性的离散程度。辅助指标为品质折损、距离、距离费用、制冷费用、车辆数、硬可行性、随时间成绩及共同初解回退比例。

## 开发结果

表2　同批四实例、三个搜索种子的开发结果。各方法均为12/12个有效且硬可行单元；差额单位为U，正值表示高于ALNS。

@@MAIN@@

ALNS的平均净效益为276288.26 U，为本批最高；VNS为276090.35 U，配对均值比ALNS低197.91 U。四个神经方法中DeepACO最高，为274459.18 U，比ALNS低1829.08 U。CaR、POMO和AM分别为273048.97、271675.08和268079.75 U。各方法的实例内搜索标准差均值在46.24—151.82 U之间，逐例差异和三个搜索种子成绩完整保留。

表3　品质折损与费用分解，均按相同实例和搜索种子等权汇总。

@@COSTS@@

DeepACO相对ALNS的品质折损减少@@QUALITY_DIFF@@ U，距离费用增加@@DISTANCE_DIFF@@ U，制冷费用增加@@COOLING_DIFF@@ U，合计净效益低1829.08 U。AM的品质折损最低，同时具有最高的路线总距离和平均车辆数，呈现品质保持与运输费用之间的取舍。这里的品质折损是价值折损，并非物理货物质量损失。

72个最终解全部满足硬约束。48个神经方法单元最终均采用各自模型最好解，24个经典方法单元最终采用搜索解，共同初解最终回退为0/72。共同初解平均净效益为263462.06 U；CaR有2个最终解来自模型原生改进，其余10个来自模型构造。模型最好解独立记录，即使低于共同初解也不会被共同初解分数替代。

表4　1、10、60秒可行incumbent净效益均值。各方法每个时点均有12个有效值；早期incumbent可以来自共同初解。

@@ANYTIME@@

## 局限

这些方法的身份为冻结冷链任务适配，不能统一称为作者原配方的完整复现。ALNS使用本项目全目标移除与修复算子，VNS是上述四邻域项目实现，不是特定论文完整VNS流程。AM采用同策略greedy baseline，未采用作者冻结rollout快照及其统计更新规则。POMO使用作者2021年重构代码并限为四起点。CaR包含既有的128次确定性train-only全净效益重定位教师，其训练不等同作者原任务联合训练；DeepACO使用全净效益奖励及完整路径信息素桥接。冷链动态状态、动作可行性、奖励及排程均属于任务适配，来源版本和配方在独立清单中固定。

三个搜索种子衡量同一权重的搜索波动，不是三个独立训练重复；50轮及硬可行性不意味着收敛。四例均属于一个C2几何开发面板，不能解释为空间独立样本、跨几何泛化或正式测试。本批只给出描述性均值、成本分解和配对效应，不进行超出冻结分析计划的显著性声明。

恒温品质动力学、线性品质价值映射和跨来源经济比例构成已冻结的数值组合模型。U为基准费用单位，不是实际市场利润；品质阈值为实验情景，不是通用食品安全法规。车辆数上界100为数学非空路线界，不表示实际拥有100辆车；未建模的启用费、工资、仓储货龄和温控变化不由本批验证。

RouteFinder尚未完成开发适配，CaDA未通过训练验收，均不进入主表；OR-Tools和PyVRP仅为距离代理控制。共享CPU负载与墙钟预算共同决定搜索完成量；同线程、同服务器不代表独占硬件。已有269份不同单元内方案的独立重放覆盖408个报告引用，它们不是独立实例数。历史批次及MASKCO结果不与本批拼接排名。

## 参考文献

[1] Wouda, N. A., & Lan, L. (2023). ALNS: a Python implementation of the adaptive large neighbourhood search metaheuristic. Journal of Open Source Software, 8(81), 5028. https://doi.org/10.21105/joss.05028

[2] Kool, W., van Hoof, H., & Welling, M. (2019). Attention, Learn to Solve Routing Problems! ICLR. https://openreview.net/forum?id=ByxBFsRqYm

[3] Kwon, Y.-D., Choo, J., Kim, B., Yoon, I., Gwon, Y., & Min, S. (2020). POMO: Policy Optimization with Multiple Optima for Reinforcement Learning. Advances in Neural Information Processing Systems, 33. https://proceedings.neurips.cc/paper/2020/hash/f231f2107df69eab0a3862d50018a9b2-Abstract.html

[4] Ye, H., Wang, J., Cao, Z., Liang, H., & Li, Y. (2023). DeepACO: Neural-enhanced Ant Systems for Combinatorial Optimization. NeurIPS. https://arxiv.org/abs/2309.14032

[5] Bi, J., Cao, Z., Zhou, J., Song, W., Wu, Y., Zhang, J., Ma, Y., & Wu, C. (2026). Towards Efficient Constraint Handling in Neural Solvers for Routing Problems. ICLR. https://openreview.net/forum?id=raDFGuQxvD

[6] SelinHulagu/vrptwq-solomon-instances，作者公开基准数据及README，固定commit 58eadb8fe16a354b29877f402d17350ce639795d。https://github.com/SelinHulagu/vrptwq-solomon-instances
'''
    for token, content in {'@@RECIPES@@': '\n'.join(recipes), '@@MAIN@@': main_table(),
            '@@COSTS@@': '\n'.join(costs), '@@ANYTIME@@': '\n'.join(anytime),
            '@@QUALITY_DIFF@@': number(a['mean_quality_loss_U'] - deep['mean_quality_loss_U']),
            '@@DISTANCE_DIFF@@': number(deep['mean_distance_cost_U'] - a['mean_distance_cost_U']),
            '@@COOLING_DIFF@@': number(deep['mean_cooling_U'] - a['mean_cooling_U'])}.items():
        paper = paper.replace(token, content)
    (OUT / '论文_对比方法与实验设置.md').write_text(paper.strip() + '\n', encoding='utf-8')

    budgets = ['|方法|第0折当前/上限|剩余|三个新训练重复×三个搜索种子需求|缺口|', '|---|---:|---:|---:|---:|']
    for name in NEURAL:
        budgets.append(f'|{name}|{used[name]}/12|{12-used[name]}|9|{max(0, used[name]+9-12)}|')
    plan = f'''# 后续评估计划

状态：仅计划，未预约、未启动。当前开发结论固定为run10六方法72单元。RF及CaDA本阶段停止追加；OR-Tools/PyVRP继续为距离代理控制。本计划不处理MASKCO或其repeat作业。

## 独立训练重复：开发阶段方案

建议四个神经方法各在四折内从头独立训练3次，形成4×4×3＝48个新权重；使用相同冻结网络/配方和每折允许的train角色，训练种子与搜索种子分开预登记。新开发训练种子尚未分配，不使用关闭中的正式101—110。现有run04检查点保持不变，run10的三个搜索种子不折算成训练重复。先对每个方法完成一个受限train-only资源计时，再在另行批准的总资源上限内训练全部重复；资源计时也需单独授权。

最终轮次规则沿用各方法现有50轮配方，三次独立重复分别从头训练，不能从run04共同父权重续训来充当独立重复。四折train数依次为38、20、9、27；每轮六条件，因此每方法三重复的训练任务数为(38+20+9+27)×6×50×3＝84600，四方法合计338400次真实更新。该数量是计划量，不是已有完成量，训练墙钟不直接套用CPU26的60秒推理吞吐。

现有run04续训控制器以fold0的228任务轮次组织，不能直接对其他折套用该固定任务表。执行前需在独立版本中对接现有冻结fold角色、按本折train实例构造六条件任务顺序，并保留原网络、学习率、优化器和恢复语义；各折每轮分别228、120、54、162任务。该工程前置尚不代表四折训练已就绪，本轮不修改或运行训练入口。

主条件开发验证使用每折原validation角色，四折实例数4、23、15、5，合计47。每权重固定三个预登记搜索种子，不按验证收益选择checkpoint。四神经方法×47实例×3训练重复×3搜索种子＝1692单元；ALNS和VNS无训练权重，各47实例×3搜索种子，合计282单元。总量1974单元，纯在线预算1974×60秒＝32.90单线程CPU小时，模型导入、train暖机、排队和报告另估；不能将1974个单元当成独立训练或几何样本。

### 额度缺口

每个新权重、搜索种子及真实源码绑定均按当前原子总账登记，不因固定配方免额。每方法每折上限仍为12，失败不退款、不改名重置。三个新权重×三个搜索种子意味着每神经方法每折9个新配置；第0折剩余额度不足：

{chr(10).join(budgets)}

第0折神经方法合计缺11个配置，故上述完整矩阵不能按现有额度直接执行。应先由用户决定是否另行授权明确、保留原账的额外额度，或缩小开发矩阵；本计划不作预算例外、不预约、不实施。其他折启动前同样需读取活动总账，不能把当前无bucket误作永久零占用。ALNS第0折11/12、VNS第0折8/12；源与配置完全相同时才能精确去重并引用run10，源入口变化须重新计额。其他折经典控制的预算按实际绑定核算，不能默认免额。

## 条件覆盖

神经训练及train-only验收覆盖slow_Product3、main_Product1、fast_Product2三速率×80%/85%两阈值，共六条件，名义货值；保留每条件的真实梯度、优势、硬可行性、方案差异与固定train面板。train诊断只用每折允许的train，不替代validation或正式测试。

若另行批准六条件全开发验证，完整矩阵为1974×6＝11844求解单元，在线197.40单线程CPU小时；包含上述主条件，非额外再加一个主条件。每神经方法每折至少9×6＝54个真实新配置，已超过12上限；不把条件变化伪装成精确重复，也不以train-only名义读取validation规避记账。因此现有额度下应优先使用train-only条件诊断，完整开发条件矩阵保持待决策状态。

经济敏感性沿用冻结计划的主品质条件、货值倍率0.5/1/2；与六个名义货值条件合并为八个不同正式条件。不能任意改成其他倍率，不能只对已有路线重新计价代替新目标下重新优化；经济敏感性使用名义货值选定权重，不按其测试结果重训。

## 正式评估：关闭且另行授权

正式入口仍为{link('冻结分析计划', ROOT / EXT / 'configs/static_delivery/publication_experiment_freeze_v1.json')}。须先完成每折资格、来源/依赖/训练配方及最终checkpoint封存，并解决历史开发可见性和验证额度；正式101—110及outer-test只有在独立授权后才启用。当前METHODS_FINAL.json十项formal_comparison_qualified全部为false。

仅计算本对比端六方法的未来规模：四神经方法×四折×十个正式训练重复＝160个从头权重。每折只在本折outer-test角色求解，四折test数5、4、23、15，合计47。按冻结计划每个重复一次配对随机求解，不额外乘run10的三个开发搜索种子；六方法×47实例×10重复＝2820单元/条件，主条件在线47.00单线程CPU小时。八条件共22560单元，在线376.00单线程CPU小时。ALNS/VNS不按神经权重数复制，四个神经方法160次训练成本及全部加载/暖机、数据准备之外的离线开销另算。

同硬件同线程执行便于描述墙钟预算，资源安排需在启动前按实际准入与负载确定；当前计划不指定可保证的训练完工时刻。等待上限、训练和求解保护、导入/暖机上限、审计/报告及磁盘预算须在实测资源计时后另行登记，不能将纯在线小时当作完整批次时限。

正式主指标沿用“组内实例平均、四几何组等权”的净效益差额，不能把run10单几何四例均值替代全基准宏平均。十重复的配对比较以每个完整重复的几何宏平均差为单位；既有三个主要比较及Holm家族不因新增六方法而改写。扩展神经对比和条件敏感性首先完整描述效应量与失败；不得在既有检验家族外事后宣称显著性，也不把四组几何或重叠训练折当作独立空间总体证据。

上述160权重、2820/22560单元仅为六方法端资源计划，不是整个研究的最终实验数，也不安排外部算法端任务。完整研究的主要比较、消融与所有权由其现行协议及相应授权决定。

## 本次交付边界

本轮只汇总已有CSV、编写方法状态和文字；新增训练0、求解0、validation配置0、路线审计0。未变更冻结模型、数据、物理参数或统计家族；未预约以上矩阵，未启动周期监控、正式测试、提交或推送。启动任何后续数值阶段前须另有明确授权与可执行预算。
'''
    (OUT / '后续评估计划.md').write_text(plan, encoding='utf-8')
    metadata.update(date='2026-10-24', current_development_baselines=METHODS,
        latest_development_study=rel(RUN / 'RESULTS.md'), final_development_delivery=rel(OUT / 'README.md'),
        final_development_manifest=rel(OUT / 'METHODS_FINAL.json'),
        current_main_results_csv=rel(OUT / 'comparison_results.csv'), current_main_workbook=rel(book),
        all_formal_comparison_qualified=False, outer_test_enabled=False)
    assert all(x['formal_comparison_qualified'] is False for x in metadata['methods'])
    metadata_path.write_text(json.dumps(metadata, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(json.dumps(dict(delivery=OUT.as_posix(), files=5, summary_passed=True,
        main_means={k: v['mean_profit_U'] for k, v in summary.items()},
        new_training=0, new_solves=0, new_validation=0), ensure_ascii=False))


if __name__ == '__main__':
    main()
