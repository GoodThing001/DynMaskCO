"""Read archived result JSONs and build protocol-scoped paper tables; no solver imports."""
from __future__ import annotations

import argparse
import csv
import itertools
import json
import math
import platform
import statistics as st
import sys
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[2] / 'C-VRP_Cold-chainVehicleRoutingProblem/scripts'))
from project_paths import WORKSPACE_ROOT as ROOT, EXTENSION_ROOT as EXT

TEN = ROOT / 'CC_Compare/results/ten_methods_20261021'
CROSS = EXT / 'results/static_delivery/algorithm_crossfold_20261021'
BASELINES = ROOT / 'CC_Compare/results/validation_baselines_20261021'
METRICS = ('net_benefit_U', 'quality_loss_value_U', 'distance_km',
           'distance_cost_U', 'refrigeration_cost_U', 'used_vehicles',
           'equivalent_loss_cost_U', 'delivered_value_U')
NAMES = {'maskco_base': 'MASKCO-base', 'alns': 'ALNS', 'vns': 'VNS',
         'ortools': 'OR-Tools', 'pyvrp': 'PyVRP', 'directed_only': 'MASKCO-D-candidate'}
GEOMETRY = {0: 'C2', 1: 'R', 2: 'RC', 3: 'C1'}


def read(path):
    return json.loads(Path(path).read_text(encoding='utf-8-sig'))


def relative(path):
    return Path(path).resolve().relative_to(ROOT).as_posix()


def save(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False) + '\n', encoding='utf-8')


def csvout(path, rows):
    fields = list(dict.fromkeys(k for row in rows for k in row)) or ['status']
    with path.open('w', encoding='utf-8-sig', newline='') as f:
        writer = csv.DictWriter(f, fieldnames=fields)
        writer.writeheader()
        writer.writerows({k: json.dumps(v, ensure_ascii=False) if isinstance(v, (list, dict)) else v
                         for k, v in row.items()} for row in rows)


def mean(values):
    values = [v for v in values if v is not None]
    return st.mean(values) if values else None


def groups(rows, keys):
    result = defaultdict(list)
    for row in rows:
        result[tuple(row[k] for k in keys)].append(row)
    return result


def metric_values(score):
    if score is None:
        return dict.fromkeys(METRICS)
    result = {m: score.get(m) for m in METRICS}
    # publication_model_v1 specifies exactly 1 U per kilometre.
    result['distance_cost_U'] = score.get('distance_km')
    if all(result[m] is not None for m in ('net_benefit_U', 'distance_cost_U', 'refrigeration_cost_U')):
        result['delivered_value_U'] = result['net_benefit_U'] + result['distance_cost_U'] + result['refrigeration_cost_U']
    return result


