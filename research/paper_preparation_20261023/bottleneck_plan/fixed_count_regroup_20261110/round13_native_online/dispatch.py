"""Single full native development launch or recovery of the same job."""
import argparse
import importlib.util
import itertools
import math
from pathlib import Path,PurePosixPath
import sys
import time

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent))
from remote_round import EXT,ROOT,digest,observe,read,submit

REMOTE=PurePosixPath('/home/hzeng/project/MASKCO-Main/_fcr13r')
ARCHIVE=ROOT/'_ofs01/recovered/source'


def full_plan():
    if read(HERE.parent/'round12_native/summary.json')['decision']!='PROCEED_ONLINE_NATIVE':
        raise ValueError('native replay gate')
    def load(name,path):
        spec=importlib.util.spec_from_file_location(name,path)
        module=importlib.util.module_from_spec(spec)
        sys.modules[name]=module
        spec.loader.exec_module(module)
        return module
    base=load('pilot_worker',HERE.parent/'round05_online/screen.py')
    runner=load('native_worker',HERE/'screen.py')
    base.ARMS=runner.ARMS
    full=HERE.parent/'round06_full'
    old=read(full/'plan.json')
    sources={c['case']:c for c in old['cells']}
    rc=sorted(c for c,r in sources.items() if r['geometry']=='RC')
    r=sorted(c for c,row in sources.items() if row['geometry']=='R')
    if (len(rc),len(r),len(sources))!=(15,23,38):
        raise ValueError('native full cohort')
    cases=[c for pair in itertools.zip_longest(rc,r) for c in pair if c is not None]
    cells=[]
    for i,(c,s) in enumerate(itertools.product(cases,(8801,8802))):
        shift=i%len(runner.ARMS)
        for arm in runner.ARMS[shift:]+runner.ARMS[:shift]:
            cells.append(dict(sources[c],id=f'{c}_{s}_{arm}',search_seed=s,arm=arm))
    scope=read(full/'scope.json')
    scope['scope_id']='maskco_fcr13r'
    plan=dict(cells=cells,dependencies=old['dependencies'],frozen_root=old['frozen_root'],
              checkpoints=old['checkpoints'],paths=dict(root=str(REMOTE),workspace=str(REMOTE)),
              scope_file=str(REMOTE/'scope.json'),worker_entry=str(REMOTE/'screen.py'),
              runtime=old['runtime'],**base.budget(cells))
    return plan,scope


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('action',choices=('launch','observe'))
    if parser.parse_args().action=='observe':
        observe(HERE)
    else:
        start=read(HERE/'activity_start.json')
        remaining=start['total_wall_cap_s']-(time.perf_counter()-start['started_monotonic_s'])
        outer=min(30_000,math.floor(remaining-1800-180))
        if outer<29_005:
            raise TimeoutError('cannot cover full worker and recovery reserve')
        p,s=full_plan()
        root=HERE.parent
        cpp=root/'round12_native/regroup.cpp'
        if digest(cpp)!=read(root/'round12_native/launch_intent.json')['inputs']['regroup.cpp']:
            raise ValueError('screened C++ source changed')
        submit(HERE,'_fcr13r',p,s,{'screen.py':HERE/'screen.py','native_tail.py':HERE/'native_tail.py',
            'regroup.cpp':cpp,'pilot_worker.py':root/'round05_online/screen.py',
            'tail_kernel.py':root/'round04_5090/screen.py','kernel.py':root/'round01_5090/screen.py',
            'round02_kernel.py':root/'round02_5090/screen.py',
            'fixed_count_regroup.py':ROOT/EXT/'scripts/static_profit/fixed_count_regroup.py',
            'checkpoint_catalog.json':ARCHIVE/'checkpoint_catalog.json'},seconds=outer,
            cpu=p['runtime']['cpu'],gpu=p['runtime']['gpu'],
            prepare="import subprocess\nsubprocess.run(['/usr/bin/g++','-std=c++17','-O3','-ffp-contract=off','-shared','-fPIC',str(r/'regroup.cpp'),'-o',str(r/'regroup.so')],check=True,timeout=60)\nscreen.configure_runtime(p)\nscreen.qualify(r,p)")
