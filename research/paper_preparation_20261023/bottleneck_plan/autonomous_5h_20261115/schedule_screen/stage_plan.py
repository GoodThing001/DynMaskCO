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
    with path.open('x', encoding='utf8') as stream:
        json.dump(value, stream, ensure_ascii=False, indent=2, allow_nan=False)


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def archived_endpoint(terminal, cutoff):
    eligible = [h for h in terminal['history'] if h['elapsed_s'] <= cutoff
                and h['score']['independently_audited']]
    if not eligible:
        raise ValueError('No independently audited incumbent before cutoff')
    return max(eligible, key=lambda h:h['elapsed_s'])


def stage_plan(phase, folder, depth, resource):
    old = read(SOURCE/'plan.json')
    remote = REMOTE/'_autonomous5h_schedule_probe_20261115'
    (folder/'originals').mkdir()
    cells = []
    starts = [c for c in old['cells'] if c['arm']=='EJECTION' and c['geometry'].startswith('XTW')]
    for index, cell in enumerate(starts):
        with gzip.open(SOURCE/'recovered/outputs/cells'/cell['id']/'terminal.json.gz', 'rt') as stream:
            terminal = json.load(stream)
        receipt = read(SOURCE/'recovered/outputs/audit'/(cell['id']+'_receipt.json'))
        if receipt['status']!='COMPLETE' or terminal['failure']:
            raise ValueError('Incomplete archived source')
        order = (50,55) if index%2==0 else (55,50)
        for cutoff in order:
            endpoint = archived_endpoint(terminal, cutoff)
            source = f'originals/S{cutoff}_{cell["id"]}.json'
            save(folder/source, dict(routes=endpoint['routes'], final=endpoint['score'],
                 archived_elapsed_s=endpoint['elapsed_s'], cutoff_s=cutoff))
            cells.append(dict(cell,id=f'SCH_{cell["case"]}_{cell["block_seed"]}_S{cutoff}',
                arm=f'S{cutoff}',group='schedule',depth=0,repeat=0,source_cell=cell['id'],source=source,
                seconds=60-cutoff,cutoff_s=cutoff,source_elapsed_s=endpoint['elapsed_s']))
    if len(cells)!=66:
        raise ValueError('Expected 33 archived starts and two schedules')
    stage = read(HERE/'budget_request.json')['stages']['probe']
    arms = ('S50','S55')
    cell_limits = {a:stage['cell_limits'] for a in arms}
    post_limits = {a:stage['post_limits'] for a in arms}
    stages = dict(load=stage['load_limits'])
    for name,caps in [('online',cell_limits),('post',post_limits)]:
        stages[name]={k:sum(caps[c['arm']].get(k,0) for c in cells) for k in KEYS}
    limits={k:sum(v.get(k,0) for v in stages.values()) for k in KEYS}
    limits['total']=sum(limits[k] for k in KEYS[:-1])
    budget=read(HERE/'budget_request.json')
    if any(limits[k]!=budget['request_pools'][k] for k in KEYS):
        raise ValueError('Request pool mismatch')
    scope=read(SOURCE/'scope.json')
    scope.update(scope_id='autonomous5h_schedule_20261115',artifacts=[],allowed=[
        dict(fold=0,role='validation',case=c) for c in sorted({c['case'] for c in cells})])
    plan=dict(old,cells=cells,checkpoints={},runtime=resource,limits=limits,stage_limits=stages,
        cell_limits=cell_limits,post_limits=post_limits,state_limits={a:15 for a in arms},
        paths=dict(root=str(remote),workspace=str(remote)),scope_file=str(remote/'scope.json'),
        worker_entry=str(remote/'probe_worker.py'))
    names=('ejection.py','reinsertion.py','candidate.py','ejection_worker.py','probe_worker.py',
           'pilot_worker.py','native_screen.py','native_tail.py','tail_kernel.py','kernel.py',
           'round02_kernel.py','fixed_count_regroup.py','regroup.cpp','xtw_adapter.py')
    for name in names:
        shutil.copyfile(HERE/name,folder/name)
    for entry in plan['derived_instances'].values():
        shutil.copyfile(SOURCE/entry['file'],folder/entry['file'])
        name=entry['source_name']+'.vrp'
        shutil.copyfile(SOURCE/'originals'/name,folder/'originals'/name)
    save(folder/'scope.json',scope)
    save(folder/'plan.json',plan)
    return plan
