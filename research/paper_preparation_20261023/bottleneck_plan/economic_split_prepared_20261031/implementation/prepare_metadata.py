"""Prepare disabled matrices and budget arithmetic from saved metadata; no solver imports."""
from collections import Counter
import csv
import json
import math
from pathlib import Path
import zipfile


OUT = Path(__file__).resolve().parents[1]
ROOT = next(p for p in OUT.parents if (p / 'AGENTS.md').is_file())
EXT = ROOT / 'C-VRP_Cold-chainVehicleRoutingProblem'
RESULTS = EXT / 'results/static_delivery'
MIB = 1024 ** 2


def read(path):
    return json.loads(Path(path).read_text(encoding='utf-8-sig'))


def save(name, value):
    with (OUT / name).open('x', encoding='utf-8', newline='\n') as f:
        json.dump(value, f, ensure_ascii=False, allow_nan=False, indent=2)
        f.write('\n')


def csv_save(name, rows):
    with (OUT / name).open('x', encoding='utf-8-sig', newline='') as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def metadata():
    method_path = ROOT / 'research/paper_preparation_20261023/main_model_locked_handoff_20261024/METHOD_FINAL.json'
    method = read(method_path)
    folds = read(RESULTS / 'publication_protocol_v1_preflight_20261021/geometry_folds.json')['folds']
    manifest = read(RESULTS / 'publication_protocol_v1_preflight_20261021/dataset_manifest.json')
    files = {r['name']: r for r in manifest['files']}
    catalog = read(RESULTS / 'fixed_adapt_repeat03_20261022/checkpoint_catalog.json')['checkpoints']
    checkpoints = {r['id']: r for r in catalog}
    names = {'77291a9feec063054ac528a9cadfd35a95b3f0b56ae4945853c7969e46dc6b8f': 'C1',
             'a11fa7645e0af49715654c1997a52653c838e9f2febafffacd4e6124a22c0f8b': 'C2',
             'a7bbeeb04d345d13ad57759daab80b6bc067c6c7a3e5093bfcccc9c0b1fd4346': 'R',
             'a939a385528ec731cbd83803ec5eb3943ca6122a3bb0b40e8cfdc16acba6058b': 'RC'}
    source_review = []
    for key in ('source_base_archive', 'source_delta_archive'):
        with zipfile.ZipFile(ROOT / method[key]) as archive:
            for member in archive.namelist():
                if member.endswith(('/timed_search.py', '/profit_search.py',
                                    '/publication_model_v1.py', '/publication_model_v1_strict.py')):
                    offset = member.find('C-VRP_Cold-chainVehicleRoutingProblem/')
                    if offset >= 0:
                        target = ROOT / member[offset:]
                        equal = target.read_bytes() == archive.read(member)
                        if not equal:
                            raise ValueError('frozen numerical source differs: ' + member)
                        source_review.append(dict(source=member, archive=method[key],
                                                  bytes_equal=True, new_hash_created=False))
    assert len(source_review) == 4
    for fold in folds:
        for repeat in range(3):
            cid = f'f{fold["fold"]}_r{repeat}'
            record = checkpoints[cid]
            origin = record['origin']
            batch = 'fixed_adapt_repeat02_20261022' if origin == 'repeat02' else 'fixed_adapt_repeat03_20261022'
            path = RESULTS / batch / 'remote' / origin / 'outputs/panel/training' / cid / 'checkpoint/checkpoint.json'
            model = read(path)
            tasks = model['metadata']['training_tasks']
            if (model['steps'] != 1440 or record['steps'] != 1440 or
                    model['model']['seed'] != record['train_seed'] or
                    {t['case'] for t in tasks} != set(fold['train']) or
                    any(t['role'] != 'train' or t['fold'] != fold['fold'] for t in tasks)):
                raise ValueError('checkpoint role/endpoint mismatch: ' + cid)
            record['local_metadata'] = path.as_posix()

    all_rows = []
    def row(stage, case, fold, role, seed, arm, repeat, block, order):
        source = files[case]
        if not source['eligible'] or case not in folds[fold][role]:
            raise ValueError('case/role mismatch')
        checkpoint = checkpoints[f'f{fold}_r{repeat}'] if arm != 'ALNS' else None
        return dict(order=order, stage=stage, block=block,
             id=f'{stage}_{case}_{seed}_{arm}' + (f'_r{repeat}' if checkpoint else ''),
             case=case, geometry=names[source['geometry_sha256']],
             geometry_id=source['geometry_sha256'], fold=fold, role=role,
             historical_role='fold_train' if stage == 'A' else 'repeat03_fold_validation',
             arm=arm, search_seed=seed, training_repeat=repeat if checkpoint else '',
             checkpoint_id=f'f{fold}_r{repeat}' if checkpoint else 'NOT_APPLICABLE',
             training_seed=checkpoint['train_seed'] if checkpoint else 'NOT_APPLICABLE',
             checkpoint_steps=1440 if checkpoint else 'NOT_APPLICABLE',
             checkpoint_directory=checkpoint['remote_directory'] if checkpoint else 'NOT_APPLICABLE',
             checkpoint_metadata=checkpoint['local_metadata'] if checkpoint else 'NOT_APPLICABLE',
             source_instance=(EXT / source['path']).as_posix(),
             profile='main_Product1', minimum_quality=.8, value_multiplier=1,
             online_seconds=60, outer_seconds=75, maximum_split_triggers=0 if arm in ('B', 'ALNS') else 8,
             enabled=False, authorization='NOT_AUTHORIZED')

    assert len(folds[0]['train']) == 38
    block = 0
    for case in folds[0]['train']:
        for seed in (7200, 7201):
            arms = ['B', 'S_C', 'S_D', 'S_H', 'ALNS']
            shift = block % 5
            arms = arms[shift:] + arms[:shift]
            for arm in arms:
                all_rows.append(row('A', case, 0, 'train', seed, arm, 0, block,
                                    1 + sum(r['stage'] == 'A' for r in all_rows)))
            block += 1
    block = 0
    for fold in folds:
        for case in fold['validation']:
            for seed in (7300, 7301, 7302):
                identities = [(arm, rep) for rep in range(3) for arm in ('B', 'S_D', 'S_H')]
                identities.append(('ALNS', None))
                shift = (block + 5) % 10
                identities = identities[shift:] + identities[:shift]
                for arm, repeat in identities:
                    all_rows.append(row('B', case, fold['fold'], 'validation', seed, arm,
                                        repeat, block, 1 + sum(r['stage'] == 'B' for r in all_rows)))
                block += 1
    a = [r for r in all_rows if r['stage'] == 'A']
    b = [r for r in all_rows if r['stage'] == 'B']
    eligible = {name for name, data in files.items() if data['eligible']}
    assert len(a) == 380 and len(b) == 1410 and len({r['id'] for r in all_rows}) == 1790
    assert {r['case'] for r in b} == eligible and len(eligible) == 47
    assert Counter(r['geometry'] for r in a) == dict(R=230, RC=150)
    assert Counter(r['geometry'] for r in b) == dict(C1=150, C2=120, R=690, RC=450)
    csv_save('development_matrix_DISABLED.csv', a)
    csv_save('historical_review_matrix_DISABLED.csv', b)
    save('matrix_summary.json', dict(status='PREPARED_NOT_AUTHORIZED', enabled=False,
         A=dict(cells=len(a), cases=38, geometries=['R', 'RC'], seeds=[7200, 7201],
                checkpoint='f0_r0', arm_counts=dict(Counter(r['arm'] for r in a))),
         B=dict(cells=len(b), cases=47, geometries=['C1', 'C2', 'R', 'RC'], seeds=[7300, 7301, 7302],
                arm_counts=dict(Counter(r['arm'] for r in b)), role='validation_by_repeat03_fold'),
         total_search_slots=1790, online_seconds=107400,
         source_method=method_path.as_posix(), frozen_sources=source_review,
         outer_test_enabled=False, original_protocol_changed=False))
    return all_rows


