"""Bind the online matrix to frozen task identities and request pools."""
import csv
import hashlib
import json
from pathlib import PurePosixPath
import shutil

from contract import BASE, HERE, KEYS, SOURCE, read

REMOTE=PurePosixPath('/home/hzeng/project/MASKCO-Main')
SEALED=BASE/'depot_cover_iteration_20261111/confirmation_inputs'


def save(path, value):
    with path.open('x',encoding='utf8') as stream:
        json.dump(value,stream,ensure_ascii=False,indent=2,allow_nan=False)
        stream.write('\n')


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def stage_plan(phase, folder, depth, resource):
    stage=read(HERE/'budget_request.json')['stages'][phase]
    old=read(SOURCE/'plan.json')
    by_case={c['case']:c for c in old['cells']}
    derived={} if phase=='confirm' else old['derived_instances']
    (folder/'originals').mkdir()
    with (HERE/f'matrix_{phase}.csv').open(encoding='utf8') as stream:
        matrix=list(csv.DictReader(stream))
    cells=[]
    for row in matrix:
        case=row['case']
        if phase=='confirm' and case not in by_case:
            original=SEALED/(row['geometry']+'.vrp')
            projection=SEALED/(case+'.json')
            data=read(projection)
            if sha(original)!=data['source_sha256']:
                raise ValueError('Held-out source identity differs')
            geometry=hashlib.sha256(json.dumps([n[1:3] for n in data['nodes']],separators=(',',':')).encode()).hexdigest()
            entry=dict(file=projection.name,sha256=sha(projection),source_name=row['geometry'],geometry_sha256=geometry)
            derived[case]=entry
            by_case[case]=dict(fold=0,role='validation',task_identity=dict(old['cells'][0]['task_identity'],
                case=case,role='validation',source_sha256=entry['sha256'],geometry_sha256=geometry))
        identity=by_case[case]
        cell={k:identity[k] for k in ('fold','role','task_identity')}
        cell.update(id=row['id'],case=case,geometry=row['geometry'],block_seed=int(row['block_seed']),
                    arm=row['arm'],seconds=int(row['seconds']),search_seed=int(row['search_seed']))
        cells.append(cell)
    if len(cells)!=stage['cells'] or len({c['id'] for c in cells})!=len(cells):
        raise ValueError('Registered matrix differs')
    stages={'load':stage['load_limits']}
    for name,key in (('online','cell_limits'),('post','post_limits')):
        stages[name]={k:sum(stage[key][c['arm']].get(k,0) for c in cells) for k in KEYS}
    limits={k:sum(v.get(k,0) for v in stages.values()) for k in KEYS}
    if any(limits[k]!=stage['pools'][k] for k in KEYS):
        raise ValueError('Request pool accounting differs')
    limits['total']=sum(limits[k] for k in KEYS[:-1])
    if limits['total']!=stage['pools']['total_route_request_pools']:
        raise ValueError('Combined request pools differ')
    remote=REMOTE/f'_economic_feedback_resume02_{phase}_20261116'
    scope=read(SOURCE/'scope.json')
    scope.update(scope_id=f'economic_feedback_resume02_{phase}_20261116',artifacts=[],
        allowed=[dict(fold=f,role=r,case=c) for f,r,c in sorted({(x['fold'],x['role'],x['case']) for x in cells})])
    plan=dict(frozen_root=old['frozen_root'],dependencies=old['dependencies'],cells=cells,
        checkpoints={},runtime=resource,limits=limits,stage_limits=stages,
        cell_limits=stage['cell_limits'],post_limits=stage['post_limits'],
        state_limits={a:b['independent']//100 for a,b in stage['post_limits'].items()},
        paths=dict(root=str(remote),workspace=str(remote)),scope_file=str(remote/'scope.json'),
        derived_instances=derived,worker_entry=str(remote/'ejection_worker.py'),
        timing_contract=dict(windows=[[29,30],[58,59]],
                             trigger='first safe iteration boundary within fixed absolute window',
                             arms={'ALNS':'no economic calls','RESET_BOTH':'replace best/current',
                                   'SELECTED':read(HERE/'selected.json')['feedback']},
                             archive='separate native audit threshold and economic archive; merge at finalization',
                             source='global independently audited best from native and economic histories',
                             cache_policy='clear after every economic call in both enhanced arms',
                             total_nominal_operator_seconds=2,unused_time='return to ALNS'),
        selected_component=read(HERE/'selected.json')['component'],
        selected_feedback=read(HERE/'selected.json')['feedback'])
    for name in read(HERE/'locked_modules.json'):
        shutil.copyfile(HERE/name,folder/name)
    for entry in derived.values():
        source=SEALED if phase=='confirm' else SOURCE
        path=source/entry['file']
        if sha(path)!=entry['sha256']:
            raise ValueError('Frozen projection identity differs')
        shutil.copyfile(path,folder/path.name)
        original=entry['source_name']+'.vrp'
        shutil.copyfile(source/('' if phase=='confirm' else 'originals')/original,folder/'originals'/original)
    save(folder/'plan.json',plan)
    save(folder/'scope.json',scope)
    return plan
