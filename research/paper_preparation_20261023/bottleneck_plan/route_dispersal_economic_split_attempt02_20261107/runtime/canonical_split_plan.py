"""One locked fold0/train development plan for endpoint-adjacent economic Split."""
from __future__ import annotations

from collections import Counter, defaultdict
import copy
import csv
import datetime as dt
from pathlib import Path, PurePosixPath, PureWindowsPath

from canonical_split_runtime import LIMITS, read, write


TOKEN = 'AUTHORIZED_ROUTE_DISPERSAL_SPLIT_ATTEMPT02_ONCE'
WARM = {0: 'r101'}
ARMS = ('S_C', 'M', 'J', 'ALNS')
TIME_LIMITS = dict(local_preparation=1800, transport_admission=1800,
                   load_JIT=1800, cell_outer=20672, worker_audit=1800,
                   local_delivery=3600, post_total=5400,
                   historical_active=1529.7660575, total_active=36000)
SOURCE = ('C-VRP_Cold-chainVehicleRoutingProblem/data/classic_static_sources_20261020/'
          'VRPTWQ_Solomon/instances/vrptwq_instances')


def paths(project):
    project = PureWindowsPath(str(project))
    remote = PurePosixPath('/home/hzeng/project/MASKCO-Main/_rds02r')
    return dict(root=str(remote), workspace=str(remote / 'w'),
                outputs=str(remote / 'outputs'), recovery=str(remote / 'recovery02'),
                manifest=str(remote / 'w/payload_manifest.json'),
                local_short=str(project / '_rds02'),
                local_attempt=str(project / 'C-VRP_Cold-chainVehicleRoutingProblem/results/static_delivery/route_dispersal_economic_split_20261107/attempt02'),
                local_recovered=str(project / '_rds02/recovered'),
                local_report_input=str(project / '_rds02/recovered/outputs'))


def source_cases(project):
    source = Path(project) / ('research/paper_preparation_20261023/bottleneck_plan/'
                              'economic_route_pricing_attempt06_20261105/matrix_380_DISABLED.csv')
    with source.open(encoding='utf-8-sig', newline='') as stream:
        rows = list(csv.DictReader(stream))
    cases = {}
    for row in rows:
        cases[row['case']] = row['geometry']
    if len(rows) != 380 or len(cases) != 38 or Counter(cases.values()) != Counter(R=23, RC=15):
        raise ValueError('38 fold0/train R/RC case identity')
    return cases


def cells_for(project):
    cases = source_cases(project)
    cells = []
    for case, geometry in cases.items():
        for seed in (8300, 8301):
            block = len(cells) // 4
            order = ARMS[block % 4:] + ARMS[:block % 4]
            for arm in order:
                display = 'C' if arm == 'S_C' else arm
                instance = f'{SOURCE}/{case}.txt'
                if not (Path(project) / instance).is_file():
                    raise FileNotFoundError(instance)
                cells.append(dict(id=f'RDS_f0_{case}_{seed}_{display}',
                                  source_slot_id=f'fold0_train_{case}_{seed}_{display}',
                                  order=len(cells) + 1, block=block, case=case,
                                  geometry=geometry, fold=0, role='train', arm=arm,
                                  display_arm=display, search_seed=seed,
                                  training_repeat=0 if arm != 'ALNS' else '',
                                  checkpoint_id='f0_r0' if arm != 'ALNS' else '',
                                  checkpoint_directory='', stage='DEVELOP',
                                  source_instance=str(Path(project) / instance),
                                  online_seconds=60, outer_seconds=68,
                                  maximum_split_triggers=0 if arm == 'ALNS' else 8,
                                  enabled=False, authorization='NOT_AUTHORIZED'))
                cells[-1]['execution_source']='INHERITED_ATTEMPT01' if cells[-1]['id']=='RDS_f0_r101_8300_C' else 'ATTEMPT02'
    return cells


