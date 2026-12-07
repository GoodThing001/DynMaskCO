import gzip
import hashlib
import json
from pathlib import PurePosixPath
import shutil

from contract import HERE, BASE, read

REMOTE = PurePosixPath('/home/hzeng/project/MASKCO-Main')
SOURCE = HERE.parent/'long_tail_screen/probe'
KEYS = ('prep_strict','core_strict','post_closing_strict','independent','forward_attempts')


def save(path, value):
    with path.open('x',encoding='utf8') as stream:
        json.dump(value,stream,ensure_ascii=False,indent=2,allow_nan=False)


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def stage_plan(phase, folder, depth, resource):
    old=read(SOURCE/'plan.json')
    remote=REMOTE/'_autonomous5h_long_paironly_probe_20261115'
    (folder/'originals').mkdir()
    cells=[]
    assert read(SOURCE/'summary.json')['status']=='COMPLETE'
    starts=[c for c in old['cells'] if c['arm']=='LONG_TAIL']
    for c in starts:
        archived_source=read(SOURCE/c['source'])
        with gzip.open(SOURCE/'recovered/outputs/cells'/c['id']/'terminal.json.gz','rt') as stream:
            full=json.load(stream)
        receipt=read(SOURCE/'recovered/outputs/audit'/(c['id']+'_receipt.json'))
        assert receipt['status']=='COMPLETE' and not full['failure']
        assert full['selected_incumbent_in_budget'] and full['final']['independently_audited']
        assert archived_source['routes']==full['history'][0]['routes']
        assert archived_source['final']==full['history'][0]['score']
        assert archived_source['archived_elapsed_s']<=58 and c['seconds']==2
        source=f'originals/pair58_{c["id"]}.json'
        save(folder/source,archived_source)
        addon=full['ejection']
        native_count=len(full['pipeline']['history'])-len(addon['history'])-len(full['pipeline']['long_tail']['history'])
        native_gain=(full['pipeline']['history'][native_count-1]['score']['net_benefit_U']-archived_source['final']['net_benefit_U']) if native_count else 0
        cells.append(dict(c,id=f'LP58_{c["case"]}_{c["block_seed"]}',arm='LONG_PAIRONLY',
            group='long_paironly',depth=0,repeat=0,source_cell=c['id'],source=source,
            original_alns_cell=c.get('original_alns_cell',c['source_cell']),
            archived_full_cell=c['id'],archived_full_score=full['final'],
            archived_full_distance=full['distance_decomposition'],
            archived_full_native=full['pipeline']['native'],archived_full_native_gain_U=native_gain,
            archived_full_long_gain_U=sum(h['gain_U'] for h in full['pipeline']['long_tail']['history']),
            archived_full_rr_gain_U=sum(h['gain_U'] for h in addon['history'])-sum(h['gain_U'] for h in addon['extra']['history']),
            archived_full_swap_gain_U=sum(h['gain_U'] for h in addon['extra']['history'])))
    assert len(cells)==22 and len({c['geometry'] for c in cells})==11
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
    scope.update(scope_id='autonomous5h_long_paironly_20261115',artifacts=[],allowed=[dict(fold=0,role='validation',case=c) for c in sorted({c['case'] for c in cells})])
    plan=dict(old,cells=cells,checkpoints={},runtime=resource,limits=limits,stage_limits=stages,
        cell_limits=cell_limits,post_limits=post_limits,state_limits={a:17 for a in arms},
        paths=dict(root=str(remote),workspace=str(remote)),scope_file=str(remote/'scope.json'),
        worker_entry=str(remote/'probe_worker.py'))
    for name in ('ejection.py', 'reinsertion.py', 'candidate.py', 'ejection_worker.py', 'probe_worker.py', 'long_tail_exchange.py', 'pilot_worker.py', 'native_screen.py', 'native_tail.py', 'tail_kernel.py', 'kernel.py', 'round02_kernel.py', 'fixed_count_regroup.py', 'regroup.cpp', 'xtw_adapter.py'):
        shutil.copyfile(HERE/name,folder/name)
    for entry in plan['derived_instances'].values():
        shutil.copyfile(SOURCE/entry['file'],folder/entry['file'])
        name=entry['source_name']+'.vrp'
        shutil.copyfile(SOURCE/'originals'/name,folder/'originals'/name)
    save(folder/'scope.json',scope)
    save(folder/'plan.json',plan)
    return plan
