"""One submit and exit-verified recovery for the complete train matrix."""
import argparse
import importlib.util
import itertools
import math
from pathlib import Path, PurePosixPath
import sys
import time

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from remote_round import EXT, ROOT, digest, observe, read, submit

REMOTE = PurePosixPath('/home/hzeng/project/MASKCO-Main/_fcr06r')
PILOT = HERE.parent/'round05_online'
ARCHIVE = ROOT/'_ofs01/recovered/source'


def full_plan():
    if read(PILOT/'summary.json')['decision'] != 'ADVANCE_FULL_DEVELOPMENT':
        raise ValueError('the actual 60-second pilot did not pass')
    spec = importlib.util.spec_from_file_location('pilot_worker', PILOT/'screen.py')
    worker = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(worker)
    prior = read(PILOT/'plan.json')
    sources = read(HERE.parent/'round04_5090/plan.json')['sources']
    ids = {r['case']: r for r in sources}
    rc = sorted(c for c, r in ids.items() if r['geometry'] == 'RC')
    r = sorted(c for c, row in ids.items() if row['geometry'] == 'R')
    if len(rc) != 15 or len(r) != 23 or len(ids) != 38:
        raise ValueError('full development case coverage')
    cases = [c for pair in itertools.zip_longest(rc, r) for c in pair if c is not None]
    cells = []
    for block, (case, seed) in enumerate(itertools.product(cases, (8501, 8502))):
        shift = block % len(worker.ARMS)
        for arm in worker.ARMS[shift:] + worker.ARMS[:shift]:
            identity = ids[case]['task']
            cells.append(dict(id=f'{case}_{seed}_{arm}', case=case, search_seed=seed, fold=0,
                              role='train', arm=arm, geometry=ids[case]['geometry'], seconds=60,
                              task_identity={k: identity[k] for k in ('case', 'fold', 'role', 'condition',
                                                                     'source_sha256', 'geometry_sha256', 'model_sha256')}))
    scope = read(ARCHIVE/'scope.json')
    if {x['case'] for x in scope['allowed']} != set(cases):
        raise ValueError('scope does not match train matrix')
    scope['scope_id'] = 'maskco_fcr06r'
    plan = dict(cells=cells, frozen_root=prior['frozen_root'], dependencies=prior['dependencies'],
                checkpoints=prior['checkpoints'], paths=dict(workspace=str(REMOTE), root=str(REMOTE)),
                scope_file=str(REMOTE/'scope.json'), worker_entry=str(REMOTE/'screen.py'),
                runtime=prior['runtime'], **worker.budget(cells))
    return plan, scope


def launch():
    started = read(HERE/'activity_start.json')
    remaining = started['total_wall_cap_s'] - (time.perf_counter() - started['started_monotonic_s'])
    outer = min(30_000, math.floor(remaining - 1_800 - 180))
    if outer < 29_005:
        raise TimeoutError('insufficient continuous time for the worker and recovery reserve')
    plan, scope = full_plan()
    files = {'screen.py': PILOT/'screen.py',
             'tail_kernel.py': HERE.parent/'round04_5090/screen.py',
             'kernel.py': HERE.parent/'round01_5090/screen.py',
             'round02_kernel.py': HERE.parent/'round02_5090/screen.py',
             'fixed_count_regroup.py': ROOT/EXT/'scripts/static_profit/fixed_count_regroup.py',
             'checkpoint_catalog.json': ARCHIVE/'checkpoint_catalog.json'}
    previous = read(PILOT/'launch_intent.json')['inputs']
    if any(digest(source) != previous[name] for name, source in files.items()):
        raise ValueError('accepted pilot source changed')
    files['pilot_worker.py'] = files.pop('screen.py')
    files['screen.py'] = HERE/'screen.py'
    submit(HERE, '_fcr06r', plan, scope, files, seconds=outer, cpu=plan['runtime']['cpu'],
           gpu=plan['runtime']['gpu'], prepare='screen.configure_runtime(p)\nscreen.qualify(r,p)')


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('action', choices=('launch', 'observe'))
    if parser.parse_args().action == 'observe':
        observe(HERE)
    else:
        launch()
