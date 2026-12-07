import gzip
import hashlib
import json
from pathlib import PurePosixPath
import shutil

from contract import HERE, BASE, read

REMOTE = PurePosixPath('/home/hzeng/project/MASKCO-Main')
SOURCE = HERE.parent/'dev'
KEYS = ('prep_strict','core_strict','post_closing_strict','independent','forward_attempts')


def save(path, value):
    with path.open('x',encoding='utf8') as stream:
        json.dump(value,stream,ensure_ascii=False,indent=2,allow_nan=False)


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def stage_plan(phase, folder, depth, resource):
    old=read(SOURCE/'plan.json')
    remote=REMOTE/'_autonomous5h_alns_paironly_probe_20261115'
    (folder/'originals').mkdir()
    cells=[]
    rr_root=HERE.parent/'alns_tail_screen/probe'
    assert read(rr_root/'summary.json')['status']=='COMPLETE'
    rr_plan=read(rr_root/'plan.json')
    rr_cells={c['source_cell']:c for c in rr_plan['cells']}
    full_root=HERE.parent/'alns_labelled_screen/probe'
    assert read(full_root/'summary.json')['status']=='COMPLETE'
    full_cells={c['source_cell']:c for c in read(full_root/'plan.json')['cells']}
    starts=[c for c in old['cells'] if c['arm']=='ALNS' and c['geometry'].startswith('XTW')]
    for c in starts:
        with gzip.open(SOURCE/'recovered/outputs/cells'/c['id']/'terminal.json.gz','rt') as stream:
            t=json.load(stream)
        receipt=read(SOURCE/'recovered/outputs/audit'/(c['id']+'_receipt.json'))
        assert receipt['status']=='COMPLETE' and not t['failure']
        assert t['selected_incumbent_in_budget'] and t['final']['independently_audited']
        endpoint=next(h for h in reversed(t['history'])
                      if h['elapsed_s']<=55 and h['score']['independently_audited'])
        rr_cell=rr_cells[c['id']]
        rr_source=read(rr_root/rr_cell['source'])
        assert rr_source['routes']==endpoint['routes'] and rr_source['final']==endpoint['score']
        with gzip.open(rr_root/'recovered/outputs/cells'/rr_cell['id']/'terminal.json.gz','rt') as stream:
            rr_terminal=json.load(stream)
        assert rr_terminal['final']['independently_audited'] and not rr_terminal['failure']
        full_cell=full_cells[c['id']]
        full_source=read(full_root/full_cell['source'])
        assert full_source['routes']==endpoint['routes'] and full_source['final']==endpoint['score']
        with gzip.open(full_root/'recovered/outputs/cells'/full_cell['id']/'terminal.json.gz','rt') as stream:
            full_terminal=json.load(stream)
        assert full_terminal['final']['independently_audited'] and not full_terminal['failure']
        addon=full_terminal['ejection']
        full_native_count=len(full_terminal['pipeline']['history'])-len(addon['history'])
        full_native_gain=(full_terminal['pipeline']['history'][full_native_count-1]['score']['net_benefit_U']-endpoint['score']['net_benefit_U']) if full_native_count else 0
        source=f'originals/alns55_{c["id"]}.json'
        save(folder/source,dict(routes=endpoint['routes'],final=endpoint['score'],
             source_cell=c['id'],source_elapsed_s=endpoint['elapsed_s'],archived_elapsed_s=endpoint['elapsed_s'],
             archived60_score=t['final'],archived60_routes=t['routes']))
        cells.append(dict(c,id=f'AT_{c["case"]}_{c["block_seed"]}',arm='ALNS_PAIRONLY',
            group='alns_paironly',depth=0,repeat=0,source_cell=c['id'],source=source,
            source_elapsed_s=endpoint['elapsed_s'],seconds=5,cutoff_s=55,
            archived60_score=t['final'],archived60_distance=t['distance_decomposition'],
            archived_rr_cell=rr_cell['id'],archived_rr_score=rr_terminal['final'],
            archived_rr_distance=rr_terminal['distance_decomposition'],
            archived_full_cell=full_cell['id'],archived_full_score=full_terminal['final'],
            archived_full_distance=full_terminal['distance_decomposition'],
            archived_full_native=full_terminal['pipeline']['native'],
            archived_full_native_gain_U=full_native_gain,
            archived_full_rr_gain_U=sum(h['gain_U'] for h in addon['history'])-sum(h['gain_U'] for h in addon['extra']['history']),
            archived_full_swap_gain_U=sum(h['gain_U'] for h in addon['extra']['history'])))
    assert len(cells)==33 and len({c['geometry'] for c in cells})==11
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
    scope.update(scope_id='autonomous5h_alns_paironly_20261115',artifacts=[],allowed=[dict(fold=0,role='validation',case=c) for c in sorted({c['case'] for c in cells})])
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