def history_for(project):
    package = Path(project) / 'research/paper_preparation_20261023/bottleneck_plan/route_dispersal_economic_split_20261107'
    recovered = Path(project) / '_rds01/recovered/outputs'
    activity = read(package / 'activity_close.json')
    stage_a = read(package / 'stage_a/summary.json')
    c = read(recovered / 'cells/RDS_f0_r101_8300_C/receipt.json')
    m = read(recovered / 'cells/RDS_f0_r101_8300_M/receipt.json')
    load = read(recovered / 'loads/f0_r0.json')
    if (activity['final_active_elapsed_s'] != 1529.7660575 or
        activity['worker_quota']['first_failure'] != 'independent ticket protection: RDS_f0_r101_8300_M' or
        c['status'] != 'COMPLETE' or m['status'] != 'FAILED' or load['status'] != 'PASS' or
        stage_a['decision'] != 'PROCEED_STAGE_B'):
        raise ValueError('attempt01 recovery identity')
    costs = (load['cost'], c['cost'], m['cost'])
    spent = {key: sum(cost[key] for cost in costs) for key in
             ('prep_strict','core_strict','post_closing_strict','independent','forward_attempts')}
    spent['independent'] += stage_a['quota']['independent']
    expected = dict(prep_strict=1955,core_strict=4750081,post_closing_strict=42,
                    independent=1243506,forward_attempts=6240)
    if spent != expected or stage_a['quota']['stage_a_strict'] != 1973521:
        raise ValueError('attempt01 historical fee reconstruction')
    for key in expected:
        if activity['worker_quota'][key] != spent[key] - (stage_a['quota']['independent'] if key=='independent' else 0):
            raise ValueError('attempt01 saved aggregate differs from receipts')
    return dict(active_s=activity['final_active_elapsed_s'],spent=spent,
                stage_a_strict=stage_a['quota']['stage_a_strict'],
                prior_first_failure=activity['worker_quota']['first_failure'],
                old_C_id='RDS_f0_r101_8300_C',old_failed_M_id='RDS_f0_r101_8300_M',
                old_C_cost=c['cost'],old_failed_M_cost=m['cost'],old_load_cost=load['cost'],
                old_search_starts=2,old_load_sessions=1,
                old_cell_outer_s=activity['worker_ledger']['cell_outer_seconds'],
                old_load_s=activity['worker_ledger']['load_seconds'],
                old_online_s=activity['worker_ledger']['online_seconds'],
                source_C_directory=str(recovered/'cells/RDS_f0_r101_8300_C'),
                source_failed_M_receipt=str(recovered/'cells/RDS_f0_r101_8300_M/receipt.json'),
                source_load_receipt=str(recovered/'loads/f0_r0.json'),
                source_stage_a_summary=str(package/'stage_a/summary.json'))


