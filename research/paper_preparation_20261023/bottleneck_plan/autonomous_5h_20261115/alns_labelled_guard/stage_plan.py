"""Bind the optional R/RC guard to previously authorized case identities."""
import csv
import hashlib
import json
from pathlib import PurePosixPath
import shutil
from contract import HERE,KEYS,read

REMOTE=PurePosixPath('/home/hzeng/project/MASKCO-Main')


def save(path,value):
    with path.open('x',encoding='utf8') as stream:
        json.dump(value,stream,ensure_ascii=False,indent=2,allow_nan=False)
        stream.write('\n')


def sha(path):return hashlib.sha256(path.read_bytes()).hexdigest()


def stage_plan(phase,folder,depth,resource):
    if phase!='guard':raise ValueError('guard only')
    source=HERE.parent/'dev'
    old=read(source/'plan.json');stage=read(HERE/'budget_request.json')['stages']['guard']
    by_case={c['case']:c for c in old['cells']};cells=[]
    with (HERE/'matrix_guard.csv').open() as stream:
        for row in csv.DictReader(stream):
            base=by_case[row['case']]
            cell={k:base[k] for k in ('fold','role','task_identity')}
            cell.update({k:row[k] for k in ('id','case','geometry','arm')})
            cell.update({k:int(row[k]) for k in ('block_seed','seconds','search_seed')})
            if cell['geometry']!=base['geometry']:raise ValueError('original geometry identity')
            cells.append(cell)
    if len(cells)!=12 or len({c['id'] for c in cells})!=12:raise ValueError('registered matrix')
    stages={'load':stage['load_limits']}
    for domain,caps in [('online',stage['cell_limits']),('post',stage['post_limits'])]:
        stages[domain]={k:sum(caps[c['arm']].get(k,0) for c in cells) for k in KEYS}
    limits={k:sum(x.get(k,0) for x in stages.values()) for k in KEYS}
    if any(limits[k]!=stage['pools'][k] for k in KEYS):raise ValueError('registered request pools')
    limits['total']=sum(limits[k] for k in KEYS[:-1])
    if limits['total']!=stage['pools']['total_route_request_pools']:raise ValueError('total request pool')
    remote=REMOTE/'_autonomous5h_alnslabelled_guard_guard_20261115'
    scope=read(source/'scope.json')
    scope.update(scope_id='autonomous5h_alnslabelled_guard_20261115',artifacts=[],allowed=[dict(fold=0,role='train',case=c) for c in ('r101','r201','rc101','rc201')])
    plan=dict(frozen_root=old['frozen_root'],dependencies=old['dependencies'],cells=cells,checkpoints={},depth=depth,runtime=resource,limits=limits,stage_limits=stages,cell_limits=stage['cell_limits'],post_limits=stage['post_limits'],state_limits={a:v['independent']//100 for a,v in stage['post_limits'].items()},paths=dict(root=str(remote),workspace=str(remote)),scope_file=str(remote/'scope.json'),derived_instances={},worker_entry=str(remote/'ejection_worker.py'))
    (folder/'originals').mkdir()
    for name in read(HERE/'locked_modules.json'):shutil.copyfile(HERE/name,folder/name)
    save(folder/'plan.json',plan);save(folder/'scope.json',scope)
    return plan
