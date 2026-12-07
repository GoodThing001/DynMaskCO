import gzip
import hashlib
import json
from pathlib import PurePosixPath
import shutil

from contract import HERE, BASE, read

REMOTE = PurePosixPath('/home/hzeng/project/MASKCO-Main')
SOURCE = HERE.parent/'alns_labelled_online/dev'
KEYS = ('prep_strict','core_strict','post_closing_strict','independent','forward_attempts')


def save(path, value):
    with path.open('x',encoding='utf8') as stream:
        json.dump(value,stream,ensure_ascii=False,indent=2,allow_nan=False)


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def stage_plan(phase, folder, depth, resource):
    old=read(SOURCE/'plan.json')
    remote=REMOTE/'_autonomous5h_alns58_probe_20261115'
    (folder/'originals').mkdir()
    cells=[]
    starts=[c for c in old['cells'] if c['arm']=='ALNS' and c['geometry'].startswith('XTW')]
    for index,c in enumerate(starts):
        with gzip.open(SOURCE/'recovered/outputs/cells'/c['id']/'terminal.json.gz','rt') as stream:
            terminal=json.load(stream)
        receipt=read(SOURCE/'recovered/outputs/audit'/(c['id']+'_receipt.json'))
        assert receipt['status']=='COMPLETE' and not terminal['failure']
        assert terminal['selected_incumbent_in_budget'] and terminal['final']['independently_audited']
        for cutoff in ((55,58) if index%2==0 else (58,55)):
            endpoint=next(h for h in reversed(terminal['history'])
                if h['elapsed_s']<=cutoff and h['score']['independently_audited'])
            source=f'originals/alns{cutoff}_{c["id"]}.json'
            save(folder/source,dict(routes=endpoint['routes'],final=endpoint['score'],
                source_cell=c['id'],archived_elapsed_s=endpoint['elapsed_s'],cutoff_s=cutoff))
            arm='CONTROL55' if cutoff==55 else 'LATE58'
            cells.append(dict(c,id=f'AS_{c["case"]}_{c["block_seed"]}_{arm}',arm=arm,
                group='schedule58',depth=0,repeat=0,source_cell=c['id'],source=source,
                source_elapsed_s=endpoint['elapsed_s'],seconds=60-cutoff,cutoff_s=cutoff,
                archived60_score=terminal['final'],archived60_distance=terminal['distance_decomposition']))
    assert len(cells)==44 and len({c['geometry'] for c in cells})==11
    stage=read(HERE/'budget_request.json')['stages']['probe']
    arms=sorted({c['arm'] for c in cells})
    cell_limits={a:stage['cell_limits'] for a in arms}
    post_limits={a:stage['post_limits'] for a in arms}
    stages=dict(load=stage['load_limits'])
    for name,caps in [('online',cell_limits),('post',post_limits)]:
        stages[name]={k:sum(caps[c['arm']].get(k,0) for c in cells) for k in KEYS}
    limits={k:sum(v.get(k,0) for v in stages.values()) for k in KEYS}
    limits['total']=sum(limits[k] for k in KEYS[:-1])
    scope=read(SOURCE/'scope.json')
    scope.update(scope_id='autonomous5h_alns58_20261115',artifacts=[],allowed=[dict(fold=0,role='validation',case=c) for c in sorted({c['case'] for c in cells})])
    plan=dict(old,cells=cells,checkpoints={},runtime=resource,limits=limits,stage_limits=stages,
        cell_limits=cell_limits,post_limits=post_limits,state_limits={a:15 for a in arms},
        paths=dict(root=str(remote),workspace=str(remote)),scope_file=str(remote/'scope.json'),
        worker_entry=str(remote/'probe_worker.py'))
    for name in ('ejection.py', 'reinsertion.py', 'candidate.py', 'ejection_worker.py', 'probe_worker.py', 'pilot_worker.py', 'native_screen.py', 'native_tail.py', 'tail_kernel.py', 'kernel.py', 'round02_kernel.py', 'fixed_count_regroup.py', 'regroup.cpp', 'xtw_adapter.py'):
        shutil.copyfile(HERE/name,folder/name)
    for entry in plan['derived_instances'].values():
        shutil.copyfile(SOURCE/entry['file'],folder/entry['file'])
        name=entry['source_name']+'.vrp'
        shutil.copyfile(SOURCE/'originals'/name,folder/'originals'/name)
    save(folder/'scope.json',scope)
    save(folder/'plan.json',plan)
    return plan
