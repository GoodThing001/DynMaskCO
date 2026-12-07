"""Submit or recover the prospective flexible-fleet tail comparison."""
import argparse
import importlib.util
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from remote_round import EXT, ROOT, digest, observe, submit


def plan_for_flex():
    preceding = HERE.parent / 'round02_5090/dispatch.py'
    spec = importlib.util.spec_from_file_location('round02_dispatch', preceding)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    plan, scope = module.plan_for_tail()
    scope['scope_id'] = 'maskco_fcr03r'
    for name in ('c_search.py', 'split_core.py'):
        path = f'{EXT}/scripts/static_profit/{name}'
        plan['dependencies'][path] = digest(ROOT / '_ofs01/recovered/source' / path)
    return plan, scope


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('action', choices=('launch', 'observe'))
    if parser.parse_args().action == 'observe':
        observe(HERE)
    else:
        plan, scope = plan_for_flex()
        submit(HERE, '_fcr03r', plan, scope,
               {'screen.py': HERE / 'screen.py', 'kernel.py': HERE.parent / 'round01_5090/screen.py',
                'round02_kernel.py': HERE.parent / 'round02_5090/screen.py',
                'fixed_count_regroup.py': ROOT / EXT / 'scripts/static_profit/fixed_count_regroup.py'},
               seconds=480, prepare='import c_search, split_core')
