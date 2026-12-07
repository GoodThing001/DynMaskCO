"""Check archived metadata and prepare a disabled 987-cell matrix; no solver imports."""
import csv
import json
import time
import zipfile
from collections import Counter
from pathlib import Path

OUT = Path(__file__).resolve().parent
ROOT = next(p for p in OUT.parents if (p / 'AGENTS.md').is_file())
EXT = ROOT / 'C-VRP_Cold-chainVehicleRoutingProblem'
RESULTS = EXT / 'results/static_delivery'
OLD = RESULTS / 'economic_split_campaign_20261031/attempt01'


def read(path):
    return json.loads(path.read_text(encoding='utf-8-sig'))


def save(name, value):
    with (OUT / name).open('x', encoding='utf-8', newline='\n') as stream:
        json.dump(value, stream, ensure_ascii=False, indent=2, allow_nan=False)
        stream.write('\n')


def main():
    started = time.perf_counter()
    plan = read(OLD / 'execution.json')
    folds = {f['fold']: f for f in read(RESULTS / 'publication_protocol_v1_preflight_20261021/geometry_folds.json')['folds']}
    dataset = {f['name']: f for f in read(RESULTS / 'publication_protocol_v1_preflight_20261021/dataset_manifest.json')['files']}
    catalog = {cp['id']: cp for cp in read(RESULTS / 'fixed_adapt_repeat03_20261022/checkpoint_catalog.json')['checkpoints']}
    warm = {0: 'r101', 1: 'rc101', 2: 'c105', 3: 'c205'}
    cp_rows = []
    for cid, cp in sorted(catalog.items()):
        fold, repeat = map(int, (cid[1], cid[-1]))
        origin = cp['origin']
        local = RESULTS / f'fixed_adapt_{origin}_20261022/remote' / origin / 'outputs/panel/training' / cid / 'checkpoint/checkpoint.json'
        record = read(local)
        assert cp['steps'] == record['steps'] == 1440, cid
        assert cp['train_seed'] == record['model']['seed'] == 2000 + 100 * fold + 10 * repeat, cid
        assert cp['files'] == record['files'], cid
        assert plan['checkpoints'][cid] == cp, cid
        tasks = record['metadata']['training_tasks']
        assert {t['case'] for t in tasks} == set(folds[fold]['train']), cid
        assert all(t['fold'] == fold and t['role'] == 'train' for t in tasks), cid
        assert all(t['geometry_sha256'] == dataset[t['case']]['geometry_sha256'] for t in tasks), cid
        assert not set(folds[fold]['train']) & set(folds[fold]['validation']), cid
        assert warm[fold] in folds[fold]['train'], cid
        cp_rows.append(dict(id=cid, fold=fold, repeat=repeat, train_seed=cp['train_seed'], steps=1440,
                            origin=origin, local_metadata=str(local), remote_directory=cp['remote_directory'],
                            validation_cases=folds[fold]['validation'], warmup_train_case=warm[fold],
                            train_role_verified=True, remote_weights_verified_this_turn=False))
    assert len(cp_rows) == 12
    rows = []
    for old in plan['matrices']['B']:
        if old['arm'] == 'S_D':
            continue
        row = dict(old)
        row['source_slot_id'] = old['id']
        row['arm'] = 'S_C' if old['arm'] == 'S_H' else old['arm']
        row['display_arm'] = 'C' if row['arm'] == 'S_C' else row['arm']
        row['stage'] = 'CONFIRM'
        row['order'] = len(rows) + 1
        suffix = '' if row['arm'] == 'ALNS' else f"_r{row['training_repeat']}"
        row['id'] = f"C987_f{row['fold']}_{row['case']}_{row['search_seed']}_{row['arm']}{suffix}"
        row['enabled'] = False
        row['authorization'] = 'NOT_AUTHORIZED'
        f = folds[row['fold']]
        assert row['role'] == 'validation' and row['case'] in f['validation']
        assert row['case'] not in f['test'] and row['case'] not in f['train']
        assert dataset[row['case']]['eligible']
        assert row['geometry_id'] == dataset[row['case']]['geometry_sha256'] == f['validation_geometry']
        assert row['search_seed'] in (7300, 7301, 7302)
        assert row['online_seconds'] == 60 and row['outer_seconds'] == 75
        assert row['profile'] == 'main_Product1' and row['minimum_quality'] == .8 and row['value_multiplier'] == 1
        assert row['maximum_split_triggers'] == (8 if row['arm'] == 'S_C' else 0)
        if row['arm'] != 'ALNS':
            cid = f"f{row['fold']}_r{row['training_repeat']}"
            cp = catalog[cid]
            assert row['checkpoint_id'] == cid
            assert row['checkpoint_directory'] == cp['remote_directory']
            assert int(row['training_seed']) == cp['train_seed'] and int(row['checkpoint_steps']) == 1440
            assert read(Path(row['checkpoint_metadata']))['files'] == cp['files']
        else:
            assert row['checkpoint_id'] == 'NOT_APPLICABLE' and row['training_repeat'] == ''
        rows.append(row)
    assert len(rows) == len({r['id'] for r in rows}) == 987
    assert Counter(r['arm'] for r in rows) == {'S_C': 423, 'B': 423, 'ALNS': 141}
    assert len({r['case'] for r in rows}) == 47
    groups = {}
    for r in rows:
        groups.setdefault((r['fold'], r['case'], r['search_seed']), []).append(r)
    assert len(groups) == 141
    for block in groups.values():
        assert Counter(r['arm'] for r in block) == {'S_C': 3, 'B': 3, 'ALNS': 1}
        for arm in ('B', 'S_C'):
            assert {r['training_repeat'] for r in block if r['arm'] == arm} == {0, 1, 2}
    fold_order = [r['fold'] for r in rows]
    assert fold_order == sorted(fold_order), 'fold blocks must remain contiguous to allow 12 loads'
    job = (OLD / 'job.sh').read_bytes()
    assert b'\r' not in job and job.startswith(b'#!/bin/bash\n')
    assert not job.startswith(b'\xef\xbb\xbf')
    assert b'rc=$?' in job and b'exit "$rc"' in job
    archive = ROOT / plan['dependency_payload']
    with zipfile.ZipFile(archive) as z:
        names = [n for n in z.namelist() if n.startswith(('C-VRP_Cold-chainVehicleRoutingProblem/', 'MASKCO_code/')) and not n.endswith('/')]
        replacements = ['economic_split_entry.py', 'economic_split_runtime.py', 'economic_split_report.py', 'split_reporting.py']
        collisions = [n for n in names if Path(n).name in replacements]
    with (OUT / 'matrix_987_DISABLED.csv').open('x', encoding='utf-8-sig', newline='') as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    save('checkpoint_mapping.json', cp_rows)
    caps = dict(prep_strict=1000000, core_strict=11703000000, post_closing_strict=20000000,
                independent=28000000, forward_attempts=12700000, total_route_requests=11752000000)
    allocations = dict(prep_strict=12 * 20000,
                       core_strict=846 * 12000000 + 141 * 11000000,
                       post_closing_strict=987 * (100 + 20000),
                       independent=846 * 8000 + 141 * 7000 + 987 * 20000 + 12 * 1000,
                       forward_attempts=846 * 15000 + 24)
    assert sum(caps[k] for k in ('prep_strict', 'core_strict', 'post_closing_strict', 'independent')) == caps['total_route_requests']
    assert all(allocations[k] <= caps[k] for k in allocations)
    times = dict(local_preparation=3600, transport_admission=3600, load_JIT=7200,
                 cell_outer=987 * 75, post_audit_recovery_report=7200)
    assert sum(times.values()) == 95625 < 108000
    budget = dict(status='DRAFT_NOT_AUTHORIZED', search_cells=987, neural_cells=846, ALNS_cells=141,
                  global_caps=caps, allocated_upper_bounds=allocations,
                  unallocated_reserves={k: caps[k]-allocations[k] for k in allocations},
                  online_seconds=987 * 60, stage_seconds=times, stage_sum_seconds=sum(times.values()),
                  total_active_seconds=108000, loads=12, forwards_per_load=2, new_integration_calls=0,
                  post_time_allocation=dict(worker_audit_max=5400, local_recovery_report_max=1800),
                  historical_cost_transferred=False, reserve_is_not_authorization_for_extra_work=True)
    save('budget_arithmetic.json', budget)
    save('metadata_check.json', dict(status='PASS_METADATA_ONLY_RUNTIME_ADAPTATION_REQUIRED',
         cells=987, cases=47, checkpoint_records=12, source_matrix='execution.json:matrices.B',
         scope_verified_against='publication_protocol_v1_preflight_20261021/geometry_folds.json',
         seeds=[7300,7301,7302], counts_by_fold=dict(Counter(r['fold'] for r in rows)),
         counts_by_arm=dict(Counter(r['arm'] for r in rows)),
         counts_by_checkpoint=dict(Counter(r['checkpoint_id'] for r in rows)),
         mode_alias={'display': 'C', 'actual_solver_mode': 'S_C'},
         old_job_LF_bytes_verified=True, old_job_exit_propagation_static_verified=True,
         old_dependency_payload=str(archive), replacement_name_collisions=collisions,
         longest_dependency_extraction_path_characters=max(len(str(ROOT / '_ces01' / 'w' / n)) for n in names),
         local_new_root_preexists=(ROOT / '_ces01').exists(),
         remote_status='NOT_CHECKED_NO_CONNECTION', new_executable_status='NOT_IMPLEMENTED',
         new_numerical_calls=0, route_evaluations=0, weight_loads=0, forwards=0,
         metadata_script_wall_seconds=time.perf_counter()-started))
    print(json.dumps(dict(status='PASS_METADATA_ONLY_RUNTIME_ADAPTATION_REQUIRED', cells=987,
                          checkpoints=12, caps=caps, allocations=allocations, stage_sum=95625,
                          numerical_calls=0), ensure_ascii=False))


if __name__ == '__main__':
    main()
