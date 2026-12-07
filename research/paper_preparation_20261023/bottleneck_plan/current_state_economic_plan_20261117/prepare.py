"""Bind the approved development panels without evaluating real routes."""
import csv
import json
from pathlib import Path
import random
import shutil

ROOT=Path(__file__).resolve().parent
SOURCE=ROOT.parent/'autonomous_anchor_validation_20261116/online/screen'
KEYS=('prep_strict','core_strict','post_closing_strict','independent','forward_attempts')


def read(p):return json.loads(p.read_text(encoding='utf-8-sig'))
def save(p,v):
    with p.open('x',encoding='utf-8') as f:json.dump(v,f,ensure_ascii=False,indent=2,allow_nan=False)


def main():
    assert read(ROOT/'authorization.json')['status']=='AUTHORIZED'
    old=read(SOURCE/'plan.json');by_geo={c['geometry']:c for c in old['cells']}
    assert len(by_geo)==11
    for phase,seeds in [('A',(22500,22501)),('B',(22600,22601,22602))]:
        folder=ROOT/phase;folder.mkdir();(folder/'originals').mkdir()
        rng=random.Random('CURRENT_STATE_20261117_'+phase)
        groups=[(geo,seed) for seed in seeds for geo in sorted(by_geo)]
        rng.shuffle(groups);cells=[];blocks=[]
        for geo,seed in groups:
            base=by_geo[geo];bid=f'CS_{phase}_{geo}_{seed}'
            branches=['BEST_GLOBAL','CURRENT_GLOBAL','CURRENT_LOCAL'] if phase=='A' else ['ALNS','BEST_GLOBAL','CURRENT_LOCAL']
            rng.shuffle(branches)
            probes=['PROBE_BEST','PROBE_CURRENT'];rng.shuffle(probes)
            arms=['PREFIX',*probes,*branches] if phase=='A' else branches
            for arm in arms:
                c={k:base[k] for k in ('case','geometry','fold','role','task_identity')}
                c.update(id=bid+'_'+arm,arm=arm,block_id=bid,block_seed=seed,search_seed=seed*10,
                         seconds=(45 if arm=='PREFIX' else 5 if arm.startswith('PROBE') else 30) if phase=='A' else 60)
                if phase=='B':c.update(policy=None if arm=='ALNS' else 'SPLIT',variant=arm)
                cells.append(c)
            if phase=='A':blocks.append(dict(id=bid,geometry=geo,seed=seed,search_seed=seed*10,
                prefix_id=bid+'_PREFIX',probe_ids=[bid+'_'+a for a in probes],branch_ids=[bid+'_'+a for a in branches]))
        arms={c['arm'] for c in cells}
        caps={a:dict(core_strict=(3_000_000 if a.startswith('PROBE') else 12_000_000) if phase=='A' else 8_000_000,
                     post_closing_strict=0 if phase=='A' else 100,
                     independent=20_000 if phase=='A' else 30_000,forward_attempts=0) for a in arms}
        post={a:dict(post_closing_strict=20_000 if phase=='A' else 30_000,
                     independent=20_000 if phase=='A' else 30_000,forward_attempts=0) for a in arms}
        stages={'load':dict(prep_strict=1100,independent=1100,forward_attempts=0)}
        for name,limits in [('online',caps),('post',post)]:stages[name]={k:sum(limits[c['arm']].get(k,0) for c in cells) for k in KEYS}
        limits={k:sum(s.get(k,0) for s in stages.values()) for k in KEYS};limits['total']=sum(limits.values())
        remote=f'/home/hzeng/project/MASKCO-Main/_current_state_{phase}_20261117'
        plan=dict(frozen_root=old['frozen_root'],dependencies=old['dependencies'],phase=phase,cells=cells,blocks=blocks,
                  runtime=dict(cpu=0,gpu=None,threads=1),limits=limits,stage_limits=stages,cell_limits=caps,post_limits=post,
                  state_limits={a:200 if phase=='A' else 300 for a in arms},derived_instances=old['derived_instances'],
                  paths=dict(root=remote,workspace=remote),scope_file=remote+'/scope.json',checkpoints={},
                  worker_entry=remote+('/diagnostic_worker.py' if phase=='A' else '/online_worker.py'),
                  worker_s=4600 if phase=='A' else 8000,post_s=300 if phase=='A' else 400,
                  shell_s=4630 if phase=='A' else 8030,stage_s=4800 if phase=='A' else 8500,
                  cell_protection_s=40 if phase=='A' else 75,block_protection_s=190,
                  selected_component='FULL',timing_contract=dict(policy_windows={'SPLIT':[[29,30],[58,59]]}))
        scope=read(SOURCE/'scope.json');scope.update(scope_id='CURRENT_STATE_'+phase+'_20261117',artifacts=[],
            allowed=[dict(fold=0,role='validation',case=c) for c in plan['derived_instances']])
        for f in (ROOT/'src').iterdir():
            if f.is_file():shutil.copy2(f,folder/f.name)
        for entry in plan['derived_instances'].values():
            shutil.copyfile(SOURCE/entry['file'],folder/entry['file'])
            name=entry['source_name']+'.vrp';shutil.copyfile(SOURCE/'originals'/name,folder/'originals'/name)
        save(folder/'plan.json',plan);save(folder/'scope.json',scope)
        fields=['id','geometry','case','block_seed','search_seed','arm','seconds']
        with (ROOT/f'matrix_{phase}.csv').open('x',newline='',encoding='utf-8') as f:
            w=csv.DictWriter(f,fieldnames=fields,extrasaction='ignore');w.writeheader();w.writerows(cells)
        assert len(cells)==(132 if phase=='A' else 99)
    plans=[read(ROOT/p/'plan.json') for p in ('A','B')]
    caps=read(ROOT/'budget_request.json')['request_caps']
    assert plans[0]['limits']['core_strict']==caps['A_core'] and plans[1]['limits']['core_strict']==caps['B_core']
    for k in ('prep_strict','post_closing_strict','independent'):
        assert sum(p['limits'][k] for p in plans)<=caps[k]
    save(ROOT/'matrix_acceptance.json',dict(status='PASS',A_cells=132,B_cells=99,real_data_evaluated=False,
        bound_request_total=sum(p['limits']['total'] for p in plans)))
    print('MATRIX_AND_BUDGET_PASS')


if __name__=='__main__':main()
