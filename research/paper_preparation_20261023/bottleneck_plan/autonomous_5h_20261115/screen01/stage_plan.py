import gzip
import hashlib
import json
from pathlib import PurePosixPath
import shutil

from contract import HERE, BASE, read

REMOTE = PurePosixPath('/home/hzeng/project/MASKCO-Main')
SOURCE = BASE/'route_reinsertion_prepared_20261113/dev'
KEYS = ('prep_strict','core_strict','post_closing_strict','independent','forward_attempts')


def save(path, value):
    with path.open('x',encoding='utf8') as stream:
        json.dump(value,stream,ensure_ascii=False,indent=2,allow_nan=False)


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def stage_plan(phase, folder, depth, resource):
    old=read(SOURCE/'plan.json')
    remote=REMOTE/'_autonomous5h_screen01_probe_20261115'
    (folder/'originals').mkdir()
    cells=[]
    starts=[c for c in old['cells'] if c['arm']=='EJECTION' and c['geometry'].startswith('XTW')]
    for group in ('repair',):
        for index,c in enumerate(starts):
            with gzip.open(SOURCE/'recovered/outputs/cells'/c['id']/'terminal.json.gz','rt') as stream:
                t=json.load(stream)
            receipt=read(SOURCE/'recovered/outputs/audit'/(c['id']+'_receipt.json'))
            assert receipt['status']=='COMPLETE' and t['final']['independently_audited']
            if group=='factorial':
                h=t['tail']['history']
                n=len(t['tail']['ejection']['history'])
                h=h[:-n] if n else h
                endpoint=h[-1] if h else next(x for x in reversed(t['history']) if abs(x['score']['net_benefit_U']-t['tail']['base_net_benefit_U'])<1e-7)
                routes,score=endpoint['routes'],endpoint['score']
                seconds=4
                arms=['D4_R8','D12_R8','D4_R12','D12_R12']
                widths=[(4,8),(12,8),(4,12),(12,12)]
            else:
                routes,score=t['routes'],t['final']
                seconds=max(0,min(2,60-t['timing']['search_finished_s']))
                arms=['CONTINUE','PAIR','REORDER','SWAP']
                widths=[(12,12)]*4
            source=f'originals/{group}_{c["id"]}.json'
            save(folder/source,dict(routes=routes,final=score))
            order=list(zip(arms,widths))
            shift=index%len(order)
            for arm,width in order[shift:]+order[:shift]:
                cells.append(dict(c,id=f'PR_{group}_{c["case"]}_{c["block_seed"]}_{arm}',
                    arm=arm,group=group,depth=0,repeat=0,source_cell=c['id'],source=source,
                    seconds=seconds,widths=width))
    assert len(cells)==132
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
        cell_limits=cell_limits,post_limits=post_limits,state_limits={a:3 for a in arms},
        paths=dict(root=str(remote),workspace=str(remote)),scope_file=str(remote/'scope.json'),
        worker_entry=str(remote/'probe_worker.py'))
    for name in ('ejection.py','reinsertion.py','pair_repair.py','receiver_reorder.py','swap_economic.py','probe_worker.py'):
        shutil.copyfile(HERE/name,folder/name)
    shutil.copyfile(SOURCE/'xtw_adapter.py',folder/'xtw_adapter.py')
    for entry in plan['derived_instances'].values():
        shutil.copyfile(SOURCE/entry['file'],folder/entry['file'])
        name=entry['source_name']+'.vrp'
        shutil.copyfile(SOURCE/'originals'/name,folder/'originals'/name)
    save(folder/'scope.json',scope)
    save(folder/'plan.json',plan)
    return plan