class Archive:
    def __init__(self):
        self.rows, self.endpoints, self.panels, self.inventory = [], [], {}, []
        self.checks = defaultdict(int)
        self.inputs = set()
        self.tasks, self.pending = {}, []

    def load(self, path):
        self.inputs.add(relative(path))
        return read(path)

    def panel(self, name, evidence, note, geometries, status='ARCHIVED_COMPLETE', **extra):
        self.panels[name] = dict(panel=name, evidence=relative(evidence), note=note,
                                 expected_geometries=geometries, archive_status=status, **extra)

    def add(self, path, panel, method, source_batch, version, hardware, identity=None,
            training_seed=None, search_seed=1000, repeat=None, control=False, **extra):
        method = NAMES.get(method, method)
        r = self.load(path) if path.exists() else None
        task = r['task'] if r else extra.pop('task')
        extra.pop('task', None)
        self.tasks[task['case']] = task
        condition = task['condition']
        raw_score = r.get('final') if r else None
        feasible = (True if raw_score and raw_score.get('independently_audited') else
                    False if r and (r.get('invalid_routes') or r['status']=='INVALID_FOR_FROZEN_PROBLEM') else None)
        valid = bool(r and (raw_score is not None) and
                     (control or r.get('selected_incumbent_in_budget')) and feasible)
        status = r['status'] if r else 'MISSING'
        failed = bool(r and (r.get('failure') or status.startswith(('FAIL', 'ERROR', 'TIMEOUT', 'INITIALIZATION_TIMEOUT'))))
        row = dict(panel=panel, source_batch=source_batch, method=method, method_version=version,
                   fold=task['fold'], geometry=GEOMETRY[task['fold']],
                   geometry_source_id=task['geometry_sha256'], instance=task['case'],
                   instance_source_id=task.get('source_sha256'), role=task.get('role'),
                   objective='distance_proxy' if control else 'publication_net_benefit_U',
                   model_id=task['model_sha256'], profile=condition['profile'],
                   quality_threshold=condition['minimum_quality'], value_multiplier=condition['value_multiplier'],
                   training_seed=training_seed, training_repeat=repeat, search_seed=search_seed,
                   seed_control=(r.get('solver', {}).get('seed_control') if r else None),
                   hardware=hardware, hardware_evidence=relative(identity) if identity else None,
                   backend='cpu' if control or method != 'MASKCO-base' else 'one_gpu_one_cpu',
                   budget_s=r.get('timing', {}).get('budget_s', r.get('solver_budget_s')) if r else 60,
                   timing_contract='native_solver_limit' if control else 'online_init_through_audited_incumbent',
                   status=status, record_present=r is not None, failed=failed,
                   hard_feasible=feasible, valid_budget_result=valid,
                   completion_status='OBSERVED' if r else 'MISSING',
                   failure=r.get('failure', r.get('audit_error')) if r else None,
                   invalid_routes=r.get('invalid_routes', []) if r else [],
                   total_measured_s=r.get('elapsed_s', r.get('total_elapsed_s')) if r else None,
                   cpu_affinity=r.get('cpu_affinity', r.get('process_affinity')) if r else None,
                   checkpoint_id=r.get('checkpoint_sha256') if r else None,
                   configuration_id=r.get('configuration_id') if r else None,
                   selected_origin=r.get('selected_origin', r.get('fallback_label')) if r else None,
                   raw_path=relative(path), score_pointer='/final',
                   **metric_values(raw_score if valid else None), **extra)
        self.rows.append(row)
        if not r:
            if not control:
                for t in (1,10,60):
                    e={k:row[k] for k in ('panel','source_batch','method','method_version','fold','geometry',
                         'instance','training_seed','training_repeat','search_seed','hardware','objective',
                         'model_id','profile','quality_threshold','value_multiplier','budget_s','timing_contract','raw_path')}
                    e.update(seconds=t,endpoint_status='MISSING_RECORD',valid_budget_result=False,completion_s=None,
                         score_pointer=f'/anytime/{t}/incumbent/score',**metric_values(None))
                    self.endpoints.append(e)
            return
        # These checks detect extraction or accounting mistakes, without evaluating routes.
        if valid:
            s = row
            assert math.isclose(s['equivalent_loss_cost_U'], s['quality_loss_value_U'] + s['distance_cost_U'] + s['refrigeration_cost_U'], abs_tol=1e-6)
            self.checks['financial_identities'] += 1
        if control:
            return  # Native proxy records do not define strict 1/10/60-second incumbents.
        for t in (1, 10, 60):
            entry = r.get('anytime', {}).get(str(t), {})
            event = entry.get('incumbent')
            eligible = [e for e in r.get('history', []) if e['elapsed_s'] <= t]
            assert event == (eligible[-1] if eligible else None), (path, t)
            if event:
                assert event['elapsed_s'] <= t and event['score'].get('independently_audited')
            self.checks['endpoint_history_matches'] += 1
            e = {k: row[k] for k in ('panel', 'source_batch', 'method', 'method_version', 'fold', 'geometry',
                 'instance', 'training_seed', 'training_repeat', 'search_seed', 'hardware', 'objective',
                 'model_id', 'profile', 'quality_threshold', 'value_multiplier', 'budget_s', 'timing_contract', 'raw_path')}
            e.update(seconds=t, endpoint_status=entry.get('status', 'MISSING_ENDPOINT'),
                     valid_budget_result=bool(event), completion_s=event['elapsed_s'] if event else None,
                     score_pointer=f'/anytime/{t}/incumbent/score', **metric_values(event['score'] if event else None))
            self.endpoints.append(e)
        if valid:
            assert r['anytime']['60']['incumbent']['score']['net_benefit_U'] == row['net_benefit_U']


def load_crossfold(a):
    panel = 'crossfold_v3_development'
    audit = a.load(CROSS / 'crossfold_audit.json')
    assert audit['status'] == 'COMPLETE_AUDITED_DEVELOPMENT_PANEL'
    a.panel(panel, CROSS / 'crossfold_audit.json', 'Predeclared four-fold development panel; source runs retained separately.', 4)
    with (CROSS / 'per_instance.csv').open(encoding='utf-8-sig') as f:
        catalog = list(csv.DictReader(f))
    a.inputs.add(relative(CROSS / 'per_instance.csv'))
    manifest=a.load(EXT/'results/static_delivery/publication_protocol_v1_preflight_20261021/dataset_manifest.json')
    filemeta={r['name']:r for r in manifest['files']}
    for c in catalog:
        meta=filemeta[c['case']]
        a.tasks[c['case']]=dict(case=c['case'],fold=int(c['fold']),role='validation',
              source_sha256=meta['sha256'],geometry_sha256=meta['geometry_sha256'],
              model_sha256=manifest['config_sha256'],condition=dict(profile='main_Product1',minimum_quality=.8,value_multiplier=1))
    # Task identities are archived metadata; no instance parsing is needed.
    for c in catalog:
        p=EXT/c['source']
        if p.exists():a.tasks[c['case']]=a.load(p)['task']
    for c in catalog:
        p = EXT / c['source']
        source_run = p.parts[p.parts.index('remote') + 1]
        ident = p.parent / 'identity.json'
        if source_run == 'dev11':
            ident = p.parents[1] / 'identity.json'
        elif c['method'] == 'maskco_base':
            ident = p.parents[1] / 'identity.json'
        if not ident.exists():
            ident = CROSS / 'environment_5090.json'
        a.add(p, panel, c['method'], source_run, 'fixed1440_mask20_remove10_top8' if c['method']=='maskco_base' else 'fixed_crossfold_v3',
              'Xeon Platinum 8455C / one CPU' + (' + RTX 5090' if c['method']=='maskco_base' else ''),
              ident, 1000 if c['method']=='maskco_base' else None,
              archive_score_reference=relative(CROSS/'per_instance.csv'), task=a.tasks[c['case']])
        row = a.rows[-1]
        if c['method']=='maskco_base':
            training=next((t for t in audit['training'] if t['fold']==int(c['fold'])),None)
            if training:row['checkpoint_id']=training['checkpoint_sha256']
        for m in METRICS:
            if row['valid_budget_result'] and m in c and c[m] != '':
                assert math.isclose(row[m], float(c[m]), rel_tol=0, abs_tol=1e-7), (p, m)
                a.checks['crossfold_archived_cells'] += 1


