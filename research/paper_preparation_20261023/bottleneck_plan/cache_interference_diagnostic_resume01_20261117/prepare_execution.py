"""Bind the approved paired diagnostic to existing frozen input identities."""
import csv
import json
from pathlib import Path
import shutil

ROOT=Path(__file__).resolve().parent
BASE=ROOT.parent
REMOTE='/home/hzeng/project/MASKCO-Main/_cache_diagnostic_resume01_20261117'
KEYS=('prep_strict','core_strict','post_closing_strict','independent','forward_attempts')

def read(p):return json.loads(p.read_text(encoding='utf-8-sig'))
def save(p,v):
    with p.open('x',encoding='utf-8') as f:json.dump(v,f,ensure_ascii=False,indent=2)

def main():
    folder=ROOT/'run';folder.mkdir();(folder/'originals').mkdir()
    source=BASE/'autonomous_anchor_validation_20261116/online/screen'
    old=read(source/'plan.json');by_geo={c['geometry']:c for c in old['cells']}
    matrix=list(csv.DictReader((ROOT/'matrix_diagnostic.csv').open(encoding='utf-8')))
    blocks=[];cells=[]
    for bid in dict.fromkeys(r['block_id'] for r in matrix):
        rows=[r for r in matrix if r['block_id']==bid];row=rows[0];base=by_geo[row['geometry']]
        arms=['PREFIX','PROBE',*[r['arm'] for r in rows]];ids=[]
        for arm in arms:
            c={k:base[k] for k in ('case','geometry','fold','role','task_identity')}
            c.update(id=bid+'_'+arm,arm=arm,block_id=bid,block_seed=int(row['block_seed']),
                     search_seed=int(row['search_seed']),seconds=45 if arm=='PREFIX' else 5 if arm=='PROBE' else 31)
            cells.append(c);ids.append(c['id'])
        blocks.append(dict(id=bid,geometry=row['geometry'],seed=int(row['block_seed']),
                           search_seed=int(row['search_seed']),prefix_id=ids[0],probe_id=ids[1],branch_ids=ids[2:]))
    arms={c['arm'] for c in cells}
    caps={a:dict(core_strict=1000000 if a=='PROBE' else 16000000,
                 independent=100000 if a=='PROBE' else 200000,forward_attempts=0) for a in arms}
    post={a:dict(post_closing_strict=100000,independent=100000,forward_attempts=0) for a in arms}
    stages={'load':dict(prep_strict=600,independent=600,forward_attempts=0)}
    for name,limits in [('online',caps),('post',post)]:
        stages[name]={k:sum(limits[c['arm']].get(k,0) for c in cells) for k in KEYS}
    limits={k:sum(s.get(k,0) for s in stages.values()) for k in KEYS};limits['total']=sum(limits.values())
    assert limits['total']==read(ROOT/'budget_request.json')['request_cap_total']
    derived={c:old['derived_instances'][c] for c in sorted({r['case'] for r in cells})}
    plan=dict(frozen_root=old['frozen_root'],dependencies=old['dependencies'],cells=cells,blocks=blocks,
        runtime=dict(cpu=0,gpu=None,threads=1),limits=limits,stage_limits=stages,
        cell_limits=caps,post_limits=post,state_limits={a:1000 for a in arms},
        derived_instances=derived,paths=dict(root=REMOTE,workspace=REMOTE),
        scope_file=REMOTE+'/scope.json',worker_entry=REMOTE+'/diagnostic_worker.py',checkpoints={})
    scope=read(source/'scope.json');scope.update(scope_id='CACHE_DIAGNOSTIC_20261117',artifacts=[],
        allowed=[dict(fold=0,role='validation',case=c) for c in derived])
    for name in read(source.parent/'locked_modules.json'):
        shutil.copyfile(source/name,folder/name)
    for name in ('fork_engine.py','runtime_progress.py'):
        shutil.copyfile(BASE/'economic_feedback_resume03_20261116/mechanism'/name,folder/name)
    for name in ('diagnostic_worker.py','cache_isolation.py','check_local.py','check_linux.py','check_fullpath.py','report.py'):
        shutil.copyfile(ROOT/name,folder/name)
    for entry in derived.values():
        shutil.copyfile(source/entry['file'],folder/entry['file'])
        name=entry['source_name']+'.vrp';shutil.copyfile(source/'originals'/name,folder/'originals'/name)
    save(folder/'plan.json',plan);save(folder/'scope.json',scope)
    print(json.dumps(dict(status='PREPARED',blocks=len(blocks),tickets=len(cells),request_total=limits['total'])))

if __name__=='__main__':main()
