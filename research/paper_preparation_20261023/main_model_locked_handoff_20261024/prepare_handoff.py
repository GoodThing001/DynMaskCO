"""Assemble the fixed-version handoff from existing text and metadata only."""
import csv
import hashlib
import json
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
OUT = Path(__file__).resolve().parent
E = ROOT / 'C-VRP_Cold-chainVehicleRoutingProblem'
GUIDE = OUT.parent / 'main_model_next_stage_20261024'
R = E / 'results/static_delivery/fixed_adapt_repeat03_20261022'
REMOTE = R / 'remote/repeat03'
C = ROOT / 'CC_Compare/results/ten_methods_20261021'


def read(path):
    return json.loads(path.read_text(encoding='utf-8-sig'))


def ref(path):
    return path.relative_to(ROOT).as_posix()


def write(name, value):
    with (OUT / name).open('x', encoding='utf-8', newline='') as f:
        if isinstance(value, str):
            f.write(value)
        else:
            json.dump(value, f, ensure_ascii=False, indent=2)
            f.write('\n')


def table(name, rows):
    with (OUT / name).open('x', encoding='utf-8-sig', newline='') as f:
        w = csv.DictWriter(f, fieldnames=list(dict.fromkeys(k for row in rows for k in row)))
        w.writeheader()
        for row in rows:
            w.writerow({k: json.dumps(v, ensure_ascii=False) if isinstance(v, (list, dict)) else v
                        for k, v in row.items()})