def validate(plan, *, authorized=False):
    if plan['schema'] != 'route-dispersal-economic-split-304-attempt02-v1' or plan['stage'] != 'DEVELOP':
        raise ValueError('single fold0/train development plan required')
    expected_limits = dict(LIMITS)
    for key,value in plan['history']['spent'].items():
        expected_limits[key] -= value
    expected_limits['total'] = sum(expected_limits[k] for k in ('prep_strict','core_strict','post_closing_strict','independent'))
    if plan['limits'] != expected_limits or plan['time_limits'] != TIME_LIMITS:
        raise ValueError('budget identity differs')
    cells = plan['cells']
    if len(cells) != 304 or len({c['id'] for c in cells}) != 304:
        raise ValueError('304 unique cells required')
    if [c['order'] for c in cells] != list(range(1, 305)):
        raise ValueError('cell order differs')
    if cells[0]['id'] != plan['history']['old_C_id'] or cells[0]['execution_source'] != 'INHERITED_ATTEMPT01' or any(c['execution_source']!='ATTEMPT02' for c in cells[1:]):
        raise ValueError('one inherited C and 303 new search slots')
    if Counter(c['arm'] for c in cells) != Counter({arm: 76 for arm in ARMS}):
        raise ValueError('four arm counts')
    if Counter(c['geometry'] for c in cells) != Counter(R=184, RC=120):
        raise ValueError('geometry counts')
    grouped = defaultdict(list)
    for c in cells:
        if (c['fold'], c['role'], c['online_seconds'], c['outer_seconds']) != (0, 'train', 60, 68):
            raise ValueError('cell role or time')
        if c['search_seed'] not in (8300, 8301) or c['arm'] not in ARMS:
            raise ValueError('seed or arm')
        if c['display_arm'] != ('C' if c['arm'] == 'S_C' else c['arm']):
            raise ValueError('display arm')
        if c['maximum_split_triggers'] != (0 if c['arm'] == 'ALNS' else 8):
            raise ValueError('trigger identity')
        if c['arm'] != 'ALNS' and (c['checkpoint_id'] != 'f0_r0' or
                                  c['checkpoint_directory'] != plan['checkpoints']['f0_r0']['remote_directory']):
            raise ValueError('frozen checkpoint binding')
        grouped[c['case'], c['search_seed']].append(c['arm'])
    if len(grouped) != 76 or any(set(v) != set(ARMS) for v in grouped.values()):
        raise ValueError('instance-seed pairing')
    for index, group in enumerate(grouped.values()):
        if tuple(group) != ARMS[index % 4:] + ARMS[:index % 4]:
            raise ValueError('fixed block rotation')
    cp = plan['checkpoints']
    if set(cp) != {'f0_r0'} or cp['f0_r0']['train_seed'] != 2000 or cp['f0_r0']['steps'] != 1440:
        raise ValueError('checkpoint endpoint')
    if plan['paths'] != paths(plan['project']):
        raise ValueError('explicit path binding')
    if plan['worker_entry'] != str(PurePosixPath(plan['paths']['workspace']) /
                                   'C-VRP_Cold-chainVehicleRoutingProblem/scripts/static_profit/canonical_split_entry.py'):
        raise ValueError('worker entry')
    if plan['search_starts_max'] != 303 or plan['integration_calls'] != 0:
        raise ValueError('start count')
    if plan['stage_a_decision'] != 'PROCEED_STAGE_B' or plan['stage_a_usage']['stage_a_strict'] >= 243200000:
        raise ValueError('stage A admission missing')
    if plan['history']['active_s'] != 1529.7660575 or plan['history']['spent'] != dict(prep_strict=1955,core_strict=4750081,post_closing_strict=42,independent=1243506,forward_attempts=6240):
        raise ValueError('historical debit differs')
    if authorized:
        if plan['enabled'] is not True or plan['authorization'] != TOKEN:
            raise ValueError('authorization')
        if any(c['enabled'] is not True or c['authorization'] != TOKEN for c in cells):
            raise ValueError('inactive cell')
        runtime = plan['runtime']
        if set(runtime) != {'cpu', 'gpu_index', 'gpu_uuid', 'threads', 'shared'} or runtime['threads'] != 1:
            raise ValueError('single CPU runtime')
        start = dt.datetime.fromisoformat(plan['active_start_utc'])
        delivery = dt.datetime.fromisoformat(plan['delivery_deadline_utc'])
        worker = dt.datetime.fromisoformat(plan['worker_deadline_utc'])
        if abs((delivery - start).total_seconds() - (36000-plan['history']['active_s']))>1e-5 or (delivery - worker).total_seconds() != 3600:
            raise ValueError('continuous deadline')
        if dt.datetime.now(dt.timezone.utc) >= worker:
            raise TimeoutError('worker deadline expired')
    elif plan['enabled'] is not False or plan['authorization'] != 'NOT_AUTHORIZED':
        raise ValueError('disabled preparation required')
    return 'PASS_LOCAL_ROUTE_DISPERSAL_SPLIT_ATTEMPT02_PLAN'


