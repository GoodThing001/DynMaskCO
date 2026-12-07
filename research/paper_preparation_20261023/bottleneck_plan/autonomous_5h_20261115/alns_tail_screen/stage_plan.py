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
    remote=REMOTE/'_autonomous5h_alns_tail_probe_20261115'
    (folder/'originals').mkdir()
    cells=[]
    starts=[c for c in old['cells'] if c['arm']=='ALNS' and c['geometry'].startswith('XTW')]
    for c in starts:
        with gzip.open(SOURCE/'recovered/outputs/cells'/c['id']/'terminal.json.gz','rt') as stream:
            t=json.load(stream)
        receipt=read(SOURCE/'recovered/outputs/audit'/(c['id']+'_receipt.json'))
        assert receipt['status']=='COMPLETE' and not t['failure']
        assert t['selected_incumbent_in_budget'] and t['final']['independently_audited']
        endpoint=next(h for h in reversed(t['history'])
                      if h['elapsed_s']<=55 and h['score']['independently_audited'])
        source=f'originals/alns55_{c["id"]}.json'
        save(folder/source,dict(routes=endpoint['routes'],final=endpoint['score'],
             source_cell=c['id'],source_elapsed_s=endpoint['elapsed_s'],
             archived60_score=t['final'],archived60_routes=t['routes']))
        cells.append(dict(c,id=f'AT_{c["case"]}_{c["block_seed"]}',arm='ALNS_TAIL',
            group='alns_tail',depth=0,repeat=0,source_cell=c['id'],source=source,
            source_elapsed_s=endpoint['elapsed_s'],seconds=5,
            archived60_score=t['final'],archived60_distance=t['distance_decomposition']))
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
    scope.update(scope_id='paired_route_repair_20261115',artifacts=[],allowed=[dict(fold=0,role='validation',case=c) for c in sorted({c['case'] for c in cells})])
    plan=dict(old,cells=cells,checkpoints={},runtime=resource,limits=limits,stage_limits=stages,
        cell_limits=cell_limits,post_limits=post_limits,state_limits={a:12 for a in arms},
        paths=dict(root=str(remote),workspace=str(remote)),scope_file=str(remote/'scope.json'),
        worker_entry=str(remote/'probe_worker.py'))
    for name in ('ejection.py','reinsertion.py','pair_repair.py','receiver_reorder.py','swap_economic.py','iter_candidate.py','probe_worker.py'):
        shutil.copyfile(HERE/name,folder/name)
    shutil.copyfile(SOURCE/'xtw_adapter.py',folder/'xtw_adapter.py')
    for entry in plan['derived_instances'].values():
        shutil.copyfile(SOURCE/entry['file'],folder/entry['file'])
        name=entry['source_name']+'.vrp'
        shutil.copyfile(SOURCE/'originals'/name,folder/'originals'/name)
    save(folder/'scope.json',scope)
    save(folder/'plan.json',plan)
    return plan
