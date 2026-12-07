"""Independent strict replay of new run09 routes and paired train summaries."""
import argparse
import collections
import functools
import json
import math
from pathlib import Path
import statistics as st
import sys
import time


def main():
    ap=argparse.ArgumentParser();ap.add_argument('--root',type=Path,required=True);a=ap.parse_args()
    sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
    from project_paths import configure_imports
    configure_imports(('comparison_methods_v2','comparison_methods','static_profit'))
    import torch
    torch.set_num_threads(1);torch.set_num_interop_threads(1)
    from profit_core import ProfitTask,fold_definition
    from train_v2 import dump,sha
    from validate_routefinder_run06_r2 import load_module
    access=load_module('run09_replay_scope',Path(__file__).with_name('current_validation_scope.py'))
    context=access.restricted_scope(access.Scope('run09-independent-train-replay',
        frozenset((0,'train',c) for c in fold_definition(0)['train']),frozenset(['infer'])))
    context.__enter__();counts=collections.Counter();began=time.monotonic()
    def read(path):return json.loads(path.read_text()) if path.exists() else None
    @functools.lru_cache(maxsize=228)
    def task(case,profile,q,value):
        access.require_case(case,0,'train');access.require_operation('infer')
        return ProfitTask(case,fold=0,role='train',profile=profile,minimum_quality=q,value_multiplier=value)
    def replay(routes,score,item,kind):
        c=item['condition'];actual=task(item['case'],c['profile'],c['minimum_quality'],c['value_multiplier']).evaluate(routes,audit=True)
        for key in ['net_benefit_U','equivalent_loss_cost_U','quality_loss_value_U','distance_km','refrigeration_cost_U','minimum_quality','used_vehicles']:
            if not math.isclose(actual[key],score[key],abs_tol=1e-7,rel_tol=0):raise ValueError((item,key,actual[key],score[key]))
        counts[kind]+=1
    result=dict(branches={},train_panels=[],condition_rows=[],new_validation=0,formal_test_enabled=False)
    for branch in ['A','B']:
        folder=a.root/'outputs'/branch
        records={n:read(folder/n) for n in ['identity.json','next_update_resume.json','output_semantics.json',
            'resource_accounting.json','complete.json','failure.json','timeout.json','epoch22_review.json','epoch23_review.json'] if (folder/n).exists()}
        histories=folder/'training.jsonl';rows=[]
        if histories.exists():
            with histories.open() as f:
                for line in f:
                    r=json.loads(line);rows.append(r)
                    for routes,score in zip(r['routes'],r['scores']):replay(routes,score,r['case'],'new_train')
        probe=read(folder/'restore_probe_routes.json')
        if probe:
            for routes,score in zip(probe['routes'],probe['scores']):replay(routes,score,probe['case'],'saved_discarded_probe')
        for epoch in [21,22,23]:
            groups=collections.defaultdict(list)
            for row in rows:
                if row['epoch']==epoch:groups[json.dumps(row['case']['condition'],sort_keys=True)].append(row)
            for key,rs in sorted(groups.items()):
                ds=[r['diagnostic'] for r in rs]
                result['condition_rows'].append(dict(branch=branch,epoch=epoch,condition=json.loads(key),tasks=len(rs),
                    active=sum(d['policy_grad_norm_before_clipping_and_weight_decay']>1e-10 for d in ds),
                    zero_advantage_fraction=st.fmean(d['advantage_abs_mean']<=1e-10 for d in ds),
                    native_active={g:sum(d['gradient_groups'].get(g,{}).get('norm_before_weight_decay',0)>1e-10 for d in ds) for g in ['encoder_or_gnn','decoder','prompt']},
                    profit_U=st.fmean(s['net_benefit_U'] for r in rs for s in r['scores']),
                    quality_loss_U=st.fmean(s['quality_loss_value_U'] for r in rs for s in r['scores']),
                    distance_cost_U=st.fmean(s['distance_km'] for r in rs for s in r['scores']),
                    cooling_U=st.fmean(s['refrigeration_cost_U'] for r in rs for s in r['scores']),
                    vehicles=st.fmean(s['used_vehicles'] for r in rs for s in r['scores']),
                    mean_gradient=st.fmean(d['policy_grad_norm_before_clipping_and_weight_decay'] for d in ds),
                    mean_advantage=st.fmean(d['advantage_abs_mean'] for d in ds),
                    mean_entropy_all_active=st.fmean(d['mean_entropy'] for d in ds)))
        for when in ['before','after']:
            panel=read(folder/('panel_'+when+'.json'))
            if not panel:continue
            groups=collections.defaultdict(list)
            if len(panel['records'])!=72:raise ValueError('Incomplete fixed panel')
            for r in panel['records']:
                replay(r['initial_routes'],r['initial_score'],r['item'],'new_panel_common_initial')
                for routes,score in zip(r['routes'],r['scores']):replay(routes,score,r['item'],'new_panel_model')
                groups[(r['item']['case'],json.dumps(r['item']['condition'],sort_keys=True))].append(r)
            if len(groups)!=24:raise ValueError('Wrong fixed case-condition panel')
            for (case,condition),rs in sorted(groups.items()):
                if sorted(r['seed'] for r in rs)!=[73001,73002,73003]:raise ValueError('Wrong panel seeds')
                row=dict(branch=branch,when=when,cursor=panel['cursor'],case=case,condition=json.loads(condition))
                for name,key in [('profit_U','net_benefit_U'),('quality_loss_U','quality_loss_value_U'),
                    ('distance_cost_U','distance_km'),('cooling_U','refrigeration_cost_U'),('vehicles','used_vehicles')]:
                    row[name]=st.fmean(st.fmean(s[key] for s in r['scores']) for r in rs)
                row['initial_U']=st.fmean(r['initial_score']['net_benefit_U'] for r in rs)
                row['model_minus_initial_U']=row['profit_U']-row['initial_U']
                for key in ['effective_multichoice_entropy','legal_depot_multichoice_entropy','legal_depot_probability','valid_log_probability_span','canonical_distinct_solutions']:
                    values=[r[key] for r in rs if r[key] is not None];row[key]=st.fmean(values) if values else None
                result['train_panels'].append(row)
        cps=[]
        for p in folder.glob('*.pt'):
            data=torch.load(p,map_location='cpu',weights_only=False)
            cps.append(dict(path=str(p),sha256=sha(p),cursor=data['cursor'],recipe=data['recipe'],optimizer_present=bool(data['optimizer']['state']),rng_present=bool(data['rng'])))
        result['branches'][branch]=dict(records=records,checkpoints=cps,new_updates=len(rows),
            started=read(a.root/(branch+'_started.json')),not_started=read(a.root/(branch+'_not_started.json')),
            exit=int((a.root/(branch+'.exit')).read_text()) if (a.root/(branch+'.exit')).exists() else None)
    adaptation=read(a.root/'adaptation_r2/real_cuda_update.json')
    if adaptation:
        for routes,score in zip(adaptation['routes'],adaptation['scores']):replay(routes,score,adaptation['case'],'discarded_cuda_adaptation')
    result['cuda_adaptation']=read(a.root/'adaptation_r2/acceptance.json')
    result.update(replay_counts=dict(counts),new_route_replays=sum(counts.values()),audit_elapsed_s=time.monotonic()-began)
    target=a.root/'delivery';target.mkdir(exist_ok=False);dump(target/'summary.json',result)
    print(json.dumps(dict(new_strict_replays=sum(counts.values()),validation=0)))
    context.__exit__(None,None,None)


if __name__=='__main__':main()