def main():
    selection = read(GUIDE / 'MODEL_SELECTION.json')
    draft = read(GUIDE / 'UNIFIED_COMPARISON_DRAFT.json')
    catalog = read(R / 'checkpoint_catalog.json')['checkpoints']
    lock = read(REMOTE / 'outputs/panel/checkpoint_lock_before_evaluation.json')
    postrun = read(REMOTE / 'postrun_identity.json')
    payload = read(REMOTE / 'payload_identity.json')
    folds_path = E / 'results/static_delivery/publication_protocol_v1_preflight_20261021/geometry_folds.json'
    folds = read(folds_path)['folds']
    model = read(E / 'configs/static_delivery/publication_model_v1.json')
    protocol = read(E / 'configs/static_delivery/publication_experiment_freeze_v1.json')
    methods_file = C / 'final_dev_delivery_20261024/METHODS_FINAL.json'
    methods = {x['method']: x for x in read(methods_file)['methods']}
    comp_identity_path = C / 'run10_six_methods_dev72/source_and_checkpoint_identity.json'
    comp_identity = read(comp_identity_path)
    ledger_path = ROOT / 'CC_Compare/configs/validation_budget_global_v2.json'
    ledger = read(ledger_path)
    main_ledger_path = E / 'results/static_delivery/fixed_adapt_repeat02_20261022/validation_configuration_registry_v6.json'
    main_ledger = read(main_ledger_path)
    assert selection['cumulative_main_budget'] == [16, 5, 4, 4]
    assert [main_ledger['reserved_or_spent'][str(f)]['maskco_base'] for f in range(4)] == [16, 5, 4, 4]
    assert len(catalog) == len(lock) == 12
    assert {x['id'] for x in catalog} == {f'f{f}_r{r}' for f in range(4) for r in range(3)}

    sources = []
    for remote, identity in postrun['source_plan_registry'].items():
        local = ROOT / remote.split('/workspace/')[-1]
        if local.suffix != '.py':
            continue
        actual = hashlib.sha256(local.read_bytes()).hexdigest() if local.exists() else None
        sources.append({'path': ref(local), 'runtime_remote_path': remote,
                        'repeat03_sha256': identity['actual'], 'working_tree_sha256': actual,
                        'working_tree_status': 'SAME' if actual == identity['actual'] else 'DIFFERENT' if actual else 'MISSING',
                        'authority': ref(REMOTE / 'postrun_identity.json')})
    table('SOURCE_BINDINGS.csv', sources)
    differing = [x for x in sources if x['working_tree_status'] != 'SAME']

    checkpoints = []
    for entry in catalog:
        identity = next(x for x in selection['training_cases_and_seeds'] if x['id'] == entry['id'])
        f, repeat = identity['fold'], identity['repeat']
        expected_seed = 2000 + 100 * f + 10 * repeat
        original = E / f'results/static_delivery/fixed_adapt_{entry["origin"]}_20261022/remote/{entry["origin"]}/outputs/panel/training/{entry["id"]}/checkpoint/checkpoint.json'
        meta = read(original)
        assert entry['steps'] == meta['steps'] == 1440
        assert meta['model'] == {'variant': 'maskco_base', 'profile': 'maskco_256', 'seed': expected_seed}
        assert identity['train_seed'] == identity['mask_seed'] == entry['train_seed'] == expected_seed
        assert identity['shuffle_seed'] == expected_seed + 1
        assert meta['metadata']['seed_identity'] == identity
        assert identity['cases'] == folds[f]['train']
        assert entry['files'] == meta['files'] == lock[entry['id']]['files']
        assert entry['remote_directory'] == lock[entry['id']]['path']
        assert entry['metadata_sha256'] == lock[entry['id']]['metadata_sha256']
        assert entry['teacher_sha256'] == meta['metadata']['teacher_file_sha256'] == selection['teacher_references'][str(f)]['sha256']
        assert meta['metadata']['training_tasks'] == selection['teacher_references'][str(f)]['tasks']
        checkpoints.append({**entry, **identity, 'metadata_reference': ref(original),
                            'teacher_reference': {k: v for k, v in selection['teacher_references'][str(f)].items() if k != 'tasks'},
                            'training_task_identity_reference': ref(original) + '#metadata/training_tasks',
                            'role': 'fold_specific_train_only', 'train_precision': 'default', 'inference_precision': 'highest',
                            'endpoint_selection': 'ALL_FIXED_FINAL_1440', 'ensemble': False,
                            'local_binary_availability': 'NOT_DOWNLOADED',
                            'live_remote_availability_this_handoff': 'NOT_VERIFIED_NO_REMOTE_ACCESS',
                            'identity_basis': 'existing checkpoint metadata, combined catalog and pre-evaluation lock; binaries not loaded or rehashed'})
    write('CHECKPOINTS.json', {'status': 'ALL_TWELVE_FINAL_ENDPOINTS_RETAINED',
                              'catalog_reference': ref(R / 'checkpoint_catalog.json'),
                              'pre_evaluation_lock_reference': ref(REMOTE / 'outputs/panel/checkpoint_lock_before_evaluation.json'),
                              'checkpoint_count': 12, 'successful_updates_sum': 17280,
                              'weight_and_optimizer_files_remote_only': 24, 'checkpoints': checkpoints})

    evidence = [
        ('method_selection', ref(GUIDE / 'MODEL_SELECTION.json'), 'Fixed recipe, architecture and selection of all twelve endpoints'),
        ('runtime_source_identity', ref(REMOTE / 'postrun_identity.json'), 'Existing PASS; 19 Python files compared to current working tree only'),
        ('runtime_base_snapshot', ref(REMOTE / 'payload.zip'), 'Actual payload source archive; do not use a new working-tree assembly implicitly'),
        ('runtime_delta_snapshot', ref(REMOTE / 'code_delta.zip'), 'Applied continuation delta; recorded postrun bytes are authoritative'),
        ('runtime_payload_manifest', ref(REMOTE / 'payload_identity.json'), 'Existing source, evaluator and business-model identities'),
        ('checkpoints', ref(R / 'checkpoint_catalog.json'), 'Twelve checkpoint original paths and existing digests'),
        ('training_stages', ref(R / 'training_stage_summary.csv'), 'Exact update count, roots/mask/shuffle, teacher exposure, phases and cache hits'),
        ('resource_runtime', ref(REMOTE / 'outputs/panel/resources.json'), 'Observed dependencies, backend and CPU affinity'),
        ('repeat03_result', ref(R / 'RESULTS.md'), '705-cell conditional repeated panel; distinct from run10'),
        ('independent_audit', ref(REMOTE / 'outputs/panel/independent_verification.json'), 'Existing PASS_FULL_705; 60128 incumbent recalculations; not repeated here'),
        ('business_model', ref(E / 'configs/static_delivery/publication_model_v1.json'), 'Units, objective, quality/value and all hard constraints'),
        ('formal_analysis', ref(E / 'configs/static_delivery/publication_experiment_freeze_v1.json'), 'Unchanged formal methods and three-contrast Holm family'),
        ('geometry_roles', ref(folds_path), 'Four role rotations and complete original cases'),
        ('main_budget', ref(main_ledger_path), 'Original 16/5/4/4; no reservation or refund this delivery'),
        ('comparator_methods', ref(methods_file), 'Six read-only development identities; formal qualification false'),
        ('comparator_checkpoints_sources', ref(comp_identity_path), 'run10 original configuration/source/weight binding'),
        ('comparator_active_budget', ref(ledger_path), 'Read-only current parent-lineage totals; no new entries'),
        ('comparator_result', ref(C / 'final_dev_delivery_20261024/comparison_results.csv'), 'Only run10 C2/CPU/search1000-1002 descriptive panel'),
    ]
    table('EVIDENCE.csv', [{'id': a, 'reference': b, 'supports': c} for a, b, c in evidence])

    evaluator_refs = {k: v for k, v in payload['manifest'].items()
                      if k.endswith(('publication_model_v1.py', 'publication_model_v1_strict.py', 'publication_model_v1.json', 'geometry_folds.json', 'project_paths.py'))}
    final = {
        'date': '2026-10-24', 'version_id': 'MASKCO_STATIC_COLDCHAIN_FIXED_ADAPT_HANDOFF_V1',
        'status': 'DEVELOPMENT_VERSION_LOCKED_FOR_HANDOFF', 'method': 'maskco_base',
        'method_identity': 'MASKCO静态冷链任务适配', 'independent_improvement_established': False,
        'full_author_reproduction': False, 'formal_comparison_qualified': False,
        'algorithm_changes': 0, 'source_authority': ref(REMOTE / 'postrun_identity.json'),
        'source_base_archive': ref(REMOTE / 'payload.zip'), 'source_delta_archive': ref(REMOTE / 'code_delta.zip'),
        'runtime_source_bindings': 'SOURCE_BINDINGS.csv', 'working_tree_differences': differing,
        'business': {'protocol': model['protocol_id'], 'model_reference': ref(E / 'configs/static_delivery/publication_model_v1.json'),
                     'objective': 'max U = sum_routes sum_customers(P*m_i*q_i_at_service_completion) - distance_U_per_km*total_distance - refrigeration_U_per_vehicle_min*sum_route_dispatch_to_return_minutes',
                     'quality_formula': model['quality']['formula'], 'units': model['units'],
                     'hard_constraints': ['all original 100 customers exactly once', 'capacity <=20000 kg per nonempty route',
                                          'service-start customer windows', 'completion retention >= configured threshold',
                                          'continuous waiting and canonical latest feasible dispatch', 'return within original depot window',
                                          'at most 100 nonempty single-tour vehicle routes; no splits'],
                     'main_condition': draft['condition'], 'model_limits': model['limits'],
                     'price_U_per_kg': model['money']['reference_value_U_per_kg'],
                     'distance_U_per_km': model['money']['distance_U_per_km'],
                     'refrigeration_U_per_vehicle_min': model['money']['refrigeration']['cost_U_per_vehicle_min'],
                     'common_fixed_costs_excluded': model['money']['purchase_fixed_overhead_driver_wages']},
        'architecture': selection['architecture'], 'recipe': selection['recipe'],
        'input': {'feature_schema': 'static-profit-maskco-features-v0-16channels-partial-only',
                  'features': 'original problem attributes and visible indicators; visible partial-route adjacency; no hidden teacher positions or service timestamps',
                  'heatmap': 'single forward per reconstruction, symmetric adjacency scores for position shortlisting'},
        'training': {'batch_size': 1, 'mask_customers': 20, 'steps_each': 1440, 'models': 12,
                     'loss': 'original customer-row mean cross entropy', 'optimizer': 'AdamW',
                     'learning_rate': 1e-4, 'weight_decay': 1e-4, 'clip_global_norm': 1,
                     'root_seed_rule': '2000+100*fold+10*repeat', 'mask_seed': 'root', 'shuffle_seed': 'root+1',
                     'train_precision': 'default', 'selection': 'all twelve final1440 endpoints; no ranking or online ensemble',
                     'teacher_conditions': [{'profile': p, 'minimum_quality': q, 'value_multiplier': 1}
                                            for p in ['slow_Product3', 'main_Product1', 'fast_Product2'] for q in [.8, .85]],
                     'teacher_references': {k: {a: b for a, b in v.items() if a != 'tasks'} for k, v in selection['teacher_references'].items()},
                     'fold_roles': folds, 'fold_train_case_counts': [len(f['train']) for f in folds],
                     'fold_teacher_counts': [228, 120, 54, 162], 'checkpoint_manifest': 'CHECKPOINTS.json'},
        'search': {'predictor': 'compiled', 'precision': 'highest', 'remove': 10, 'topk': 8,
                   'repair': 'vectorized exact net-benefit regret2 plus legal singleton insertion',
                   'extra_all_position_fallback': False, 'acceptance': 'strict net benefit improvement EPS1e-7',
                   'best_solution': 'independent complete-route audit before admission', 'max_iterations': 1000000,
                   'historical_search_seeds': [3000, 3001, 3002]},
        'timing': {'online_seconds': 60, 'incumbent_endpoints_seconds': [1, 10, 60],
                   'included': ['online initialization', 'features', 'transfers', 'forward and synchronization', 'shortlist and exact repair', 'independent audit before acceptance'],
                   'separate': ['model import/loading', 'fold-train-only warmup/JIT', 'last unfinished operation/overrun', 'closing audit', 'process/export', 'queue'],
                   'admission': 'only feasible audited candidate completed by endpoint; late work never improves credited result',
                   'evidence': ref(R / 'RESULTS.md')},
        'observed_resources': {'cpu': 'Intel Xeon Platinum 8455C', 'gpu': 'RTX5090 shared GPU0',
                               'gpu_uuid': 'GPU-923b857e-1d9c-df7c-6ce1-1f4518cbcf84',
                               'repeat02_training_cpu': 9, 'repeat03_training_search_cpu': 18,
                               'threads': 1, 'compile_prepare_cpu_count_max': 4,
                               'whole_pipeline_single_CPU_claim': False,
                               'runtime': selection['actual_repeat03_runtime'],
                               'jax_memory_fraction': .125, 'jax_preallocate': False,
                               'cost_reference': ref(R / 'batch_costs.csv')},
        'historical_evaluation': {'repeat03': {'cells': 705, 'models': 12, 'audit': 'PASS_FULL_705', 'audited_incumbents': 60128,
                                               'primary_geometry_macro_MASKCO_minus_ALNS_U': selection['reported_primary_delta_U'],
                                               'reference': ref(R / 'RESULTS.md')},
                                  'run10': {'cells': 72, 'geometry': 'C2', 'CPU_only': True, 'seeds': [1000, 1001, 1002],
                                            'reference': ref(C / 'final_dev_delivery_20261024/README.md')},
                                  'combine_historical_rankings': False,
                                  'visibility': 'all four geometries historically development-visible; not unseen spatial generalization'},
        'existing_evaluator_and_layout_identities': evaluator_refs,
        'qualification_gaps': ['CPU-only MASKCO semantics, precision/rank boundaries and load/JIT cost NOT_VERIFIED',
                               '108-cell exact budget admission not approved or registered',
                               'modified_MaskCO and objective_adapted_MaskCO lack distinct treatments',
                               'comparator formal qualifications false; learned comparator weights only fold0 and one training seed',
                               'live remote binary availability NOT_VERIFIED this documentary handoff; 24 large files not downloaded'],
        'budget': {'main_cumulative_by_fold': [16, 5, 4, 4], 'new_registration': 0, 'new_reservation': 0},
        'closures': {'m1': 'STOP', 'WM': 'STOP', 'refresh': 'STOP', 'teacher4': 'STOP',
                     'preference_collection': 'STOP_COLLECTION_V1', 'preference_training': 'NOT_TRAINED',
                     'D_F': 'NO_CONTINUATION', 'GVNS': 'NO_FURTHER_PERFORMANCE_ITERATION',
                     'economic_phaseA': 'COMPLETED_SEPARATE_DIAGNOSTIC_NO_RERUN', 'economic_phaseB': 'NOT_AUTHORIZED',
                     'formal_seeds_101_110': 'CLOSED', 'outer_test': 'CLOSED', 'monitor': 'PAUSED'},
        'execution': {'new_training': 0, 'forward_calls': 0, 'route_search': 0, 'performance_tests': 0,
                      'large_binary_reads': 0, 'remote_access': 0, 'gpu_hours': 0,
                      'active_access_policy_created': False, 'protocol_modified': False,
                      'comparator_files_modified': False, 'commit': False, 'push': False}}
    write('METHOD_FINAL.json', final)

    bindings, budgets = {}, []
    ordered_methods = ['maskco_base', 'ALNS', 'VNS', 'AttentionModel', 'POMO', 'DeepACO', 'CaR']
    for method in ordered_methods[1:]:
        m = methods[method]
        configurations = {}
        for seed in [1000, 1001, 1002]:
            p = ROOT / m['runtime_binding_reference'][str(seed)]
            config, receipt = read(p), read(p.with_name('receipt.json'))
            assert config['method'] == method and config['seed'] == seed and config['fold'] == 0
            assert config['checkpoint_sha256'] == comp_identity[method]['checkpoint_sha256']
            configurations[str(seed)] = {'reference': ref(p), 'receipt_reference': ref(p.with_name('receipt.json')),
                                         'historical_configuration_id': receipt['configuration_id'],
                                         'configuration_except_source_map': {k: v for k, v in config.items() if k != 'source'},
                                         'source_identity_reference': ref(comp_identity_path) + '#' + method,
                                         'source_configuration_is_authoritative': True}
        bindings[method] = {'parent_lineage': method, 'formal_comparison_qualified': False,
                             'development_qualification': m['final_status'],
                             'mechanism': m['implementation_description'], 'author_source': m['author_source'],
                             'author_deviation': m['author_deviation'], 'training': m['training'],
                             'inference': m['inference'], 'search_recipe': m.get('search_recipe'),
                             'checkpoint_sha256': comp_identity[method]['checkpoint_sha256'],
                             'source_snapshot_reference': ref(C / 'run10_six_methods_dev72/source'),
                             'bindings': configurations}
        bucket = ledger['buckets'][method + '|0']
        used = max(bucket.get('legacy_floor', 0), len(bucket.get('legacy', {}))) + len(bucket.get('reservations', {}))
        budgets.append({'method': method, 'parent_lineage': method, 'fold': 0, 'current_total': used,
                        'cap_or_exception_total': ledger['cap'], 'remaining_under_current_cap': ledger['cap'] - used,
                        'proposed_solve_units': 12, 'proposed_checkpoint_bindings': 1 if m['training']['checkpoint'] else 0,
                        'search_seeds': '1000/1001/1002', 'exact_config_bindings_to_reconcile': 3,
                        'requested_new_configuration_count': 'NOT_VERIFIED_PENDING_EXACT_SOURCE_BINDING',
                        'admission': 'APPLICATION_ONLY_NO_RESERVATION', 'ledger_reference': ref(ledger_path),
                        'treatment': 'exact unchanged run10 binding may deduplicate only under original ledger; changed source/condition/weight requires new accounting; no exemption asserted'})
    write('COMPARATOR_BINDINGS.json', {'status': 'READ_ONLY_EXISTING_DELIVERY', 'reference': ref(methods_file),
                                       'source_and_checkpoint_reference': ref(comp_identity_path), 'methods': bindings})
    budgets.insert(0, {'method': 'maskco_base', 'parent_lineage': 'maskco_base', 'fold': 0, 'current_total': 16,
                       'cap_or_exception_total': 16, 'remaining_under_current_cap': 0,
                       'proposed_solve_units': 36, 'proposed_checkpoint_bindings': 3,
                       'search_seeds': '1000/1001/1002', 'exact_config_bindings_to_reconcile': 9,
                       'requested_new_configuration_count': 'NOT_VERIFIED_PENDING_APPROVED_COUNTING_RULE',
                       'admission': 'APPLICATION_ONLY_NO_RESERVATION', 'ledger_reference': ref(main_ledger_path),
                       'treatment': 'CPU backend and new search seeds outside repeat03 authorization; conservatively request capacity for all 9 exact bindings until explicit repeat/dedup rule; not a grant of 9 configurations'})
    table('BUDGET_APPLICATION.csv', budgets)

    cells = []
    blocks = []
    for block, case_seed in enumerate((case, seed) for case in ['c205', 'c206', 'c207', 'c208'] for seed in [1000, 1001, 1002]):
        case, seed = case_seed
        members = [x for x in draft['cells'] if x['case'] == case and x['search_seed'] == seed]
        assert len(members) == 9
        shift = block % 9
        members = members[shift:] + members[:shift]
        blocks.append({'block': block + 1, 'case': case, 'seed': seed, 'order': [x['unit_id'] for x in members]})
        for within, item in enumerate(members, 1):
            method = item['method']
            cp = next((x for x in checkpoints if x['id'] == item.get('checkpoint_id')), None)
            b = bindings.get(method)
            x = {**item, 'sequence': len(cells) + 1, 'block': block + 1, 'within_block': within,
                 'parent_lineage': method, 'status': 'DRAFT_NOT_ACTIVE', 'execution_authorized': False,
                 'budget_reserved': False, 'formal_comparison_qualified': False, 'condition': draft['condition'],
                 'backend': 'cpu', 'threads': 1, 'GPU': False, 'online_budget_seconds': 60,
                 'source_identity_reference': final['source_authority'] if cp else ref(comp_identity_path) + '#' + method,
                 'configuration_reference': ('METHOD_FINAL.json#search' if cp else b['bindings'][str(seed)]['reference']),
                 'historical_configuration_id': None if cp else b['bindings'][str(seed)]['historical_configuration_id'],
                 'checkpoint_sha256': cp['files']['weights.npz'] if cp else b['checkpoint_sha256'],
                 'checkpoint_remote': cp['remote_directory'] if cp else methods[method]['training'].get('remote_checkpoint'),
                 'qualification_status': 'NOT_READY_CPU_QUALIFICATION_UNVERIFIED' if cp else 'EXISTING_CPU_DEVELOPMENT_DELIVERY_NEW_BATCH_BUDGET_PENDING',
                 'budget_application_reference': 'BUDGET_APPLICATION.csv#' + method}
            assert item['fold'] == 0 and item['role'] == 'validation' and case in folds[0]['validation']
            cells.append(x)
    counts = dict(Counter(x['method'] for x in cells))
    assert len(cells) == len({x['unit_id'] for x in cells}) == 108
    assert counts == {'maskco_base': 36, **{m: 12 for m in ordered_methods[1:]}}
    proposal = {k: v for k, v in draft.items() if k != 'cells'}
    proposal.update({'status': 'DRAFT_NOT_ACTIVE', 'execution_authorized': False, 'budget_reserved': False,
                     'parent_draft': ref(GUIDE / 'UNIFIED_COMPARISON_DRAFT.json'), 'counts': counts,
                     'balanced_order': blocks, 'cells': cells, 'new_budget_registration': 0,
                     'cpu_qualification_status': 'NOT_VERIFIED_NOT_AUTHORIZED',
                     'formal_comparison_qualified': False, 'executable_entry': None,
                     'order_rule': '12 case-major/seed-minor blocks; base nine-arm order from supplied draft, left rotate by zero-based block modulo 9; no outcome-based changes'})
    write('UNIFIED_COMPARISON_108_DRAFT.json', proposal)
    table('UNIFIED_COMPARISON_108_DRAFT.csv', cells)

    write('FORMAL_GAPS.md', '''# 正式评估与执行前缺口

开发版本已锁定，`formal_comparison_qualified=false`。现行冻结合同及三个主要比较与Holm家族保持原样。

|事项|现有证据|仍需决定或核验|
|---|---|---|
|方法身份|基础MASKCO冷链适配，12份固定终点|modified_MaskCO与objective_adapted_MaskCO目前无独立处理对象；正式比较未就绪。若转为适配计算研究，需另行批准具体协议修订，不能用同一模型列两臂或事后改检验家族|
|统一CPU执行|六对照有run10 CPU开发交付，主模型有CUDA repeat03证据|主模型CPU语义、精度/排序边界、加载/JIT及资源资格NOT_VERIFIED；限量前置计划也未启用|
|108项准入|逐单元来源和原配置、权重、种子已列明|各父谱系精确绑定及预算申请需独立批准；主模型fold0 16项已占满，无自动额度；对照不能借主模型例外增额|
|对比端源码组装|原run10 source_and_checkpoint_identity及configuration保存|历史入口路径不是当前活动入口保证；后续组装需解析原快照及只读路径，不能直接混用当前工作目录或默改RF/CaDA|
|检查点存储|原catalog与运行前锁有12份身份，24件权重/优化器原路径|本轮未远程访问、下载或加载；当前服务器在线可达性和字节可用性NOT_VERIFIED，不能称本地完整备份|
|训练随机性|主模型每折3独立训练终点；四神经对照各fold0单一历史权重|108项只描述固定权重条件下结果；3搜索种子不是3训练重复，不支持训练随机性上的公平优胜检验|
|跨折与数据可见性|四几何均历史开发可见；C2在fold0验证、fold1测试，其余同样轮换|角色门禁不恢复未见身份；四神经对照不能套用fold0权重评价其他折；需另行准备对应折训练及额度|
|正式重复|101—110和outer-test关闭|原合同每折/正式重复从头训练及正式检查点锁尚未启用；12开发权重不能改标签充当正式重复|
|统计家族|冻结三比较、十独立重复级全四折宏差、精确双侧符号检验和Holm α=.05|不取消无处理对象比较、不替换为其他算法、不增加显著性家族；扩展神经对照仅预声明描述性差额|
|基线身份|原VNS为四邻域随机严格改善；ALNS为固定同目标库适配|不追加强VNS/GVNS或SOTA资格；六对照formal资格均false|

## 允许的推断

repeat03与run10分别保留各自硬件、训练/搜索重复、实例及计时身份。前者是四个历史可见几何的条件性重复观察，后者是C2四例固定对照权重的CPU开发比较，不能拼成统一排名。

拟108项只用于同次全CPU固定版本C2描述性对齐。主模型先平均三权重，再平均搜索种子及四实例；经典记录及四神经单权重不复制为三训练样本。主要描述差额为MASKCO−ALNS；完整报告其他方法差额、1/10/60秒、成本、车辆、可行性、失败及缺失，不按结果挑权重。任何主单元失败停止后续启动，缺失不填0。

本交接新增训练、前向、搜索、性能测试、validation配置及预算预留均0。监控PAUSED，正式测试关闭。
''')
    write('CPU_QUALIFICATION_DRAFT.md', '''# 限量CPU前置资格方案草案

状态：DRAFT_NOT_ACTIVE，执行未授权；不属于本轮数值工作。它不是108项矩阵的性能试跑，也不取得validation额度。

## 拟议范围与上限

只读repeat03实际源码与f0_r0/f0_r1/f0_r2原1440终点。在单一预先指定fold0/train原实例r101上，从已有合法教师固定取首个mask20输入；只用问题属性和可见结构，不读取validation或outer-test。启用前另写逐阶段权限及输出目录，固定输入与三权重清单；不按结果更换输入或模型。

拟在run10服务器同型号CPU、同一逻辑CPU、线程1、GPU禁用下逐权重加载及编译：每权重加载/JIT最多300秒；每权重仅一次计量前向，共3次，不以增加前向改善时长。检查输出形状、有限值、精度设置、同步及稳定排序/平分口径；不重建完整路线、不调用搜索、不更新权重。若底层编译导致上限不足即停，不降精度或扩大CPU数。

跨后端数值等价尚无对应输入的既有CUDA输出。若需要GPU对照，须在启用该草案前单独明确授权同输入3次CUDA前向、单CPU加共享GPU、每权重最多120秒；本草案不将其视为已包含的免费权限。只比较固定输出及top8排序差异，不运行路线求解。没有这一对照时只可称CPU可执行性检查，不能称跨后端排序等价。

CPU准备/导出预留300秒；上述CPU部分总保护1200秒（20 CPU分钟）。计入拟108项外层4 CPU小时容量的前置预留，不与1.80小时在线时长相加后再重复计费。实际时间、编译峰值/加载和缓存命中必须单列；4 CPU小时只是资源申请，不能保证足够。内存、磁盘和GPU可用量须按另批实际环境确定，当前NOT_VERIFIED。

## 准入和停止

只有模型/输入/范围正确、三权重CPU加载及固定前向完成、无非有限值、精度/排序边界明确、预算账与源快照组装获批，才可提出108项执行申请；前向完成本身不批准矩阵。任何阶段失败停止，零自动重试，不追加输入、种子或精度网格。

若CPU输出与CUDA排序有差异，逐项记录，不宣称同等性能，不临时切GPU填表；先提交独立硬件/协议修订草案。以上全部只为待审批规格，本轮没有执行。
''')
    write('BUDGET_APPLICATION.md', '''# 统一比较预算申请材料

状态：APPLICATION_ONLY。未登记、未预留、未上传、未启动。

拟议108项：maskco_base三份fold0权重各4实例×3搜索=36；ALNS、原VNS、AM、POMO、DeepACO、CaR各12，共72。全部拟CPU单线程60秒，纯在线6480秒=1.80 CPU小时，外层拟4 CPU小时（14400秒，含前置资格、加载/JIT、进程、审计和导出预留）。无新训练；实际总时长与内存尚未测量。资源排队、在线成绩及离线开销分开，不把容量当实测。

逐方法账目与申请见BUDGET_APPLICATION.csv。基础累计16/5/4/4保持；fold0没有可自动使用的余额。本次CPU后端、新搜索种子1000—1002和三既有权重共9个精确绑定，需先明确批准重复/去重规则及必要例外；保守申请容量覆盖全部9绑定，不代表已增加9项预算，更不把36单元视为36配置。

六对照活动账只读核对：ALNS11/12、VNS8/12、AM/POMO/DeepACO各6/12、CaR5/12，与交付快照一致。每方法3个run10原配置的源码、权重、条件、种子及收据见COMPARATOR_BINDINGS.json。完全相同绑定是否可重复须沿原账规则处理；新的运行批次不等于新的配置，但改源码组装也不能自动免额。若三个经典配置均变为新配置，ALNS仅余1而需求3将缺2；VNS余4；神经对照余6/6/6/7足以容纳3只是一项条件性容量判断，未作登记。

申请分两步：另行授权限量train-only CPU资格与原快照路径组装；通过后再批准精确预算绑定和108单元同批执行。任何一次批准均不能自动打开正式测试、重训、扩折或恢复STOP候选。RF/CaDA及其他CC_Compare文件保持只读。
''')

    cp_rows = '\n'.join(f'|{x["id"]}|{x["origin"]}|{x["train_seed"]}/{x["shuffle_seed"]}|1440|{len(x["cases"])}|{x["teacher_reference"]["count"]}|' for x in checkpoints)
    write('README.md', f'''# 固定MASKCO冷链适配版：开发收口与统一比较交接

2026-10-24｜**DEVELOPMENT_VERSION_LOCKED_FOR_HANDOFF**｜`formal_comparison_qualified=false`

交付方法是**MASKCO静态冷链任务适配（maskco_base）**。固定repeat03实际实现、配方和全部12份1440步终点，不以超过ALNS作为开发收口条件。尚无已成立的独立改进方法。

## 交付入口

|材料|内容|
|---|---|
|[METHOD_FINAL.json](METHOD_FINAL.json)|目标、硬约束、模型输入、配方、实际源码、依赖、计时及资格边界|
|[CHECKPOINTS.json](CHECKPOINTS.json)|12份终点的远端原目录、既有SHA、元数据、训练角色、教师及种子|
|[SOURCE_BINDINGS.csv](SOURCE_BINDINGS.csv)|repeat03记录的19份Python源码与工作区身份；本轮全部一致|
|[EVIDENCE.csv](EVIDENCE.csv)|逐项事实的原件引用，不重复已有全量审计|
|[COMPARATOR_BINDINGS.json](COMPARATOR_BINDINGS.json)|六对照原配置、父谱系、固定权重、作者差异及原生机制|
|[108项JSON](UNIFIED_COMPARISON_108_DRAFT.json) / [CSV](UNIFIED_COMPARISON_108_DRAFT.csv)|108个独立列项及12区组循环平衡顺序，全为DRAFT_NOT_ACTIVE|
|[预算申请](BUDGET_APPLICATION.md) / [逐方法表](BUDGET_APPLICATION.csv)|额度、精确绑定及算力申请，未登记或预留|
|[CPU资格草案](CPU_QUALIFICATION_DRAFT.md)|有限train-only前置规格，未执行、未授权|
|[正式评估缺口](FORMAL_GAPS.md)|方法处理对象、CPU资格、预算、训练随机性及统计协议待决事项|

## 方法与训练锁定

目标为全部车辆品质折算交付价值减距离费、制冷费，单位U。原100客户、20吨、至多100非空路线；覆盖、容量、服务开始时窗、完成品质、连续等待及回仓均按冻结评价器处理。U是文献比值校准的数值基准单位，不是实测商业利润。完整公式、单位、来源和限制引用METHOD_FINAL。

maskco_256：16编码层、6解码层、256维、8头、19127808参数；batch1，mask20，客户行平均CE，AdamW lr/wd=1e-4、clip1、default训练。推理compiled/highest；每次移除10客户，单次热图top8，vectorized真实净效益regret2及合法singleton，不加全位置回退；严格改善EPS1e-7。神经输入仅用问题属性和可见部分路线。

根种子2000+100×fold+10×repeat，mask等于根、shuffle根+1。全部12终点保留，不按成绩选择、不挑中间点、不做在线集成。

|模型|来源|根/mask种子 / shuffle|更新|train实例|教师|
|---|---|---|---:|---:|---:|
{cp_rows}

原权重和优化器共24件大文件仍按既有清单指向远端；本地仅有元数据与既有摘要，本轮未下载、加载或实时检查服务器。各折六条件教师及角色见CHECKPOINTS，不使用其他折权重替换。

## 源码与资源身份

以repeat03 `postrun_identity.json`及payload.zip＋code_delta.zip为实现权威。19份记录的Python源码与当前工作区一致；本轮只做该有限身份关联。独立评价器和业务配置引用既有payload身份及已完成审计，不重新扫描全仓或冻结72项。

已验证资源为Xeon Platinum8455C、共享RTX5090 GPU0。repeat02训练CPU9；repeat03训练/求解CPU18、线程1，编译准备最多4个逻辑CPU另报。JAX/jaxlib0.6.2、Flax0.10.4、Optax0.2.4、NumPy2.2.6、psutil7.2.1，default训练/highest推理。不是全流程单CPU证据。

60秒计入初始化、特征、传输、前向同步、排序/修复和接受前独立审计；加载、train暖机/JIT、越界、收尾、进程/导出、排队分别披露。1/10/60秒只接受预算内完成审计的incumbent。

## 已有证据的分层

repeat03：12模型、705单元、60128有效incumbent既有独立重算通过；几何宏平均MASKCO−ALNS为−119.0165U，对原VNS为+120.4977U。三训练重复与三搜索重复分层，四几何均已开发可见。

run10：六对照、C2四例、搜索1000/1001/1002、CPU26单线程，四神经对照各一份run04 epoch50权重。它与repeat03的硬件、训练重复及搜索种子不同，不拼成七方法排名。VNS保留四邻域随机搜索身份，不补强VNS/GVNS标签。

## 唯一待申请的统一比较

fold0 validation c205—c208，main_Product1/0.8/名义价值，搜索1000/1001/1002。主模型三权重36项，六对照72项；共同拟CPU单线程60秒，新训练0。108项已逐一绑定原配置、权重、父谱系与资格，12个实例×种子区组采用九臂循环平衡顺序。拟在线1.80 CPU小时、外层4 CPU小时仅为待审批容量。

主模型CPU资格NOT_VERIFIED，预算未预约。现行基础16/5/4/4保留，各对照按自身账；不以新名称或复用权重取得免费额度。主模型平均三权重后再按搜索及实例汇总，对照不复制为三训练样本。该方案即使获批也仅支持固定C2条件性描述，不是正式测试。

## 正式评估边界

冻结协议仍声明modified_MaskCO对基础适配、ALNS、VNS三个主要比较及原Holm家族；目前modified与基础适配没有不同处理对象，正式未就绪。另需CPU资格、精确预算准入、对比折别权重/训练重复及历史可见性处理。未核实的服务器在线可用性、CPU跨后端排序和资源时长均列NOT_VERIFIED；不据此补实验。

本轮算法改动、训练、前向、搜索、性能测试、新预算登记均0。STOP和偏好NOT_TRAINED保留，GVNS不追加，经济阶段A为独立已完成诊断、不作为本次前置；阶段B未授权。正式101—110、outer-test、监控、提交及推送保持关闭。材料交付后结束。

材料可由本目录prepare_handoff.py从原元数据生成；该脚本只导入Python标准库，输出采用新建模式。已存在交付无需重建；任何未来重建都应另用新目录，原件不覆盖。
''')
    print(json.dumps({'status': final['status'], 'checkpoints': len(checkpoints), 'source_python_files': len(sources),
                      'source_differences': len(differing), 'draft_cells': len(cells), 'counts': counts,
                      'budget_registration': 0, 'numeric_experiments': 0}, ensure_ascii=False))


if __name__ == '__main__':
    main()