def budget(matrix):
    observations = []
    tables = [('completion_lookahead_campaign_20261027/attempt03/all_units.csv',
               dict(core='strict_core', closing='strict_closing', independent='independent', forward='forward_attempts')),
              ('economic_swap_star_campaign_20261027/attempt03/all_units.csv',
               dict(core='core_strict', closing='post_closing_strict', independent='independent', forward='MASKCO_forwards'))]
    for name, fields in tables:
        path = RESULTS / name
        with path.open(encoding='utf-8-sig', newline='') as f:
            for r in csv.DictReader(f):
                if r['arm'] in ('B', 'ALNS'):
                    observations.append(dict(arm=r['arm'], id=r['id'], source=path.as_posix(),
                        **{dst: int(r[src]) if r[src] else None for dst, src in fields.items()}))
    path = RESULTS / 'feasible_archive_campaign_20261030/report_recovery01/record_costs.json'
    for r in read(path):
        if r['kind'] == 'cell' and r['arm'] in ('B', 'ALNS'):
            v = r['cost']
            observations.append(dict(arm=r['arm'], id=r['id'], source=path.as_posix(),
               core=v['core_strict'], closing=v['post_closing_strict'],
               independent=v['independent'], forward=v['forward_attempts']))
    peaks = {}
    for arm in ('B', 'ALNS'):
        rows = [r for r in observations if r['arm'] == arm]
        peaks[arm] = dict(records=len(rows), fields={})
        for field in ('core', 'closing', 'independent', 'forward'):
            measured = [r for r in rows if r[field] is not None]
            record = max(measured, key=lambda r: r[field])
            peaks[arm]['fields'][field] = dict(maximum=record[field], id=record['id'],
              source=record['source'], known_records=len(measured),
              unknown_records=len(rows) - len(measured))
    # Saved history counts, not route re-evaluation.
    archive = ROOT / '_fa01/outputs/cells'
    histories = []
    for p in sorted(archive.glob('*.json')):
        if p.stem.endswith(('_B', '_ALNS')):
            d = read(p)
            histories.append(dict(id=p.stem, saved_states=len(d['history']),
                                  bytes=p.stat().st_size, source=p.as_posix()))
    save('observed_unit_costs.json', dict(observations=observations, peaks=peaks,
         sparse_counts_not_filled=True, history_observations=histories,
         largest_saved_history=max(histories, key=lambda r: r['saved_states']),
         scope='84 B and 84 ALNS records from three saved campaigns; historical visible R/RC only; not a demand guarantee'))

    neural = sum(r['arm'] != 'ALNS' for r in matrix)
    classical = len(matrix) - neural
    split_cells = sum(r['arm'] in ('S_C', 'S_D', 'S_H') for r in matrix)
    caps = dict(prep_strict=1000000, core_strict=neural * 12000000 + classical * 11000000,
                post_closing_strict=36000000, independent=50100000,
                forward_attempts=23600000)
    caps['total_requests'] = sum(caps[k] for k in ('prep_strict', 'core_strict',
                                                  'post_closing_strict', 'independent'))
    stage_limits = []
    for stage in ('A', 'B'):
        cells = [r for r in matrix if r['stage'] == stage]
        n = sum(r['arm'] != 'ALNS' for r in cells)
        c = len(cells) - n
        stage_limits.append(dict(stage=stage, cells=len(cells), neural=n, ALNS=c,
              core_strict=n * 12000000 + c * 11000000,
              online_independent=n * 8000 + c * 7000,
              closing_strict=len(cells) * 100,
              post_strict=len(cells) * 20000, post_independent=len(cells) * 20000,
              forwards=n * 15000, online_s=len(cells) * 60,
              outer_s=len(cells) * 75))
    lower_independent = sum(s['online_independent'] + s['post_independent'] for s in stage_limits) + 100000
    lower_post = sum(s['closing_strict'] + s['post_strict'] for s in stage_limits)
    assert lower_independent <= caps['independent'] and lower_post <= caps['post_closing_strict']
    assert neural * 15000 + 30 <= caps['forward_attempts']
    primary_mib = (len(matrix) - split_cells) * 2 + split_cells * 6
    assert primary_mib + 512 + 256 + 256 + 256 + 1024 <= 10240
    overhead = dict(transport_preflight=3600, resource_admission=1800,
        loading_JIT=7800, integration=1800, all_cell_outer=134250,
        post_audit_recovery_report=7200)
    assert sum(overhead.values()) + 7200 <= 172800
    save('budget_application_DISABLED.json', dict(status='PREPARED_NOT_AUTHORIZED', enabled=False,
        historical_experiment_balances_modified=False, new_training=0, fits=0, labels=0,
        unit=dict(neural_core=12000000, ALNS_core=11000000, logical_core_absolute=30000000,
                  neural_online_independent=8000, ALNS_online_independent=7000,
                  closing_strict=100, post_states=200, post_strict=20000,
                  post_independent=20000, neural_forward_attempts=15000,
                  ALNS_forward_attempts=0, online_s=60, outer_s=75,
                  split_limit=8, main_condition_arc_bound=1134, general_arc_bound=5050),
        global_caps=caps, stages=stage_limits,
        minimum_integration=dict(contexts=[dict(fold=f, role='train', case=c) for f, c in
              [(0, 'r101'), (1, 'rc101'), (2, 'c105'), (3, 'c205')]],
              original_B_repairs=4, adapter_B_off_repairs=4, split_calls=12,
              shared_integration_heatmaps=4, independent_audited_states_max=20,
              counted_search_slots=0, context_strict_cap=150000,
              context_independent_cap=15000, repair_strict_cap=50000),
        loading=dict(maximum_load_sessions=13, per_load_and_JIT_s=600,
                     total_load_JIT_s=7800, warmup_forwards_per_session=2,
                     warmup_strict_per_session=20000, warmup_independent_per_session=1000,
                     extra_forward_attempts_total=30),
        preparation_pool=dict(strict_formula='4*150000+13*20000=860000 <= 1000000',
                     independent_formula='4*15000+13*1000=73000 <= 100000'),
        independent_allocated=lower_independent, post_allocated=lower_post,
        split_cells=split_cells, maximum_split_calls=split_cells * 8,
        maximum_main_segment_requests=split_cells * 8 * 1134,
        maximum_general_segment_requests=split_cells * 8 * 5050,
        overhead_bounds_s=overhead,
        preparation_active_bound_s=7200, cumulative_time_includes_current_preparation=True,
        stage_protection_sum_with_preparation_s=sum(overhead.values()) + 7200,
        cumulative_e2e_s=172800, cumulative_GPU_allocation_s=172800,
        resource=dict(cpu_threads=1, process_tree_RSS_bytes=4 * 1024 ** 3,
                      GPU='shared_RTX5090_not_currently_queried', admission_free_GPU_MiB=5120,
                      output_total_bytes=10 * 1024 ** 3,
                      output_cell_B_ALNS_bytes=2 * MIB, output_cell_Split_bytes=6 * MIB,
                      output_primary_cell_total_MiB=primary_mib,
                      post_artifacts_MiB=512, source_metadata_MiB=256,
                      reports_and_configuration_MiB=256, resource_logs_MiB=256,
                      recovery_temporary_MiB=1024),
        request_estimate=dict(B_margin='2*5469431 + 8*(5050+200) = 10980862 < 12000000',
             ALNS_margin='2*5047628 = 10095256 < 11000000',
             independent_margin='B 2*3367+8*100=7534 < 8000; ALNS 2*3078=6156 < 7000',
             forward_margin='2*7260=14520 < 15000; Split extra forwards zero'),
        completion_guaranteed=False, unknowns=['strict/independent demand on C1/C2 and full38 not measured',
             'new-workspace loading/cache behavior not measured',
             'actual final raw evidence volume and compression not measured'],
        execute_requires_explicit_authorization=True))


if __name__ == '__main__':
    budget(metadata())
    print('DISABLED_METADATA_PREPARED: A=380 B=1410 numerical_calls=0')
