import gzip
import hashlib
import json
from pathlib import PurePosixPath
import shutil

from contract import HERE,BASE,read

REMOTE=PurePosixPath('/home/hzeng/project/MASKCO-Main')
REMOTE_STAGE=REMOTE/'_economic_timing_screen_20261116'
ARCHIVE=BASE/'autonomous_5h_20261115'
SOURCES=(('alns_labelled_online/dev',{14200,14201}),('alns58_online/dev',{14600}),
         ('long_tail_online/dev',{14800}))
KEYS=('prep_strict','core_strict','post_closing_strict','independent','forward_attempts')
MODULES=('ejection.py','reinsertion.py','candidate.py','long_tail_exchange.py','probe_worker.py',
         'timing_pipeline.py','pilot_worker.py','native_screen.py','native_tail.py','tail_kernel.py',
         'kernel.py','round02_kernel.py','fixed_count_regroup.py','regroup.cpp','xtw_adapter.py')


def save(path,value):
    with path.open('x',encoding='utf8') as stream:
        json.dump(value,stream,ensure_ascii=False,indent=2,allow_nan=False)


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def stage_plan(phase,folder,depth,resource):
    anchor=ARCHIVE/SOURCES[0][0]
    old=read(anchor/'plan.json')
    (folder/'originals').mkdir()
    cells=[]
    source_index=0
    for relative,seeds in SOURCES:
        source_root=ARCHIVE/relative
        source_plan=read(source_root/'plan.json')
        if source_plan['dependencies']!=old['dependencies']:
            raise ValueError('Frozen source dependencies differ')
        for cell in source_plan['cells']:
            if cell['arm']!='ALNS' or cell['block_seed'] not in seeds:
                continue
            if not cell['geometry'].startswith('XTW'):
                raise ValueError('Only the eleven archived development geometries are admitted')
            with gzip.open(source_root/'recovered/outputs/cells'/cell['id']/'terminal.json.gz','rt') as stream:
                terminal=json.load(stream)
            receipt=read(source_root/'recovered/outputs/audit'/(cell['id']+'_receipt.json'))
            if receipt['status']!='COMPLETE' or terminal['failure'] or not terminal['selected_incumbent_in_budget']:
                raise ValueError('Archived ALNS source is incomplete')
            endpoint=next(h for h in reversed(terminal['history'])
                if h['elapsed_s']<=58 and h['score']['independently_audited'])
            source=f'originals/ALNS58_{cell["case"]}_{cell["block_seed"]}.json'
            save(folder/source,dict(routes=endpoint['routes'],final=endpoint['score'],
                archived_elapsed_s=endpoint['elapsed_s'],source_cell=cell['id'],archive=relative))
            arms=('FULL','CORE','FULL_SPLIT','CORE_SPLIT')
            shift=source_index%4
            for arm in arms[shift:]+arms[:shift]:
                cells.append(dict(cell,id=f'ET_A_{cell["case"]}_{cell["block_seed"]}_{arm}',arm=arm,
                    group='economic_timing',depth=0,repeat=0,source_cell=cell['id'],source=source,
                    archive=relative,source_elapsed_s=endpoint['elapsed_s'],seconds=60,replay_seconds=2,
                    cutoff_s=58,recipe=arm.split('_')[0],split=arm.endswith('_SPLIT'),
                    archived60_score=terminal['final'],archived60_distance=terminal['distance_decomposition']))
            source_index+=1
    if source_index!=44 or len(cells)!=176 or len({c['geometry'] for c in cells})!=11:
        raise ValueError('Expected eleven geometries by four archived ALNS starts and four arms')
    stage=read(HERE/'budget_request.json')['stages']['probe']
    arms=sorted({c['arm'] for c in cells})
    cell_limits={arm:stage['cell_limits'] for arm in arms}
    post_limits={arm:stage['post_limits'] for arm in arms}
    stages=dict(load=stage['load_limits'])
    for domain,caps in [('online',cell_limits),('post',post_limits)]:
        stages[domain]={k:sum(caps[c['arm']].get(k,0) for c in cells) for k in KEYS}
    limits={k:sum(v.get(k,0) for v in stages.values()) for k in KEYS}
    limits['total']=sum(limits[k] for k in KEYS[:-1])
    scope=read(anchor/'scope.json')
    scope.update(scope_id='economic_timing_screen_20261116',artifacts=[],allowed=[
        dict(fold=0,role='validation',case=case) for case in sorted({c['case'] for c in cells})])
    plan=dict(old,cells=cells,checkpoints={},runtime=resource,limits=limits,stage_limits=stages,
        cell_limits=cell_limits,post_limits=post_limits,state_limits={arm:33 for arm in arms},
        paths=dict(root=str(REMOTE_STAGE),workspace=str(REMOTE_STAGE)),scope_file=str(REMOTE_STAGE/'scope.json'),
        worker_entry=str(REMOTE_STAGE/'probe_worker.py'))
    for name in MODULES:
        shutil.copyfile(HERE/name,folder/name)
    for entry in plan['derived_instances'].values():
        shutil.copyfile(anchor/entry['file'],folder/entry['file'])
        name=entry['source_name']+'.vrp'
        shutil.copyfile(anchor/'originals'/name,folder/'originals'/name)
    save(folder/'scope.json',scope)
    save(folder/'plan.json',plan)
    return plan