def load_baselines(a):
    summary = a.load(BASELINES / 'comparison.json')
    for c in summary['rows']:
        p = ROOT / c['evidence']
        control = c['method'] in ('ortools', 'pyvrp')
        run = p.parts[p.parts.index('validation_baselines_20261021')+1] if 'validation_baselines_20261021' in p.parts else 'dev11'
        # Reused neural results stay in their original source panel; comparison.json is a cross-reference.
        if run == 'dev11' and c['method'] == 'maskco_base':
            continue
        panel = 'baseline_' + run
        if panel not in a.panels:
            a.panel(panel, BASELINES/'comparison.json', 'Historical native baseline batch; no merger with ten-method or repeat studies.', 1)
        ident = p.parent/'identity.json'
        hardware = 'Xeon Platinum 8455C / one CPU'
        if run == 'dev11':
            hardware += ' + RTX 5090'
            ident = p.parents[1]/'identity.json'
        if not ident.exists():
            ident = BASELINES/'comparison.json'
        a.add(p, panel, c['method'], run, 'historical_' + run, hardware, ident, task=a.tasks[c['case']],
              training_seed=1000 if c['method']=='directed_only' else None, control=control)
    # Preserve failed PyVRP attempts separately from the successful environment repair batch.
    for c in summary['failed_attempts']:
        p = ROOT/c['evidence']
        a.add(p, 'baseline_run01', c['method'], 'run01_failed_original', 'original_installed_package',
              'Xeon Platinum 8455C / one CPU', BASELINES/'comparison.json', control=True,task=a.tasks[c['case']])


def load_ten_methods(a):
    for phase in ('validation01', 'validation_full38'):
        panel = 'ten_run01_' + phase
        a.panel(panel, TEN/'run01/README.md', 'Historical local CPU; phase and checkpoint version remain separate.', 1)
        for folder in sorted((TEN/'run01').iterdir()):
            d = folder/phase
            if not (d/'identity.json').exists():
                continue
            identity = a.load(d/'identity.json')
            method = folder.name
            for case in ('c205','c206','c207','c208'):
                paths = [p for p in d.glob(case+'*.json')]
                if len(paths) > 1:
                    raise ValueError(f'Expected one result for {d}/{case}: {paths}')
                path=paths[0] if paths else d/(case+('_'+method.lower() if method in ('ALNS','VNS') else '')+'.json')
                a.add(path, panel, method, 'run01/'+phase,
                      phase + ':' + str(identity.get('arguments', {}).get('checkpoint', 'classical_fixed')),
                      'Intel64 Family 6 Model 140 / local one CPU', d/'identity.json',
                      training_seed=identity.get('seed') if method not in ('ALNS','VNS') else None,
                      search_seed=identity.get('seed'), adapter_identity=identity.get('adapter_sha256',identity.get('native_sources')),task=a.tasks[case])
    panel = 'ten_run04_epoch50'
    summary = a.load(TEN/'run04_cpu_resume/stage3_summary.json')
    a.panel(panel, TEN/'run04_cpu_resume/stage3_summary.json', 'Four epoch50 policies; CPU server batch. ALNS/VNS historical local results are separate.', 1)
    methods = {m['method']: m for m in summary['methods']}
    for c in summary['validation']:
        m = methods[c['method']]
        p = Path(c['evidence'])
        ident = TEN/'run04_cpu_resume/validation_inputs'/c['method']/'configuration.json'
        a.add(p, panel, c['method'], 'run04_cpu_resume', 'epoch50:' + m['checkpoint']['sha256'],
              'Xeon Platinum 8455C / server one physical CPU core', ident,
              training_seed=m['identity']['seed'], search_seed=a.load(ident)['seed'],
              author_commit=m['identity']['author_pin']['commit'], adapter_identity=m['identity']['source'],task=a.tasks[c['case']])
        if a.rows[-1]['record_present']:
            assert a.rows[-1]['net_benefit_U'] == c['selected_U']
            a.checks['stage3_archived_cells'] += 1


