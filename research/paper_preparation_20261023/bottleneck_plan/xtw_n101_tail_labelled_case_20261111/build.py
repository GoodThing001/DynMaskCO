"""Build the one approved XTW task and its locked worker payload."""
import hashlib
import json
from pathlib import Path
import shutil

from xtw_adapter import mapped_source

HERE = Path(__file__).resolve().parent
ROOT = next(p for p in HERE.parents if (p / 'C-VRP_Cold-chainVehicleRoutingProblem/scripts/project_paths.py').is_file())
OLD = HERE.parent / 'fixed_count_regroup_20261110'
REMOTE = '/home/hzeng/project/MASKCO-Main/_xtw01r'


def read(path):
    return json.loads(path.read_text(encoding='utf-8'))


def write(path, value):
    with path.open('x', encoding='utf-8', newline='\n') as stream:
        json.dump(value, stream, ensure_ascii=False, indent=2)
        stream.write('\n')


def main():
    source = HERE.parent / 'tail_labelled_geometry_confirmation_20261111/source_file_review01/originals/XTW-n101.vrp'
    shutil.copyfile(source, HERE / 'XTW-n101.vrp')
    data = mapped_source(HERE / 'XTW-n101.vrp')
    write(HERE / 'derived_instance.json', data)
    original = read(OLD / 'round13_native_online/plan.json')
    locked = read(HERE / 'protocol_lock.json')
    identity = dict(case=data['case'], fold=0, role='validation',
                    source_sha256=hashlib.sha256((HERE / 'derived_instance.json').read_bytes()).hexdigest(),
                    geometry_sha256=hashlib.sha256(json.dumps([r[1:3] for r in data['nodes']], separators=(',', ':')).encode()).hexdigest(),
                    condition=dict(profile='main_Product1', minimum_quality=.8, value_multiplier=1),
                    model_sha256=original['cells'][0]['task_identity']['model_sha256'])
    cells = [dict(cell, task_identity=identity) for cell in locked['cells']]
    payload = {
        'native_tail.py': OLD / 'round13_native_online/native_tail.py',
        'native_screen.py': OLD / 'round13_native_online/screen.py',
        'regroup.cpp': OLD / 'round12_native/regroup.cpp',
        'tail_kernel.py': OLD / 'round04_5090/screen.py',
        'kernel.py': OLD / 'round01_5090/screen.py',
        'round02_kernel.py': OLD / 'round02_5090/screen.py',
        'fixed_count_regroup.py': ROOT / 'C-VRP_Cold-chainVehicleRoutingProblem/scripts/static_profit/fixed_count_regroup.py',
        'checkpoint_catalog.json': ROOT / '_ofs01/recovered/source/checkpoint_catalog.json',
    }
    executed = read(OLD / 'round13_native_online/launch_intent.json')['inputs']
    for name, path in payload.items():
        expected = executed['screen.py' if name == 'native_screen.py' else name]
        if hashlib.sha256(path.read_bytes()).hexdigest() != expected:
            raise ValueError('locked executed input differs: ' + name)
        shutil.copyfile(path, HERE / name)
    worker = (OLD / 'round05_online/screen.py').read_text(encoding='utf-8')
    changes = {
        '"""Forty paired train cells on the unchanged frozen search and audit bindings."""':
            '"""Single external-case controller on the frozen search and audit bindings."""',
        "ProfitTask(cell['case'], fold=0, role='train')":
            "ProfitTask(cell['case'], fold=cell['fold'], role=cell['role'])",
        "'RTX 5090' not in device['name']":
            "not any(label in device['name'] for label in ('RTX 5090', 'RTX 3080'))",
        '            save_state()\n            with protection(300,':
            "            save_state()\n            from xtw_adapter import admit\n            with protection(120, deadline-len(plan['cells'])*CELL_OUTER-POST_SECONDS-600):\n                admit(plan, quota, out)\n            with protection(600,",
        "len(accounting['records']) != 1 + 2*len(plan['cells'])":
            "len(accounting['records']) != 2 + 2*len(plan['cells'])",
    }
    for old, new in changes.items():
        if worker.count(old) != 1:
            raise ValueError('explicit external-entry binding location changed')
        worker = worker.replace(old, new)
    (HERE / 'pilot_worker.py').write_text(worker, encoding='utf-8', newline='\n')
    # The reused budget function has no numerical/model imports.
    import importlib.util
    spec = importlib.util.spec_from_file_location('xtw_budget_builder', HERE / 'pilot_worker.py')
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    module.ARMS = tuple(locked['arms'])
    budget = module.budget(cells)
    if budget['limits'] != locked['limits']:
        raise ValueError('locked integer pool derivation differs')
    plan = dict(cells=cells, dependencies=original['dependencies'], frozen_root=original['frozen_root'],
                checkpoints=original['checkpoints'], paths=dict(root=REMOTE, workspace=REMOTE),
                scope_file=REMOTE + '/scope.json', worker_entry=REMOTE + '/screen.py',
                runtime=original['runtime'], derived_sha256=identity['source_sha256'],
                derived_geometry_sha256=identity['geometry_sha256'], **budget)
    scope = read(OLD / 'round13_native_online/scope.json')
    scope.update(scope_id='maskco_xtw01r', allowed=[dict(fold=0, role='validation', case=data['case']),
                                                dict(fold=0, role='train', case='r101')])
    write(HERE / 'plan.json', plan)
    write(HERE / 'scope.json', scope)
    write(HERE / 'payload_binding.json', dict(method='TAIL_LABELLED', original_launch=str(OLD / 'round13_native_online/launch_intent.json'),
         unchanged_algorithm_files=list(payload), entry_only_changes=list(changes.values()),
         case_identity=identity, source_mapping=data['mapping'], role='external_transfer_case'))
    print(json.dumps(dict(status='BUILT', cells=len(cells), actual_route_evaluations=0, limits=budget['limits'])))


if __name__ == '__main__':
    main()
