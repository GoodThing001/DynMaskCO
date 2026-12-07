"""Freeze paired throughput diagnostics and conditional online panels."""
import csv
import gzip
import json
from pathlib import Path
import random
import shutil

ROOT=Path(__file__).resolve().parent
ANCHOR=ROOT.parent/'autonomous_anchor_validation_20261116/online'
PREVIOUS=ROOT.parent/'current_state_economic_plan_20261117'
KEYS=('prep_strict','core_strict','post_closing_strict','independent','forward_attempts')


def read(path):
    if path.suffix=='.gz':
        with gzip.open(path,'rt',encoding='utf-8') as f:return json.load(f)
    return json.loads(path.read_text(encoding='utf-8-sig'))


def write(path,value):
    with path.open('x',encoding='utf-8') as f:json.dump(value,f,ensure_ascii=False,indent=2,allow_nan=False)


def main():
    assert read(ROOT/'authorization.json')['status']=='AUTHORIZED_BY_AUTONOMOUS_RESEARCH_REQUEST'
    for phase,seeds,source in [('D',(22500,22501),ANCHOR/'screen'),
                               ('B',(22700,22701),ANCHOR/'screen'),
                               ('C',(22800,22801,22802),ANCHOR/'confirm')]:
        old=read(source/'plan.json');by_geo={c['geometry']:c for c in old['cells']}
        assert len(by_geo)==(9 if phase=='C' else 11)
        folder=ROOT/phase;folder.mkdir();(folder/'originals').mkdir()
        remote='/home/hzeng/project/MASKCO-Main/_throughput_'+phase+'_20261117'
        rng=random.Random('SAFE_LONG_THROUGHPUT_20261117_'+phase)
        groups=[(geo,seed) for seed in seeds for geo in sorted(by_geo)];rng.shuffle(groups)
        cells=[]
        if phase=='D':(folder/'snapshots').mkdir()
        for geo,seed in groups:
            base=by_geo[geo];bid=f'TP_{phase}_{geo}_{seed}'
            arms=['DIAGNOSTIC'] if phase=='D' else ['ALNS','REFERENCE','PREFILTER'];rng.shuffle(arms)
            for arm in arms:
                cell={k:base[k] for k in ('case','geometry','fold','role','task_identity')}
                cell.update(id=bid+'_'+arm,arm=arm,block_id=bid,block_seed=seed,search_seed=seed*10,
                            seconds=30 if phase=='D' else 60,variant=arm,policy=None if arm=='ALNS' or phase=='D' else 'SPLIT')
                if phase=='D':
                    prefix_id=f'CS_A_{geo}_{seed}_PREFIX';probe_id=f'CS_A_{geo}_{seed}_PROBE_BEST'
                    basepath=PREVIOUS/'A/recovered/outputs/cells'
                    prefix=read(basepath/prefix_id/'terminal.json.gz');probe=read(basepath/probe_id/'terminal.json.gz')
                    native=[e for e in probe['pipeline']['history'] if e['component']=='native']
                    event=native[-1] if native else dict(routes=prefix['source_state']['best_routes'],score=prefix['final'])
                    assert event['score']['independently_audited']
                    snapshot=dict(routes=event['routes'],score=event['score'],task=prefix['task'],
                                  source_prefix_id=prefix_id,source_probe_id=probe_id,
                                  source_definition='LAST_NATIVE_EVENT_OR_PREFIX_BEST')
                    cell['source_snapshot']='snapshots/'+cell['id']+'.json'
                    write(folder/cell['source_snapshot'],snapshot)
                    cell['orders']=[]
                    for _ in range(3):
                        pair=['REFERENCE','FILTER'];rng.shuffle(pair);cell['orders'].extend(pair)
                    cell['max_cuts']=2000
                cells.append(cell)
        arms={c['arm'] for c in cells}
        caps={a:dict(core_strict=2_000_000 if phase=='D' else 8_000_000,
                     post_closing_strict=100,independent=30_000,forward_attempts=0) for a in arms}
        post={a:dict(post_closing_strict=30_000,independent=30_000,forward_attempts=0) for a in arms}
        stages={'load':dict(prep_strict=len(by_geo)*100,independent=len(by_geo)*100,forward_attempts=0)}
        for name,lim in [('online',caps),('post',post)]:stages[name]={k:sum(lim[c['arm']].get(k,0) for c in cells) for k in KEYS}
        limits={k:sum(v.get(k,0) for v in stages.values()) for k in KEYS};limits['total']=sum(limits.values())
        timing={'D':(850,100,880,1000,30),'B':(5200,150,5230,5500,75),'C':(6600,300,6630,6900,75)}[phase]
        plan=dict(frozen_root=old['frozen_root'],dependencies=old['dependencies'],phase=phase,cells=cells,
            runtime=dict(cpu=0,gpu=None,threads=1),limits=limits,stage_limits=stages,cell_limits=caps,
            post_limits=post,state_limits={a:300 for a in arms},derived_instances=old['derived_instances'],
            paths=dict(root=remote,workspace=remote),scope_file=remote+'/scope.json',checkpoints={},
            worker_entry=remote+('/diagnostic_worker.py' if phase=='D' else '/online_worker.py'),
            worker_s=timing[0],post_s=timing[1],shell_s=timing[2],stage_s=timing[3],cell_protection_s=timing[4],
            selected_component='FULL',timing_contract=dict(policy_windows={'SPLIT':[[29,30],[58,59]]}),
            source_campaign='CURRENT_STATE_ECONOMIC_20261117',candidate='PREFILTER',
            interpretation='SEED_AND_SEEN_GEOMETRY_REPLICATION' if phase=='C' else 'DEVELOPMENT')
        scope=read(source/'scope.json');scope.update(scope_id='SAFE_THROUGHPUT_'+phase+'_20261117',artifacts=[],
            allowed=[dict(fold=0,role='validation',case=c) for c in plan['derived_instances']])
        for f in (ROOT/'src').iterdir():
            if f.is_file():shutil.copyfile(f,folder/f.name)
        for entry in plan['derived_instances'].values():
            shutil.copyfile(source/entry['file'],folder/entry['file'])
            name=entry['source_name']+'.vrp';shutil.copyfile(source/'originals'/name,folder/'originals'/name)
        write(folder/'plan.json',plan);write(folder/'scope.json',scope)
        assert len(cells)=={'D':22,'B':66,'C':81}[phase]
        assert len(cells)*timing[4]+timing[1]+60<=timing[0]
        with (ROOT/f'matrix_{phase}.csv').open('x',encoding='utf-8',newline='') as f:
            w=csv.DictWriter(f,fieldnames=['id','geometry','case','block_seed','search_seed','arm','seconds'],extrasaction='ignore')
            w.writeheader();w.writerows(cells)
    totals={k:sum(read(ROOT/p/'plan.json')['limits'].get(k,0) for p in ('D','B','C')) for k in KEYS}
    assert totals['core_strict']==1_220_000_000
    assert totals['prep_strict']==3100 and totals['post_closing_strict']<=6_000_000 and totals['independent']<=12_000_000
    write(ROOT/'matrix_acceptance.json',dict(status='PASS',D=22,B=66,C=81,real_data_evaluated=False,request_limits=totals,total=sum(totals.values())))
    print('MATRIX_BUDGET_AND_SNAPSHOT_BINDING_PASS')


if __name__=='__main__':main()
