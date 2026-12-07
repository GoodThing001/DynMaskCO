"""Bind the common 55-second archive cohort to a single bounded server job."""
import argparse
import gzip
import importlib.util
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from remote_round import EXT, ROOT, digest, observe, submit


def source_plan():
    spec = importlib.util.spec_from_file_location('archive_reader', HERE.parent / 'round01_5090/dispatch.py')
    reader = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(reader)
    plan, scope = reader.source_plan()
    scope['scope_id'] = 'maskco_fcr04r'
    archived = ROOT / '_ofs01/recovered'
    for entry in plan['sources']:
        with gzip.open(archived / 'outputs/cells' / entry['id'] / 'terminal.json.gz', 'rt', encoding='utf8') as f:
            terminal = json.load(f)
        cutoff = [e for e in terminal['history'] if e['elapsed_s'] <= 55 and e['score']['independently_audited']]
        if not cutoff:
            raise ValueError(f"missing audited 55-second state for {entry['id']}")
        witness = cutoff[-1]
        entry.update(u60_archive=entry['score']['net_benefit_U'], routes=witness['routes'],
                     score=witness['score'], source_elapsed_s=witness['elapsed_s'])
    for name in ('ofs_accounting.py', 'action_calibration_search.py'):
        path = f'{EXT}/scripts/static_profit/{name}'
        plan['dependencies'][path] = digest(archived / 'source' / path)
    return plan, scope


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('action', choices=('launch', 'observe'))
    if parser.parse_args().action == 'observe':
        observe(HERE)
    else:
        plan, scope = source_plan()
        submit(HERE, '_fcr04r', plan, scope,
               {'screen.py': HERE / 'screen.py', 'kernel.py': HERE.parent / 'round01_5090/screen.py',
                'round02_kernel.py': HERE.parent / 'round02_5090/screen.py',
                'fixed_count_regroup.py': ROOT / EXT / 'scripts/static_profit/fixed_count_regroup.py'},
               seconds=1200, prepare='import ofs_accounting, action_calibration_search')
