"""Independent, train-only replay of every retained r1/r2 CUDA solution."""
import argparse
import collections
from contextlib import nullcontext
import hashlib
import json
import math
from pathlib import Path
import statistics
import sys
from functools import lru_cache
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
from project_paths import configure_imports,WORKSPACE_ROOT as ROOT
configure_imports(('static_profit',))
from profit_core import ProfitTask,verify_research_freeze,fold_definition

def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def load(p,default=None):return json.loads(p.read_text(encoding='utf-8')) if p.exists() else default
def save(p,value):
    with p.open('x',encoding='utf-8') as f:json.dump(value,f,indent=2,allow_nan=False)

@lru_cache(maxsize=8)
def task(case,condition):return ProfitTask(case,fold=0,role='train',**json.loads(condition))

def audit(root):
    out=root/'delivery';out.mkdir(exist_ok=False);summary=dict(branches=[],strict_routes_replayed=0,
        formal_test_enabled=False,validation_accessed=False,freeze=verify_research_freeze(),curves_are_train_only=True)
    curves={}
    for revision,folder in [('r1','outputs'),('r2','outputs_r2')]:
        for method in ['AttentionModel','POMO','DeepACO']:
            parent=root/folder/method;identity=load(parent/'identity.json')
            if not identity:raise ValueError('Missing actual GPU branch identity')
            for relative,digest in identity['source'].items():
                if sha(ROOT/relative)!=digest:raise ValueError('Recorded GPU runtime source changed: '+relative)
            order=load(parent/'order.json');panel=identity['training_panel'];rows=[];points=[]
            with (parent/'training.jsonl').open(encoding='utf-8') as history:
                for line in history:
                    row=json.loads(line);index=len(rows)
                    if row['update']!=index+1 or row['case']['role']!='train':raise ValueError('GPU history is not a continuous train branch')
                    item=panel[order[index]]
                    if item['case']!=row['case']['case'] or item['condition']!=row['case']['condition']:raise ValueError('Recorded training shuffle differs')
                    t=task(row['case']['case'],json.dumps(row['case']['condition'],sort_keys=True))
                    if t.ins['sha256']!=row['case']['source_sha256'] or t.ins['geometry_sha256']!=row['case']['geometry_sha256']:raise ValueError('Original train identity differs')
                    if len(row['routes'])!=identity['starts'] or len(row['scores'])!=identity['starts']:raise ValueError('Trajectory batch identity differs')
                    for routes,stored in zip(row['routes'],row['scores']):
                        actual=t.evaluate(routes,audit=True)
                        for key in ['net_benefit_U','quality_loss_value_U','equivalent_loss_cost_U','distance_km','refrigeration_cost_U','minimum_quality','used_vehicles']:
                            if not math.isclose(actual[key],stored[key],rel_tol=0,abs_tol=1e-7):raise ValueError('Independent train replay differs: '+key)
                        summary['strict_routes_replayed']+=1
                    d=row['diagnostic'];rows.append(row)
                    points.append(dict(update=row['update'],epoch=row['epoch'],phase=revision,gradient=d['policy_grad_norm_before_clipping_and_weight_decay'],
                        entropy=d['mean_entropy'],reward_std=d['reward_std'],advantage_std=d['advantage_std'],advantage_abs_U=d['advantage_abs_mean']*1000,
                        depot_probability=d['mean_depot_probability'],saturation=d['tanh_saturation_mean'],
                        gradient_groups={k:v['norm_before_weight_decay'] for k,v in d['gradient_groups'].items()},
                        net_benefit_U=statistics.fmean(s['net_benefit_U'] for s in row['scores']),vehicles=statistics.fmean(s['used_vehicles'] for s in row['scores'])))
            for path in sorted(parent.glob('train_panel_epoch*.json')):
                for row in load(path):
                    t=task(row['task']['case'],json.dumps(row['task']['condition'],sort_keys=True))
                    for routes,stored in zip(row['routes'],row['scores']):
                        actual=t.evaluate(routes,audit=True)
                        if not math.isclose(actual['net_benefit_U'],stored['net_benefit_U'],abs_tol=1e-7,rel_tol=0):raise ValueError('Fixed train panel differs')
                        summary['strict_routes_replayed']+=1
            proof=load(parent/'next_update_resume.json',{});acceptance=load(parent/'acceptance.json')
            checkpoints=[]
            import torch
            for name in ['interrupt_step1.pt','epoch2.pt','epoch20.pt','epoch50.pt','recovery.pt','timeout.pt','degenerate.pt']:
                path=parent/name
                if not path.exists():continue
                saved=torch.load(path,map_location='cpu',weights_only=False)
                if saved['method']!=method or json.dumps(saved['identity'],sort_keys=True)!=json.dumps(identity,sort_keys=True) or saved['cursor']>len(rows):raise ValueError('Checkpoint identity/cursor differs')
                if not all(k in saved for k in ['model','optimizer','rng','order']):raise ValueError('Model/Adam/RNG/order missing')
                checkpoints.append(dict(path=str(path),cursor=saved['cursor'],epochs=saved['cursor']/228,sha256=sha(path)))
            if proof and sha(parent/'interrupt_step1.pt')!=proof['checkpoint_sha256']:raise ValueError('Actual next-step proof checkpoint differs')
            summary['branches'].append(dict(method=method,revision=revision,starts=identity['starts'],backend='cuda',
                updates=len(rows),epochs=len(rows)/228,acceptance_passed=acceptance['passed'] if acceptance else None,
                next_update_exact=proof.get('passed',False),source=identity['source'],command=identity['command'],
                author_pin=identity['author_pin'],dependencies=identity['dependencies'],deadline_utc=identity['deadline_utc'],
                positive_gradient_updates=sum(r['diagnostic']['policy_grad_norm_before_clipping_and_weight_decay']>1e-10 for r in rows),
                status='SUPERSEDED_AFTER_VERIFIED_GPU_MASK' if revision=='r1' else 'FAILED' if (parent/'failure.json').exists() else '50_EPOCHS_TRAIN_ONLY' if (parent/'training50_complete.json').exists() else 'GATE_FAILED' if acceptance and not acceptance['passed'] else 'PARTIAL_TRAIN_ONLY',
                checkpoints=checkpoints,evidence=str(parent),failure=load(parent/'failure.json'),validation_allowed=False,convergence_claim=False))
            curves[method+'_'+revision]=points
    summary['mask_tests']={name:load(root/'outputs'/name) for name in ['gpu_mask_semantics_r2.json','gpu_mask_semantics_deterministic.json']}
    samples=[]
    for line in (root/'outputs_r2/resource_monitor.jsonl').read_text().splitlines():
        row=json.loads(line);samples.append(float(row['gpu'].split(', ')[1]))
    summary['gpu_utilization']=dict(samples=len(samples),mean=statistics.fmean(samples),peak=max(samples))
    save(out/'gpu_training_summary.json',summary);save(out/'curves.json',curves)
    print(json.dumps(dict(strict_routes_replayed=summary['strict_routes_replayed'],branches=len(summary['branches']),validation_used=False)))

def main():
    p=argparse.ArgumentParser();p.add_argument('--root',type=Path,required=True);a=p.parse_args()
    try:
        from experiment_scope import Scope,restricted_scope
    except ModuleNotFoundError:context=nullcontext()
    else:context=restricted_scope(Scope('comparison-gpu-v3-delivery',frozenset((0,'train',c) for c in fold_definition(0)['train'])))
    with context:audit(a.root)
if __name__=='__main__':main()
