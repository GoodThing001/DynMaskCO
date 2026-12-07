"""Freeze the matched XTW matrix and register validation configurations before dispatch."""
import argparse
import hashlib
import json
from pathlib import Path
import random
import sys

HERE = Path(__file__).resolve().parent
ROOT = next(p for p in HERE.parents if (p/'CC_Compare/configs/methods.json').is_file())
EXT = 'C-VRP_Cold-chainVehicleRoutingProblem'
REMOTE = '/home/hzeng/project/MASKCO-Main'
BASE = '/home/hzeng/envs/MASKCO_env/bin/python'
ARCH = ('ALNS','PREFILTER','REFERENCE')
GEOS = [204,209,214,219,223,228,233,237,242,247]
SEEDS = [23100,23101,23102]
TEN = ROOT/'CC_Compare/results/ten_methods_20261021'


def read(p):
    return json.loads(p.read_text(encoding='utf-8-sig'))


def matrix():
    rows=read(TEN/'final_dev_delivery_20261024/METHODS_FINAL.json')['methods']
    prior={r['method']:r for r in read(TEN/'run10_six_methods_dev72/recovery_r1/remote/plan.json')['tasks']}
    stage=REMOTE+'/'+EXT+'/research/comparison_stage3_20261022/'
    methods={}
    for r in rows:
        m=r['method']
        t=r['training']
        p=t.get('checkpoint')
        h=hashlib.sha256((ROOT/p).read_bytes()).hexdigest() if p else None
        exe=prior.get(m,{}).get('python',BASE)
        ck=prior.get(m,{}).get('checkpoint')
        if m=='RouteFinder':
            exe=stage+'run09_rf_gpu1_paired/env/bin/python'
            ck=stage+'run09_rf_gpu1_paired/outputs/B/epoch23.pt'
        if m=='CaDA':
            exe=REMOTE+'/'+EXT+'/research/comparison_v2_20261021/run02/envs/CaDA/bin/python'
            ck=stage+'run07_cada_acceptance_rf_analysis/outputs/CaDA/acceptance/epoch2.pt'
        if m=='ALNS':
            exe=BASE
        methods[m]=dict(python=exe,checkpoint=ck,checkpoint_sha256=h,
            source=r['implementation'],training_profile=t.get('recipe'),cursor={'RouteFinder':5244,'CaDA':456}.get(m,11400) if p else None,
            role=('diagnostic_checkpoint' if m in ('RouteFinder','CaDA') else 'distance_adapter' if m in ('OR-Tools','PyVRP') else 'profit_adapter'))
    for m in ('REFERENCE','PREFILTER'):
        methods[m]=dict(python=BASE,checkpoint=None,checkpoint_sha256=None,source='locked C online_worker.py',role='economic_search')
    blocks=[]
    rng=random.Random(20261118)
    for s in SEEDS:
        for g in GEOS:
            order=[m for m in methods if s==SEEDS[0] or m not in ARCH]
            rng.shuffle(order)
            blocks.append(dict(geometry=g,block_seed=s,order=order))
    rng.shuffle(blocks)
    return dict(geometries=GEOS,seeds=SEEDS,methods=methods,blocks=blocks,seconds=60,search_seed_multiplier=10,
                new_units=sum(len(b['order']) for b in blocks),anchor_seed=SEEDS[0],max_lanes=15)


def register(plan):
    sys.path.insert(0,str(ROOT/EXT/'scripts/comparison_methods_v2'))
    import budget_ledger as budget
    counts=budget.bootstrap()
    needed={}
    for m in plan['methods']:
        if m in ('REFERENCE','PREFILTER'):continue
        needed[m]=1 if m=='ALNS' else len(SEEDS)
    for m,n in needed.items():
        remaining=sum(not (HERE/'reservations'/f'{m}_{s}.json').exists() for s in SEEDS[:n])
        if counts.get(m+'|0',{}).get('used',0)+remaining>budget.CAP:
            raise ValueError(f'Insufficient configurations for {m}')
    for m,n in needed.items():
        binding=plan['methods'][m]
        for s in SEEDS[:n]:
            settings=dict(method=m,fold=0,seed=10*s,checkpoint_sha256=binding['checkpoint_sha256'],
                source=binding['source'],backend='one CPU, XTW external transfer, frozen 275K',
                starts=4 if binding['checkpoint'] else 1,seconds=60,training_conditions=binding.get('training_profile'),
                training_identity_sha256=binding['checkpoint_sha256'])
            path=HERE/'reservations'/f'{m}_{s}.json'
            if path.exists():budget.check_receipt(path,settings)
            else:budget.reserve(settings,path)
    print('registered',sum(needed.values()))


if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('--register',action='store_true')
    args=p.parse_args()
    data=matrix()
    assert data['new_units']==300 and len(data['methods'])==12
    target=HERE/'matrix.json'
    if target.exists():
        assert data==read(target)
    else:
        target.write_text(json.dumps(data,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    if args.register:register(data)
