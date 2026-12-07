"""Submit once using the screened C++ source and completed online C archives."""
import argparse
import gzip
import json
from pathlib import Path
import sys

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent))
from remote_round import EXT,ROOT,digest,observe,read,submit


def plan_for_ablation():
    current=HERE.parent/'round13_native_online'
    if read(current/'summary.json')['decision']!='DEVELOPMENT_CANDIDATE':
        raise ValueError('development comparison must be complete')
    plan=read(current/'plan.json')
    scope=read(current/'scope.json')
    scope.update(scope_id='maskco_fcr14r',operations=['search'],artifacts=[])
    base=current/'recovered/outputs'
    sources=[]
    for c in plan['cells']:
        if c['arm']!='OFS_C':continue
        cid=c['id']
        with gzip.open(base/'cells'/cid/'terminal.json.gz','rt',encoding='utf8') as f:
            t=json.load(f)
        if read(base/'audit'/f'{cid}_receipt.json')['status']!='COMPLETE':
            raise ValueError('incomplete source audit')
        e=[h for h in t['history'] if h['elapsed_s']<=55 and h['score']['independently_audited']][-1]
        sources.append(dict(id=cid,case=c['case'],seed=c['search_seed'],geometry=c['geometry'],
                            routes=e['routes'],u55=e['score']['net_benefit_U'],task=c['task_identity']))
    if len(sources)!=76:raise ValueError('incorrect source cohort')
    return dict(sources=sources,frozen_root=plan['frozen_root'],
                dependencies=read(HERE.parent/'round04_5090/plan.json')['dependencies']),scope


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('action',choices=('launch','observe'))
    if parser.parse_args().action=='observe':
        observe(HERE)
    else:
        p,s=plan_for_ablation()
        root=HERE.parent
        source=root/'round12_native/regroup.cpp'
        if digest(source)!=read(root/'round13_native_online/launch_intent.json')['inputs']['regroup.cpp']:
            raise ValueError('native source differs from full run')
        submit(HERE,'_fcr14r',p,s,{'screen.py':HERE/'screen.py','regroup.cpp':source,
            'native_kernel.py':root/'round12_native/screen.py','tail_kernel.py':root/'round04_5090/screen.py',
            'kernel.py':root/'round01_5090/screen.py','round02_kernel.py':root/'round02_5090/screen.py',
            'fixed_count_regroup.py':ROOT/EXT/'scripts/static_profit/fixed_count_regroup.py'},seconds=420,
            prepare="import subprocess\nsubprocess.run(['/usr/bin/g++','-std=c++17','-O3','-ffp-contract=off','-shared','-fPIC',str(r/'regroup.cpp'),'-o',str(r/'regroup.so')],check=True,timeout=60)\nscreen.qualify(r)")