def load_repeat03(a, panel_override=None):
    root = EXT/'results/static_delivery/fixed_adapt_repeat03_20261022'
    config = EXT/'configs/static_delivery/fixed_adapt_repeat03_execution_v1.json'
    plan = a.load(config)
    panelroot = Path(panel_override) if panel_override else root/'remote/repeat03/outputs/panel'
    proof = panelroot/'independent_verification.json'
    receipt = root/'remote/repeat03/download_verification.json'
    # No reading of an in-progress cell directory: a closed, independently audited download is required.
    admitted = proof.exists() and receipt.exists()
    if admitted:
        verification, download = a.load(proof), a.load(receipt)
        admitted = (verification.get('status') == 'PASS_FULL_705' and
                    verification.get('cells') == 705 and download.get('all_SHA_match') is True and
                    download.get('exit_code') == 0 and (panelroot/'checkpoint_lock_before_evaluation.json').exists())
        if admitted:
            admitted=all((panelroot/'cells'/f"cell_{c['id']:04d}.json").exists() for c in plan['cells'])
    if not admitted:
        state = a.load(root/'current_run_state.json')
        a.panel('repeat03', config, 'Awaiting closed archived download and PASS_FULL_705; active outputs are not read.', 4,
                status='PENDING_ARCHIVED_FULL_705', target_cells=705, local_snapshot_completed_solves=state.get('completed_solves'),
                local_snapshot_completed_models=state.get('completed_models'), primary_status='NOT_COMPLETE',
                primary_delta_U=None, local_snapshot_source=relative(root/'current_run_state.json'))
        training = {(s['fold'],s['repeat']):s for s in plan['training']}
        for cell in plan['cells']:
            spec=training.get((cell['fold'],cell['repeat'])) if cell['method']=='maskco_base' else None
            a.pending.append(dict(panel='repeat03',expected_cell_id=cell['id'],fold=cell['fold'],
                 geometry=GEOMETRY[cell['fold']],instance=cell['case'],method=NAMES[cell['method']],
                 training_repeat=cell['repeat'],training_seed=spec['train_seed'] if spec else None,
                 search_seed=cell['search_seed'],budget_s=60,completion_status='PENDING_ARCHIVE',
                 net_benefit_U=None,raw_path=None,config=relative(config)))
        return
    lock = a.load(panelroot/'checkpoint_lock_before_evaluation.json')
    assert len(lock) == 12
    a.panel('repeat03', proof, 'Fixed conditional repetition; inherited repeat02 training provenance retained.', 4)
    training = {(s['fold'], s['repeat']):s for s in plan['training']}
    for cell in plan['cells']:
        t = training.get((cell['fold'],cell['repeat'])) if cell['method']=='maskco_base' else None
        a.add(panelroot/'cells'/f"cell_{cell['id']:04d}.json", 'repeat03', cell['method'], 'repeat03',
              'fixed1440_mask20_remove10_top8' if t else 'fixed_classical_repeat_v1',
              'Xeon Platinum 8455C / CPU18' + (' + shared RTX 5090 GPU0' if t else ''),
              panelroot/f"identity_search_fold{cell['fold']}.json", training_seed=t['train_seed'] if t else None, search_seed=cell['search_seed'],
              repeat=cell['repeat'], training_source_batch='repeat02' if t and cell['fold']<2 else ('repeat03' if t else None),
              expected_cell_id=cell['id'])
        result = read(panelroot/'cells'/f"cell_{cell['id']:04d}.json")
        assert result['cell']==cell and result['search_seed']==cell['search_seed']


# Budget, task identity and hardware are always part of aggregation strata.
STRATA = ('panel','method','method_version','objective','model_id','profile','quality_threshold',
          'value_multiplier','hardware','budget_s','timing_contract')


def summaries(rows, keys):
    result = []
    for key, rs in groups(rows, keys).items():
        record = dict(zip(keys, key))
        n = len(rs)
        valid = [r for r in rs if r['valid_budget_result']]
        record.update(expected_cells=n, observed_cells=sum(r.get('record_present',True) for r in rs),
                      valid_cells=len(valid), failed_cells=sum(r.get('failed',False) for r in rs),
                      missing_cells=sum(not r.get('record_present',True) for r in rs),
                      infeasible_cells=sum(r.get('hard_feasible') is False for r in rs),
                      feasibility_unknown_cells=sum(r.get('hard_feasible') is None for r in rs),
                      feasible_rate_expected=sum(r.get('hard_feasible') is True for r in rs)/n,
                      feasible_rate_known=(sum(r.get('hard_feasible') is True for r in rs)/sum(r.get('hard_feasible') is not None for r in rs)
                         if any(r.get('hard_feasible') is not None for r in rs) else None),
                      valid_rate_expected=len(valid)/n,
                      n_instances=len({(r['fold'],r['instance']) for r in rs}),
                      n_training_seeds=len({r['training_seed'] for r in rs if r['training_seed'] is not None}),
                      n_search_seeds=len({r['search_seed'] for r in rs}),
                      complete=len(valid)==n,
                      raw_paths=sorted({r['raw_path'] for r in rs}))
        record['aggregation']='solve_cell_mean; primary effects use geometry_equal_weight tables'
        for metric in METRICS:
            record[metric] = mean([r[metric] for r in valid]) if len(valid)==n else None
            record['available_mean_'+metric] = mean([r[metric] for r in valid])
        result.append(record)
    return result