def build(project, preflight, prepared):
    project, prepared = Path(project).resolve(), Path(prepared).resolve()
    old = read(project / 'C-VRP_Cold-chainVehicleRoutingProblem/results/static_delivery/canonical_economic_split_confirmation_20261102/attempt01/execution.json')
    cp = copy.deepcopy(old['checkpoints']['f0_r0'])
    cells = cells_for(project)
    for cell in cells:
        if cell['arm'] != 'ALNS':
            cell['checkpoint_directory'] = cp['remote_directory']
    history = history_for(project)
    stage_a = read(history['source_stage_a_summary'])
    if stage_a['decision'] != 'PROCEED_STAGE_B':
        raise ValueError('stage A gate did not pass')
    stage_a_usage = dict(stage_a['quota'])
    limits = dict(LIMITS)
    for key,value in history['spent'].items():limits[key] -= value
    limits['total'] = sum(limits[k] for k in ('prep_strict','core_strict','post_closing_strict','independent'))
    plan = dict(schema='route-dispersal-economic-split-304-attempt02-v1', status='PREPARED_NOT_AUTHORIZED',
                enabled=False, authorization='NOT_AUTHORIZED', stage='DEVELOP',
                project=str(project), paths=paths(project), runtime=None, cells=cells,
                checkpoints={'f0_r0': cp}, worker_entry=str(PurePosixPath(paths(project)['workspace']) /
                    'C-VRP_Cold-chainVehicleRoutingProblem/scripts/static_profit/canonical_split_entry.py'),
                limits=limits, time_limits=TIME_LIMITS,
                stage_a_decision=stage_a['decision'], stage_a_usage=stage_a_usage,history=history,
                loading_plan=[dict(fold=0, checkpoints=['f0_r0'], warmup_train_case='r101')],
                integration_calls=0, search_starts_max=303,
                session='route_dispersal_split_304_20261107_attempt02',
                dependency_payload=old['dependency_payload'], preparation_actual_s=None,
                active_start_utc=None, delivery_deadline_utc=None, worker_deadline_utc=None,
                source_instances=sorted({Path(c['source_instance']).relative_to(project).as_posix() for c in cells}),
                scope_file='scope_DISABLED.json', monitor='PAUSED', formal_tests=False,
                outer_test=False, commit=False, push=False)
    metadata = read(cp['local_metadata'])
    scope = dict(schema='static-profit-scope-v1', status='DRAFT_NOT_AUTHORIZED',
                 scope_id=plan['session'],
                 allowed=[dict(fold=0, role='train', case=case) for case in source_cases(project)],
                 operations=['initialize', 'infer', 'warmup', 'search'],
                 artifacts=[dict(path=str(PurePosixPath(cp['remote_directory']) / 'checkpoint.json'),
                                 kind='checkpoint', sha256=cp['metadata_sha256'],
                                 tasks=metadata['metadata']['training_tasks'])])
    validate(plan)
    write(prepared / 'plan_DISABLED.json', plan, new=True)
    write(prepared / 'scope_DISABLED.json', scope, new=True)
    return plan, scope


def activate(draft, scope, *, authorization, runtime, preparation_actual_s, start):
    if authorization != TOKEN or not 0 <= preparation_actual_s <= 1800:
        raise ValueError('authorized preparation debit required')
    validate(draft)
    plan, scope = copy.deepcopy(draft), copy.deepcopy(scope)
    delivery = start + dt.timedelta(seconds=36000-plan['history']['active_s'])
    plan.update(status='AUTHORIZED', enabled=True, authorization=TOKEN,
                runtime=runtime, preparation_actual_s=preparation_actual_s,
                active_start_utc=start.isoformat(),
                delivery_deadline_utc=delivery.isoformat(),
                worker_deadline_utc=(delivery - dt.timedelta(seconds=3600)).isoformat(),
                scope_file='scope.json')
    for cell in plan['cells']:
        cell.update(enabled=True, authorization=TOKEN)
    scope['status'] = 'ACTIVE_ACCESS_POLICY'
    validate(plan, authorized=True)
    return plan, scope
