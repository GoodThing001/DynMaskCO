"""Prepare the paired 58.5-second archival starts and submit one tail screen."""
import argparse
import gzip
import importlib.util
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from remote_round import EXT, ROOT, observe, submit


def plan_for_tail():
    first = HERE.parent / 'round01_5090/dispatch.py'
    spec = importlib.util.spec_from_file_location('round01_dispatch', first)
    archive_reader = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(archive_reader)
    plan, scope = archive_reader.source_plan()
    scope['scope_id'] = 'maskco_fcr02r'
    archived = ROOT / '_ofs01/recovered/outputs/cells'
    for entry in plan['sources']:
        with gzip.open(archived / entry['id'] / 'terminal.json.gz', 'rt', encoding='utf8') as f:
            terminal = json.load(f)
        choices = [h for h in terminal['history'] if h['elapsed_s'] <= 58.5 and h['score']['independently_audited']]
        if not choices:
            raise ValueError(f"missing archived cutoff for {entry['id']}")
        witness = choices[-1]
        entry.update(u60_archive=entry['score']['net_benefit_U'], routes=witness['routes'],
                     score=witness['score'], source_elapsed_s=witness['elapsed_s'])
    return plan, scope


if __name__ == '__main__':
    p = argparse.ArgumentParser()
    p.add_argument('action', choices=('launch', 'observe'))
    action = p.parse_args().action
    if action == 'observe':
        observe(HERE)
    else:
        plan, scope = plan_for_tail()
        submit(HERE, '_fcr02r', plan, scope,
               {'screen.py': HERE / 'screen.py', 'kernel.py': HERE.parent / 'round01_5090/screen.py',
                'fixed_count_regroup.py': ROOT / EXT / 'scripts/static_profit/fixed_count_regroup.py'},
               seconds=540)