def hierarchical(rows):
    """Training repeats -> search seeds -> instance -> geometry, requiring each expected cell."""
    instances = []
    for key, rs in groups(rows, STRATA+('fold','geometry','instance')).items():
        item = dict(zip(STRATA+('fold','geometry','instance'), key))
        seedgroups = groups(rs, ('search_seed',))
        item.update(complete=all(r['valid_budget_result'] for r in rs),
                    expected_cells=len(rs), valid_cells=sum(r['valid_budget_result'] for r in rs),
                    raw_paths=[r['raw_path'] for r in rs])
        for metric in METRICS:
            seed_means = [mean([r[metric] for r in group]) if all(r[metric] is not None for r in group) else None
                          for group in seedgroups.values()]
            item[metric] = mean(seed_means) if all(x is not None for x in seed_means) else None
        instances.append(item)
    geometry = []
    for key, rs in groups(instances, STRATA+('fold','geometry')).items():
        item = dict(zip(STRATA+('fold','geometry'),key))
        item.update(n_instances=len(rs),complete=all(r['complete'] for r in rs),raw_paths=sum((r['raw_paths'] for r in rs),[]))
        for metric in METRICS:
            values=[r[metric] for r in rs]
            item[metric]=mean(values) if all(v is not None for v in values) else None
            item['available_mean_'+metric]=mean(values)
        geometry.append(item)
    macro=[]
    for key,rs in groups(geometry,STRATA).items():
        item=dict(zip(STRATA,key))
        item.update(geometries=len(rs),n_instances=sum(r['n_instances'] for r in rs),
                    complete=all(r['complete'] for r in rs),raw_paths=sum((r['raw_paths'] for r in rs),[]))
        for metric in METRICS:
            values=[r[metric] for r in rs]
            item[metric]=mean(values) if all(v is not None for v in values) else None
        macro.append(item)
    return instances,geometry,macro


def paired(rows):
    search_pairs=[]
    # The panel is a registered batch; CPU/GPU differences are disclosed in each pair.
    keys=('panel','objective','model_id','profile','quality_threshold','value_multiplier','budget_s',
          'timing_contract','fold','geometry','instance','search_seed')
    for key,rs in groups([r for r in rows if r['objective']=='publication_net_benefit_U'],keys).items():
        methods=groups(rs,('method',))
        for (left,leftrows),(right,rightrows) in itertools.combinations(sorted(methods.items()),2):
            left,right=left[0],right[0]
            # One method/version/hardware per arm; no implicit best-checkpoint selection.
            assert len({(r['method_version'],r['hardware']) for r in leftrows})==1
            assert len({(r['method_version'],r['hardware']) for r in rightrows})==1
            item=dict(zip(keys,key))
            item.update(left=left,right=right,left_version=leftrows[0]['method_version'],right_version=rightrows[0]['method_version'],
                        left_hardware=leftrows[0]['hardware'],right_hardware=rightrows[0]['hardware'],
                        hardware_matched=leftrows[0]['hardware']==rightrows[0]['hardware'],
                        left_cells=len(leftrows),right_cells=len(rightrows),
                        complete=all(r['valid_budget_result'] for r in leftrows+rightrows),
                        left_raw_paths=[r['raw_path'] for r in leftrows],right_raw_paths=[r['raw_path'] for r in rightrows])
            for metric in METRICS:
                item['delta_'+metric]=(mean([r[metric] for r in leftrows])-mean([r[metric] for r in rightrows])) if item['complete'] else None
            search_pairs.append(item)
    # Sort orientation presents MASKCO minus each comparator, ALNS minus other methods otherwise.
    for r in search_pairs:
        if r['right']=='MASKCO-base' or (r['left']!='MASKCO-base' and r['right']=='ALNS'):
            for x,y in [('left','right'),('left_version','right_version'),('left_hardware','right_hardware'),
                        ('left_cells','right_cells'),('left_raw_paths','right_raw_paths')]:
                r[x],r[y]=r[y],r[x]
            for m in METRICS:
                if r['delta_'+m] is not None:r['delta_'+m]*=-1
    casekeys=tuple(k for k in keys if k!='search_seed')+('left','right','left_version','right_version','left_hardware','right_hardware')
    instances=[]
    for key,rs in groups(search_pairs,casekeys).items():
        r=dict(zip(casekeys,key));r.update(n_search_seeds=len(rs),complete=all(s['complete'] for s in rs),
                 raw_paths=sum((s['left_raw_paths']+s['right_raw_paths'] for s in rs),[]))
        for m in METRICS:r['delta_'+m]=mean([s['delta_'+m] for s in rs]) if r['complete'] else None
        instances.append(r)
    return search_pairs,instances


def pair_macro(instances, panels):
    keys=('panel','objective','model_id','profile','quality_threshold','value_multiplier','budget_s',
          'timing_contract','left','right')
    result=[]
    for key,rs in groups(instances,keys).items():
        r=dict(zip(keys,key));gs=groups(rs,('geometry',))
        complete=all(x['complete'] for x in rs) and len(gs)==panels[r['panel']]['expected_geometries']
        r.update(geometries=len(gs),n_instances=len(rs),status='COMPLETE_DESCRIPTIVE' if complete else 'NOT_COMPLETE',
                 raw_paths=sum((x['raw_paths'] for x in rs),[]))
        for m in METRICS:
            values=[mean([x['delta_'+m] for x in g]) for g in gs.values()]
            r['delta_'+m]=mean(values) if complete else None
        result.append(r)
    return result


