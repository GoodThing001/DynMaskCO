"""One bounded conflict-component screen on the locked replay pairs."""
import argparse
from pathlib import Path
import sys

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent))
from remote_round import EXT,ROOT,observe,read,submit

if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('action',choices=('launch','observe'))
    if parser.parse_args().action=='observe':
        observe(HERE)
    else:
        prior=HERE.parent/'round07_mix'
        plan=read(prior/'plan.json')
        scope=read(prior/'scope.json')
        scope['scope_id']='maskco_fcr09r'
        submit(HERE,'_fcr09r',plan,scope,{'screen.py':HERE/'screen.py','base_worker.py':prior/'screen.py',
            'two_parent_overlap.py':HERE.parent/'two_parent_overlap.py',
            'pool_cover.py':HERE.parent/'round08_archive/pool_cover.py',
            'tail_kernel.py':HERE.parent/'round04_5090/screen.py',
            'kernel.py':HERE.parent/'round01_5090/screen.py',
            'round02_kernel.py':HERE.parent/'round02_5090/screen.py',
            'fixed_count_regroup.py':ROOT/EXT/'scripts/static_profit/fixed_count_regroup.py'},seconds=900,
            prepare='import ofs_accounting, action_calibration_search')
