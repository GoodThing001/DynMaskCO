"""Submit the locked pilot once, or recover its existing output."""
import argparse
from pathlib import Path, PurePosixPath
import sys

from screen import ARMS, budget

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from remote_round import EXT, ROOT, digest, observe, read, submit

ARCHIVE = ROOT / '_ofs01/recovered/source'
REMOTE = PurePosixPath('/home/hzeng/project/MASKCO-Main/_fcr05r')


def pilot():
    fourth = HERE.parent / 'round04_5090'
    if read(fourth / 'summary.json')['decision'] != 'PROCEED_ONLINE_PILOT':
        raise ValueError('the archived opportunity gate was not met')
    archive_plan = read(fourth / 'plan.json')
    prior = read(ARCHIVE / 'execution.json')
    scope = read(ARCHIVE / 'scope.json')
    source = {r['case']: r for r in archive_plan['sources']}
    chosen = []
    for geometry, n in (('RC', 15), ('R', 23)):
        cases = sorted(c for c, r in source.items() if r['geometry'] == geometry)
        if len(cases) != n:
            raise ValueError('pilot cohort differs from the frozen archive')
        chosen.extend(cases[i*(n-1)//3] for i in range(4))
    cells = []
    for i, case in enumerate(chosen):
        shift = i % len(ARMS)
        for arm in ARMS[shift:] + ARMS[:shift]:
            identity = source[case]['task']
            cells.append(dict(id=f'{case}_8500_{arm}', case=case, search_seed=8500, fold=0,
                              role='train', arm=arm, geometry=source[case]['geometry'], seconds=60,
                              task_identity={k: identity[k] for k in ('case', 'fold', 'role', 'condition',
                                                                     'source_sha256', 'geometry_sha256', 'model_sha256')}))
    scope['scope_id'] = 'maskco_fcr05r'
    scope['allowed'] = [r for r in scope['allowed'] if r['case'] in set(chosen) | {'r101'}]
    dependencies = dict(archive_plan['dependencies'])
    for name in ('canonical_split_entry.py', 'canonical_split_runtime.py', 'canonical_split_bindings.py',
                 'canonical_split_report.py', 'ofs_budget.py', 'ofs_search.py', 'ofs_core.py',
                 'c_search.py', 'split_core.py', 'split_records.py', 'timed_search.py', 'profit_search.py',
                 'profit_neural.py', 'action_calibration_mechanism_v2.py', 'economic_shortlist_phaseA.py'):
        path = f'{EXT}/scripts/static_profit/{name}'
        dependencies[path] = digest(ARCHIVE / path)
    plan = dict(cells=cells, frozen_root=archive_plan['frozen_root'], dependencies=dependencies,
                checkpoints=prior['checkpoints'], paths=dict(workspace=str(REMOTE), root=str(REMOTE)),
                scope_file=str(REMOTE/'scope.json'), worker_entry=str(REMOTE/'screen.py'),
                runtime=dict(cpu=0, gpu=1, threads=1), **budget(cells))
    return plan, scope


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('action', choices=('launch', 'observe'))
    if parser.parse_args().action == 'observe':
        observe(HERE)
    else:
        plan, scope = pilot()
        submit(HERE, '_fcr05r', plan, scope,
               {'screen.py': HERE / 'screen.py', 'tail_kernel.py': HERE.parent / 'round04_5090/screen.py',
                'kernel.py': HERE.parent / 'round01_5090/screen.py',
                'round02_kernel.py': HERE.parent / 'round02_5090/screen.py',
                'fixed_count_regroup.py': ROOT / EXT / 'scripts/static_profit/fixed_count_regroup.py',
                'checkpoint_catalog.json': ARCHIVE / 'checkpoint_catalog.json'},
               seconds=3600, cpu=plan['runtime']['cpu'], gpu=plan['runtime']['gpu'],
               prepare='screen.configure_runtime(p)\nscreen.qualify(r,p)')
