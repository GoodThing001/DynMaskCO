"""Replay two audited C parents from the complete full-development archive."""
import argparse
import gzip
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from remote_round import EXT, ROOT, observe, read, submit


def source_plan():
    full = HERE.parent/'round06_full'
    if read(full/'summary.json')['status'] != 'COMPLETE':
        raise ValueError('full reference batch is not closed')
    original = read(full/'plan.json')
    scope = read(full/'scope.json')
    scope.update(scope_id='maskco_fcr07r', artifacts=[], operations=['search'])
    pairs = {}
    for c in original['cells']:
        if c['arm'] != 'OFS_C':
            continue
        base = full/'recovered/outputs'
        with gzip.open(base/'cells'/c['id']/'terminal.json.gz','rt',encoding='utf8') as stream:
            t = json.load(stream)
        if (t['anytime']['60']['status'] != 'VALID'
                or read(base/'audit'/f"{c['id']}_receipt.json")['status'] != 'COMPLETE'):
            raise ValueError('source not audited')
        pairs[c['case'], c['search_seed']] = (c, t)
    if len(pairs) != 76:
        raise ValueError('wrong source matrix')

    def witness(t, cutoff):
        e = [e for e in t['history'] if e['elapsed_s'] <= cutoff and e['score']['independently_audited']][-1]
        return {k:e[k] for k in ('routes', 'score', 'elapsed_s')}

    sources = []
    for (case, seed), (c, t) in pairs.items():
        alt = pairs[case, 17003-seed][1]
        sources.append(dict(id=c['id'], case=case, seed=seed, geometry=c['geometry'],
                            task=c['task_identity'], first=witness(t, 39), second=witness(alt, 16),
                            c60=t['final']['net_benefit_U']))
    plan = dict(frozen_root=original['frozen_root'],
                dependencies=read(HERE.parent/'round04_5090/plan.json')['dependencies'], sources=sources)
    return plan, scope


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('action', choices=('launch', 'observe'))
    if parser.parse_args().action == 'observe':
        observe(HERE)
    else:
        plan, scope = source_plan()
        submit(HERE, '_fcr07r', plan, scope,
               {'screen.py': HERE/'screen.py', 'two_parent_overlap.py': HERE.parent/'two_parent_overlap.py',
                'tail_kernel.py': HERE.parent/'round04_5090/screen.py',
                'kernel.py': HERE.parent/'round01_5090/screen.py',
                'round02_kernel.py': HERE.parent/'round02_5090/screen.py',
                'fixed_count_regroup.py': ROOT/EXT/'scripts/static_profit/fixed_count_regroup.py'},
               seconds=900, prepare='import ofs_accounting, action_calibration_search')
