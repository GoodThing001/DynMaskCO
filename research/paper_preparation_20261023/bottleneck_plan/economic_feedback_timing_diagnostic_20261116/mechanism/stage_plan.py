"""Twenty-two shared prefixes and sixty-six fixed-iteration continuations."""
import hashlib
import json
from pathlib import PurePosixPath
import random
import shutil

from contract import HERE,BASE,read

REMOTE=PurePosixPath('/home/hzeng/project/MASKCO-Main')
REMOTE_STAGE=REMOTE/'_economic_feedback_timing_diagnostic_20261116'
ANCHOR=BASE/'economic_timing_20261116/screen/probe'
MODES=('ARCHIVE_ONLY','BEST_ONLY','RESET_BOTH')
KEYS=('prep_strict','core_strict','post_closing_strict','independent','forward_attempts')
MODULES=('runtime_progress.py','probe_worker.py','fork_engine.py','feedback.py','timing_pipeline.py','ejection.py',
 'reinsertion.py','candidate.py','long_tail_exchange.py','pilot_worker.py','native_screen.py',
 'native_tail.py','tail_kernel.py','kernel.py','round02_kernel.py','fixed_count_regroup.py',
 'regroup.cpp','xtw_adapter.py')


def save(path,value):
    with path.open('x',encoding='utf8') as stream:
        json.dump(value,stream,ensure_ascii=False,indent=2,allow_nan=False)


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def matrix(old):
    cases={c['case']:c for c in old['cells']}
    if len(cases)!=11 or len({c['geometry'] for c in cases.values()})!=11:
        raise ValueError('Expected eleven already-seen geometries')
    cells,blocks=[],[]
    for seed in (17000,17001):
        for case,source in sorted(cases.items()):
            block=f'EF_A_{case}_{seed}'
            order=list(MODES)
            random.Random(f'feedback-A-20261116-{case}-{seed}').shuffle(order)
            shared=dict(case=case,geometry=source['geometry'],fold=0,role='validation',
                block_seed=seed,search_seed=seed,seconds=185,block_id=block,
                task_identity=source['task_identity'])
            common=dict(shared,id=block+'_COMMON',arm='COMMON')
            branches=[dict(shared,id=block+'_'+arm,arm=arm) for arm in order]
            cells.extend([common,*branches])
            blocks.append(dict(id=block,common_id=common['id'],branch_ids=[c['id'] for c in branches],
                branch_order=order,case=case,geometry=source['geometry'],seed=seed))
    return cells,blocks


def stage_plan(phase,folder,depth,resource):
    old=read(ANCHOR/'plan.json')
    cells,blocks=matrix(old)
    blocks=[b for b in blocks if b['case']=='xtw_n101_derived' and b['seed']==17000]
    assert len(blocks)==1
    cells=[c for c in cells if c['block_id']==blocks[0]['id']]
    for cell in cells: cell['seconds']=465
    old=dict(old,derived_instances={k:v for k,v in old['derived_instances'].items() if k=='xtw_n101_derived'})
    stage=read(HERE/'budget_request.json')['stages']['probe']
    cell_limits=stage['cell_limits']
    post_limits=stage['post_limits']
    stages=dict(load=stage['load_limits'])
    for domain,caps in [('online',cell_limits),('post',post_limits)]:
        stages[domain]={k:sum(caps[c['arm']].get(k,0) for c in cells) for k in KEYS}
    limits={k:sum(v.get(k,0) for v in stages.values()) for k in KEYS}
    limits['total']=sum(limits[k] for k in KEYS[:-1])
    scope=read(ANCHOR/'scope.json')
    scope.update(scope_id='economic_feedback_timing_diagnostic_20261116',artifacts=[],allowed=[
        dict(fold=0,role='validation',case=case) for case in sorted({c['case'] for c in cells})])
    plan=dict(old,cells=cells,blocks=blocks,checkpoints={},runtime=resource,limits=limits,stage_limits=stages,
        cell_limits=cell_limits,post_limits=post_limits,state_limits=stage['state_limits'],
        paths=dict(root=str(REMOTE_STAGE),workspace=str(REMOTE_STAGE)),scope_file=str(REMOTE_STAGE/'scope.json'),
        worker_entry=str(REMOTE_STAGE/'probe_worker.py'),search_starts_max=4,load_sessions_max=0,
        experiment=dict(blocks=1,prefix_iterations=128,branch_iterations=64,branches=3,
            economic_calls=1,economic_seconds=1,block_seconds=465,prefix_seconds=180,branch_seconds=90,
            endpoint_basis='FIXED_ITERATIONS',
            branch_cache='CLEAR_BEFORE_EACH_BRANCH',common_candidate_reused=True))
    (folder/'originals').mkdir()
    for name in MODULES:
        shutil.copyfile(HERE/name,folder/name)
    for entry in plan['derived_instances'].values():
        shutil.copyfile(ANCHOR/entry['file'],folder/entry['file'])
        name=entry['source_name']+'.vrp'
        shutil.copyfile(ANCHOR/'originals'/name,folder/'originals'/name)
    save(folder/'scope.json',scope)
    save(folder/'plan.json',plan)
    return plan