def variability(rows):
    keys=STRATA+('fold','geometry','instance')
    result=[]
    for key,rs in groups(rows,keys).items():
        seeds=groups(rs,('training_seed',));model_means=[]
        for (seed,),group in seeds.items():
            values=[r['net_benefit_U'] for r in group]
            complete=all(v is not None for v in values)
            r=dict(zip(keys,key));r.update(level='search_within_fixed_model',training_seed=seed,
                 n_search_seeds=len(values),complete=complete,mean_U=mean(values) if complete else None,
                 sd_U=st.stdev(values) if complete and len(values)>1 else None,raw_paths=[x['raw_path'] for x in group])
            result.append(r)
            model_means.append(r['mean_U'])
        if rs[0]['training_seed'] is not None:
            complete=all(v is not None for v in model_means)
            r=dict(zip(keys,key));r.update(level='between_training_seed_means',training_seed=None,
                 n_training_seeds=len(seeds),complete=complete,mean_U=mean(model_means) if complete else None,
                 sd_U=st.stdev(model_means) if complete and len(model_means)>1 else None,raw_paths=[x['raw_path'] for x in rs])
            result.append(r)
    return result


def method_states(a):
    config=ROOT/'CC_Compare/configs/methods.json'
    d=a.load(config)
    return [dict(method=m['method'],status=m['status'],development_baseline_usable=m.get('development_baseline_usable'),
                 formal_comparison_qualified=m.get('formal_comparison_qualified'),training_updates=m.get('training_updates'),
                 trained_checkpoint=m.get('trained_checkpoint'),current_result=m.get('current_result'),
                 evidence=m.get('current_evidence'),recipe=m.get('recipe'),source=relative(config)) for m in d['methods']]


def comparison_coverage(states, pairmeans):
    rows=[]
    for state in states:
        method=state['method']
        available=[r for r in pairmeans if r['left']=='MASKCO-base' and r['right']==method]
        if method in ('OR-Tools','PyVRP'):
            status='DISTANCE_PROXY_SEPARATE';reason='Different optimization objective; invalid frozen-constraint U stays null.'
        elif available:
            status='ARCHIVED_DESCRIPTIVE_PAIRS';reason='Fixed crossfold development panel; same host and wall budget, neural GPU and classical CPU disclosed.'
        elif state['development_baseline_usable']:
            status='PENDING_MATCHED_BATCH';reason='Archived neural CPU validation has a different batch/hardware from MASKCO; no cross-batch subtraction.'
        else:
            status='CURRENT_ACCEPTANCE_NOT_PASSED';reason='Historical validation remains historical; current branch has no qualified new validation result.'
        rows.append(dict(reference_method='MASKCO-base',method=method,status=status,reason=reason,
             current_method_status=state['status'],available_panels=[r['panel'] for r in available],
             n_paired_instances=[r['n_instances'] for r in available],formal_comparison_qualified=False))
    return rows


def inventory(a):
    roots=[EXT/'results/static_delivery',ROOT/'CC_Compare/results']
    included={r['raw_path'] for r in a.rows}
    rows=[]
    for root in roots:
        for folder in sorted(root.iterdir()):
            if not folder.is_dir():continue
            n=sum(p.startswith(relative(folder)+'/') for p in included)
            rows.append(dict(directory=relative(folder),selected_raw_records=n,
                 treatment='SELECTED_ARCHIVED_PER_INSTANCE' if n else 'CATALOG_ONLY',
                 reason='Active or legacy objective / train-only mechanism / audit or source material; use a separately declared adapter.'))
    for label in ('fixed_adapt_repeat_20261022','fixed_adapt_repeat02_20261022'):
        p=EXT/'results/static_delivery'/label/'report_summary.json'
        if p.exists():
            d=a.load(p)
            rows.append(dict(directory=relative(p.parent),selected_raw_records=0,treatment='INCOMPLETE_BATCH',
                 status=d.get('status'),primary_status='NOT_COMPLETE',primary_delta_U=None,source=relative(p)))
    return rows


def verify_reference_summaries(a, macro):
    audit=a.load(CROSS/'crossfold_audit.json')
    checked=[]
    for ref in audit['geometry_macro']:
        method=NAMES[ref['method']]
        # Geometry macro can span declared source runs and model versions in this registered panel.
        subset=[r for r in a.rows if r['panel']=='crossfold_v3_development' and r['method']==method]
        expected=mean([mean([r['net_benefit_U'] for r in subset if r['geometry']==g]) for g in GEOMETRY.values()])
        if any(r['net_benefit_U'] is None for r in subset):
            checked.append(dict(reference=relative(CROSS/'crossfold_audit.json'),method=method,status='NOT_COMPLETE',pipeline_value=None))
            continue
        assert math.isclose(expected,ref['net_benefit_U'],abs_tol=1e-7)
        checked.append(dict(reference=relative(CROSS/'crossfold_audit.json'),method=method,
                            field='geometry_macro.net_benefit_U',pipeline_value=expected,archived_value=ref['net_benefit_U'],difference=expected-ref['net_benefit_U']))
    return checked


