"""Launch or recover the fixed five-arm two-parent pilot."""
import argparse
import importlib.util
from pathlib import Path,PurePosixPath
import sys

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent))
from remote_round import EXT,ROOT,observe,read,submit

REMOTE=PurePosixPath('/home/hzeng/project/MASKCO-Main/_fcr10r')
ARCHIVE=ROOT/'_ofs01/recovered/source'


def load(name,source):
    spec=importlib.util.spec_from_file_location(name,source)
    module=importlib.util.module_from_spec(spec)
    sys.modules[name]=module
    spec.loader.exec_module(module)
    return module


def plan_for_pilot():
    if read(HERE.parent/'round09_conflict/summary.json')['decision']!='PROCEED_ONLINE_OVERLAP':
        raise ValueError('prospective archive gate did not pass')
    load('pilot_worker',HERE.parent/'round05_online/screen.py')
    runner=load('overlap_worker',HERE/'screen.py')
    full=HERE.parent/'round06_full'
    old=read(full/'plan.json')
    identity={r['case']:r for r in old['cells']}
    cases=[]
    for g,n in (('RC',15),('R',23)):
        names=sorted(c for c,r in identity.items() if r['geometry']==g)
        if len(names)!=n:
            raise ValueError('geometry count')
        cases.extend(names[(2*j+1)*n//8] for j in range(4))
    cells=[]
    for i,c in enumerate(cases):
        shift=i%5
        for arm in runner.ARMS[shift:]+runner.ARMS[:shift]:
            cells.append(dict(identity[c],id=f'{c}_8600_{arm}',search_seed=8600,arm=arm))
    scope=read(full/'scope.json')
    scope['scope_id']='maskco_fcr10r'
    scope['allowed']=[x for x in scope['allowed'] if x['case'] in set(cases)|{'r101'}]
    plan=dict(cells=cells,dependencies=old['dependencies'],frozen_root=old['frozen_root'],
              checkpoints=old['checkpoints'],paths=dict(root=str(REMOTE),workspace=str(REMOTE)),
              scope_file=str(REMOTE/'scope.json'),worker_entry=str(REMOTE/'screen.py'),
              runtime=old['runtime'],**runner.budget(cells))
    return plan,scope


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('action',choices=('launch','observe'))
    if parser.parse_args().action=='observe':
        observe(HERE)
    else:
        p,s=plan_for_pilot()
        root=HERE.parent
        submit(HERE,'_fcr10r',p,s,{'screen.py':HERE/'screen.py',
            'pilot_worker.py':root/'round05_online/screen.py','conflict.py':root/'round09_conflict/screen.py',
            'base_worker.py':root/'round07_mix/screen.py','pool_cover.py':root/'round08_archive/pool_cover.py',
            'two_parent_overlap.py':root/'two_parent_overlap.py','tail_kernel.py':root/'round04_5090/screen.py',
            'kernel.py':root/'round01_5090/screen.py','round02_kernel.py':root/'round02_5090/screen.py',
            'fixed_count_regroup.py':ROOT/EXT/'scripts/static_profit/fixed_count_regroup.py',
            'checkpoint_catalog.json':ARCHIVE/'checkpoint_catalog.json'},seconds=3600,
            cpu=p['runtime']['cpu'],gpu=p['runtime']['gpu'],
            prepare='import conflict\nscreen.configure_runtime(p)\nscreen.qualify(r,p)')
