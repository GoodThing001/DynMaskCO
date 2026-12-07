"""Compile the isolated native group solver and submit a fixed replay once."""
import argparse
import gzip
import json
from pathlib import Path
import sys

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent))
from remote_round import EXT,ROOT,observe,read,submit


def source_plan():
    full=HERE.parent/'round06_full'
    if read(full/'summary.json')['status']!='COMPLETE':
        raise ValueError('reference batch not complete')
    original=read(full/'plan.json')
    scope=read(full/'scope.json')
    scope.update(scope_id='maskco_fcr12r',artifacts=[],operations=['search'])
    rows=[]
    for c in original['cells']:
        if c['arm']!='OFS_C':
            continue
        cid=c['id']
        out=full/'recovered/outputs'
        with gzip.open(out/'cells'/cid/'terminal.json.gz','rt',encoding='utf8') as stream:
            term=json.load(stream)
        if read(out/'audit'/f'{cid}_receipt.json')['status']!='COMPLETE':
            raise ValueError('reference source not audited')
        h=[x for x in term['history'] if x['elapsed_s']<=55 and x['score']['independently_audited']][-1]
        rows.append(dict(id=cid,case=c['case'],seed=c['search_seed'],geometry=c['geometry'],
                         routes=h['routes'],u55=h['score']['net_benefit_U'],c60=term['final']['net_benefit_U'],
                         task=c['task_identity']))
    if len(rows)!=76:
        raise ValueError('reference cohort')
    return dict(sources=rows,frozen_root=original['frozen_root'],
                dependencies=read(HERE.parent/'round04_5090/plan.json')['dependencies']),scope


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('action',choices=('launch','observe'))
    if parser.parse_args().action=='observe':
        observe(HERE)
    else:
        p,s=source_plan()
        submit(HERE,'_fcr12r',p,s,{'screen.py':HERE/'screen.py','regroup.cpp':HERE/'regroup.cpp',
            'kernel.py':HERE.parent/'round01_5090/screen.py','round02_kernel.py':HERE.parent/'round02_5090/screen.py',
            'tail_kernel.py':HERE.parent/'round04_5090/screen.py',
            'fixed_count_regroup.py':ROOT/EXT/'scripts/static_profit/fixed_count_regroup.py'},seconds=1250,
            prepare="import subprocess\nsubprocess.run(['/usr/bin/g++','-std=c++17','-O3','-ffp-contract=off','-shared','-fPIC',str(r/'regroup.cpp'),'-o',str(r/'regroup.so')],check=True,timeout=60)\nscreen.qualify(r)")