def write_report(out,tables,panels):
    lines=['# 静态冷链结果与论文图表','',
        '归档开发结果按预登记面板、目标、硬件和时间预算分别汇总。所有金额均为U；距离为km，车辆数为实际使用路线数。',
        '',f"已读取{len(tables['per_record'])}条逐实例记录、{len(tables['anytime_per_record'])}条时间端点。每条记录保留来源路径和JSON字段位置。",'',
        '## 四几何开发参照','',
        '|方法|几何等权净效益U|品质价值损失U|距离km|制冷费用U|车辆数|',
        '|---|---:|---:|---:|---:|---:|']
    for r in tables['geometry_equal_weight']:
        if r['panel']=='crossfold_v3_development':
            vals=[r[m] for m in ('net_benefit_U','quality_loss_value_U','distance_km','refrigeration_cost_U','used_vehicles')]
            lines.append('|'+r['method']+'|'+'|'.join('NOT_COMPLETE' if v is None else f'{v:.6f}' for v in vals)+'|')
    lines+=['','|配对方向|几何等权ΔU|实例数|','|---|---:|---:|']
    for r in tables['paired_geometry_equal_weight']:
        if r['panel']=='crossfold_v3_development' and r['left']=='MASKCO-base':
            val=r['delta_net_benefit_U']
            lines.append(f"|{r['left']} − {r['right']}|{'NOT_COMPLETE' if val is None else f'{val:.6f}'}|{r['n_instances']}|")
    lines+=['','跨折参照为47个已开发可见实例、单开发训练种子和单搜索种子的描述性结果。神经方法使用单GPU与单CPU，经典方法使用同服务器单CPU，二者按相同60秒在线预算配对。源运行编号另存，不将四折解释为未见空间总体样本。',
        '', '## 对比方法与批次','',
        '|方法|当前状态|与主模型的比较覆盖|','|---|---|---|']
    for r in tables['comparison_coverage']:lines.append(f"|{r['method']}|{r['current_method_status']}|{r['status']}|")
    lines+=['','run04四个epoch50神经检查点在同服务器CPU上完成的四例验证独立展示；run01本地CPU首轮与38更新版本分别展示。历史候选的成绩不会升级其当前训练验收身份。',
        '', '## 重复评估接入','',
        f"repeat03：**{panels['repeat03']['archive_status']}**。"]
    if panels['repeat03']['archive_status']=='PENDING_ARCHIVED_FULL_705':
        lines+=['主要ΔU为**NOT_COMPLETE**。705项预登记单元保存在`pending_cells.csv`，指标为空；本地进度快照只作为状态来源。完整回收证明、12模型检查点锁和PASS_FULL_705就绪后才读取该批求解记录。']
    else:
        lines+=['已接入封存的705项求解，训练重复、搜索重复、实例和几何逐层汇总；继承repeat02训练模型的来源另列。']
    lines+=['','repeat01、repeat02的未完成批次保存在`inventory.csv`，不填写缺失性能。',
        '', '## 图表与回溯','',
        '图形包括净效益与品质损失、费用分解、逐实例配对差值、分几何结果及1/10/60秒端点曲线。`figure_index.json`逐图指向输入表，`figure_captions.md`提供可复用图注。每幅图各存PDF、SVG和300dpi PNG。',
        '', '`per_record.csv`的`raw_path`与`score_pointer`定位原JSON；汇总表中的`raw_paths`可追到所有贡献记录。`reference_reconciliation.csv`对应原跨折报告。独立回读结果见`independent_reconciliation.json`。',
        '', '## 统计口径与已知限制','',
        '重复实验按训练重复→搜索重复→实例→几何依次平均。同一个经典控制不复制成多个训练重复。训练均值的样本标准差和固定权重的搜索标准差单列，单次观测的标准差为空。',
        '', '原正式协议的十个独立重复、重复层几何等权差值精确双侧符号检验及三项Holm家族保持原定义；当前开发数据只作描述。不同批次不作隐式配对。',
        '', '可行性、运行失败和缺失分开计数；可行率同时提供预期单元分母与可判定可行性分母。运行失败且没有合法输出时，可行性为未知。任一预期单元缺失时，完整指标为空，已有子集均值仅在available_mean字段提供。',
        '', '距离代理控制的原路线存在冻结品质约束违规，净效益为空；其失败/违规状态图独立展示。其他旧目标、train诊断和机制实验仅列目录清单，各自原始材料继续作为其目标下的证据。',
        '', '公开基准只有四组独立几何；同实例的搜索重复、不同时间窗变体和轨迹重放次数均不增加独立空间样本量。']
    (out/'REPORT.md').write_text('\n'.join(lines)+'\n',encoding='utf-8')


def run(out, repeat03_panel=None):
    out=Path(out).resolve()
    if not out.is_relative_to(HERE):raise ValueError('Output must stay in the exclusive results_pipeline directory')
    out.mkdir(parents=True,exist_ok=False)
    a=Archive()
    load_crossfold(a);load_baselines(a);load_ten_methods(a);load_repeat03(a,repeat03_panel)
    pins=a.load(ROOT/'CC_Compare/configs/SOURCE_PINS.json')
    pinmap={p['method']:p for p in pins}
    for row in a.rows:
        row['author_commit']=row.get('author_commit',pinmap.get(row['method'],{}).get('commit'))
        row['author_pin_source']='CC_Compare/configs/SOURCE_PINS.json' if row['method'] in pinmap else None
        # Preserve the recorded runtime implementation; a pinned source is not a binary-build claim.
        if row['hardware_evidence']:
            identity=a.load(ROOT/row['hardware_evidence'])
            row['runtime_identity_source']=row['hardware_evidence']
            if row['cpu_affinity'] is None:
                row['cpu_affinity']=identity.get('cpu_affinity',identity.get('affinity'))
            row['runtime_versions']=identity.get('versions',identity.get('dependencies'))
            row['adapter_identity']=row.get('adapter_identity',identity.get('native_sources',identity.get('adapter_sha256')))
    # Reject duplicate experimental cells rather than silently double-counting them.
    keys=STRATA+('fold','instance','training_seed','search_seed')
    assert all(len(v)==1 for v in groups(a.rows,keys).values())
    states=method_states(a)
    tables={'per_record':a.rows,'anytime_per_record':a.endpoints,
            'batch_summary':summaries(a.rows,STRATA),
            'source_batch_summary':summaries(a.rows,STRATA+('source_batch','fold','geometry')),
            'method_states':states,'inventory':inventory(a),'variability':variability(a.rows),
            'pending_cells':a.pending}
    instances,geometry,macro=hierarchical(a.rows)
    # Model versions for the four predeclared folds differ only in stored checkpoint provenance;
    # recipe identity is fixed across folds. Other batches are never merged.
    for r in macro:
        r['expected_geometries']=a.panels[r['panel']]['expected_geometries']
        if r['geometries']!=r['expected_geometries']:
            r['complete']=False
            for m in METRICS:r[m]=None
    tables.update(per_instance=instances,per_geometry=geometry,geometry_equal_weight=macro)
    searchpairs,casepairs=paired(a.rows)
    tables.update(paired_by_search_seed=searchpairs,paired_by_instance=casepairs,
                  paired_geometry_equal_weight=pair_macro(casepairs,a.panels))
    tables['comparison_coverage']=comparison_coverage(states,tables['paired_geometry_equal_weight'])
    curve=[]
    for (t,),rs in groups(a.endpoints,('seconds',)).items():
        _,gs,ms=hierarchical(rs)
        for r in gs:r['seconds']=t
        for r in ms:
            r['seconds']=t
            if r['geometries']!=a.panels[r['panel']]['expected_geometries']:
                for m in METRICS:r[m]=None
                r['complete']=False
        curve.extend(ms)
    tables['anytime_geometry_equal_weight']=curve
    references=verify_reference_summaries(a,macro)
    tables['reference_reconciliation']=references
    for name,data in tables.items():csvout(out/(name+'.csv'),data)
    save(out/'tables.json',tables)
    save(out/'panels.json',list(a.panels.values()))
    inference=dict(status='DESCRIPTIVE_ONLY',repeat03_status=a.panels['repeat03']['archive_status'],
         formal_sign_test_status='NOT_APPLICABLE_DEVELOPMENT_DATA',
         formal_family=['modified_MaskCO - objective_adapted_MaskCO','modified_MaskCO - full_objective_ALNS','modified_MaskCO - full_objective_VNS'],
         formal_protocol='ten independent repetition-level four-geometry macro differences; exact two-sided sign test, zeros dropped; Holm family alpha 0.05',
         current_protocol='training repeats -> search seeds -> instance -> geometry equal weight; classic controls occur once per search seed',
         independent_spatial_groups=4,p_values=None,
         primary_repeat03_delta_U=next((r['delta_net_benefit_U'] for r in tables['paired_geometry_equal_weight'] if r['panel']=='repeat03' and r['left']=='MASKCO-base' and r['right']=='ALNS'),None))
    save(out/'statistics_protocol.json',inference)
    save(out/'validation.json',dict(status='PASS_LOCAL_EXTRACTION_AND_AGGREGATION',checks=dict(a.checks),
         reference_reconciliations=len(references),raw_records=len(a.rows),endpoint_records=len(a.endpoints),
         source_paths=len({r['raw_path'] for r in a.rows}),solver_calls=0,route_evaluator_calls=0))
    save(out/'run.json',dict(created_utc=datetime.now(timezone.utc).isoformat(),python=platform.python_version(),
         source_root=str(ROOT),output=str(out),inputs=sorted(a.inputs),formal_test=False,
         inference_status='DESCRIPTIVE_ONLY',repeat03_archive_status=a.panels['repeat03']['archive_status']))
    from plot_figures import build
    build(out,tables)
    write_report(out,tables,a.panels)
    return a,tables


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--out',type=Path,required=True,help='New child directory under results_pipeline')
    p.add_argument('--repeat03-panel',type=Path,help='Closed downloaded panel; requires official download receipt and PASS_FULL_705')
    args=p.parse_args()
    a,tables=run(args.out,args.repeat03_panel)
    print(json.dumps(dict(output=str(args.out),records=len(a.rows),endpoints=len(a.endpoints),
         panels=len(a.panels),repeat03=a.panels['repeat03']['archive_status']),ensure_ascii=False))


if __name__=='__main__':main()
