"""Replay original train/validation routes and summarize the complete v2 record."""
import argparse
import collections
import hashlib
import json
import math
from pathlib import Path
import statistics
import sys
from functools import lru_cache
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
from project_paths import configure_imports,WORKSPACE_ROOT as ROOT
configure_imports(('comparison_methods_v2','comparison_methods','static_profit'))
from profit_core import ProfitTask,verify_research_freeze
from budget_ledger import counts,read,DEFAULT_LEDGER

METHODS=['AttentionModel','POMO','CaDA','DeepACO','RouteFinder','CaR']
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def load(p,default=None):return json.loads(p.read_text(encoding='utf-8')) if p.exists() else default
def mean(xs):
    xs=[x for x in xs if x is not None]
    return statistics.fmean(xs) if xs else None
def write(p,d):
    p.parent.mkdir(parents=True,exist_ok=True)
    with p.open('x',encoding='utf-8') as f:json.dump(d,f,ensure_ascii=False,indent=2,allow_nan=False)

@lru_cache(maxsize=228)
def task(case,profile,minimum,value,role):
    return ProfitTask(case,fold=0,role=role,profile=profile,minimum_quality=minimum,value_multiplier=value)

def replay(routes,score,identity):
    c=identity['condition'];t=task(identity['case'],c['profile'],c['minimum_quality'],c['value_multiplier'],identity['role'])
    if t.ins['sha256']!=identity['source_sha256'] or t.ins['geometry_sha256']!=identity['geometry_sha256']:raise ValueError('Original data identity differs')
    actual=t.evaluate(routes,audit=True)
    for k in ['net_benefit_U','equivalent_loss_cost_U','quality_loss_value_U','distance_km','refrigeration_cost_U','minimum_quality','used_vehicles']:
        if not math.isclose(actual[k],score[k],rel_tol=0,abs_tol=1e-7):raise ValueError('Strict replay differs: '+k)
    return actual

def main():
    p=argparse.ArgumentParser();p.add_argument('--outputs',type=Path,required=True);p.add_argument('--out',type=Path,required=True)
    p.add_argument('--ledger',type=Path,default=DEFAULT_LEDGER);p.add_argument('--skip-replay',action='store_true')
    a=p.parse_args();summary=dict(methods=[],condition_rows=[],validation=[],failures=[],budget=[],
        test_enabled=False,convergence_claim=False,freeze=verify_research_freeze(),route_replay_enabled=not a.skip_replay)
    total_replays=0;curves={}
    for method in METHODS:
        parent=a.outputs/method
        accepted=parent/('acceptance_adamw_v2a' if method=='CaDA' else 'acceptance')
        acceptance=load(accepted/'train_acceptance_review.json') or load(accepted/'acceptance.json',{});identity=load(accepted/'identity.json',{})
        by_phase={};all_rows=[]
        for phase in ['acceptance','train50']:
            history=(accepted if phase=='acceptance' else parent/phase)/'training.jsonl'
            if not history.exists():continue
            rows=[];groups=collections.defaultdict(list)
            for i,line in enumerate(history.read_text(encoding='utf-8').splitlines()):
                try:r=json.loads(line)
                except json.JSONDecodeError:
                    summary['failures'].append(dict(method=method,type='truncated_training_record',reason='Incomplete line '+str(i+1),evidence=str(history)));continue
                if r['case']['role']!='train':raise ValueError('Non-train case in training history')
                if not a.skip_replay:
                    for routes,score in zip(r['routes'],r['scores']):replay(routes,score,r['case']);total_replays+=1
                    ir=r.get('native_improvement')
                    if ir and ir['score'] is not None:replay(ir['routes'],ir['score'],r['case']);total_replays+=1
                rows.append(r)
                c=r['case']['condition'];groups[(r['epoch'],c['profile'],c['minimum_quality'],c['value_multiplier'])].append(r)
            by_phase[phase]=rows;all_rows+=rows
            for (epoch,profile,minimum,value),rs in sorted(groups.items()):
                di=[r['diagnostic'] for r in rs];sc=[s for r in rs for s in r['scores']]
                summary['condition_rows'].append(dict(method=method,phase=phase,epoch=epoch,profile=profile,
                    minimum_quality=minimum,value_multiplier=value,tasks=len(rs),cases=len({r['case']['case'] for r in rs}),
                    audits=len(sc),nonzero_gradients=sum(d['policy_grad_norm_before_clipping_and_weight_decay']>1e-10 for d in di),
                    mean_net_benefit_U=mean([s['net_benefit_U'] for s in sc]),reward_std=mean([d['reward_std'] for d in di]),
                    advantage_std=mean([d['advantage_std'] for d in di]),mean_entropy=mean([d['mean_entropy'] for d in di]),
                    legal_action_mean=mean([d['legal_action_mean'] for d in di]),depot_probability=mean([d['mean_depot_probability'] for d in di]),
                    tanh_saturation=mean([d['tanh_saturation_mean'] for d in di]),mean_vehicles=mean([s['used_vehicles'] for s in sc]),
                    distinct_route_sets=mean([len({tuple(sorted(tuple(route) for route in solution)) for solution in r['routes']}) for r in rs]),evidence=str(history)))
        latest=all_rows[-1] if all_rows else None;final_epoch=(latest['epoch'] if latest else 0)
        last=[r for r in all_rows if r['epoch']==final_epoch];di=[r['diagnostic'] for r in last]
        metadata=load(parent/'train50/training50_review.json') or load(parent/'train50/training50_complete.json',{});timeout=load(parent/'train50/timeout.json')
        budget_stop=load(parent/'train50/gpu_pilot_budget_stop.json')
        degenerate=load(parent/'train50/degeneration_stop.json')
        failure=load(parent/'train50/failure.json') or load(accepted/'failure.json')
        for panel_path in sorted((parent/'train50').glob('train_panel_epoch*.json')):
            for row in load(panel_path):
                c=row['item']['condition'];panel_task=task(row['item']['case'],c['profile'],c['minimum_quality'],c['value_multiplier'],'train')
                if not a.skip_replay:
                    for routes,score in zip(row['routes'],row['scores']):replay(routes,score,panel_task.identity());total_replays+=1
        diagnosis=load(parent/'two_epoch_final_train_diagnostic.json',{})
        if not a.skip_replay:
            for row in diagnosis.get('records',[]):
                for routes,score in zip(row['routes'],row['scores']):replay(routes,score,row['task']);total_replays+=1
        validation=[]
        for path in sorted((parent/'validation50').glob('c20*.json')):
            x=load(path);t=x['task'];feasible=False
            if x.get('routes') and x.get('final'):
                if not a.skip_replay:replay(x['routes'],x['final'],t);total_replays+=1
                feasible=True
            for event in x.get('history',[]):
                if not a.skip_replay:replay(event['routes'],event['score'],t);total_replays+=1
            model=x.get('policy_best')
            if model and not a.skip_replay:replay(model['routes'],model['score'],t);total_replays+=1
            at=lambda second:((x['anytime'].get(str(second),{}).get('incumbent') or {}).get('score') or {}).get('net_benefit_U')
            in_budget=bool(x.get('selected_incumbent_in_budget'))
            row=dict(method=method,case=t['case'],status=x['status'],feasible=feasible,in_budget=in_budget,
                selected_U=(x.get('final') or {}).get('net_benefit_U') if in_budget else None,model_U=(model or {}).get('score',{}).get('net_benefit_U'),
                initial_U=(x.get('initial') or {}).get('net_benefit_U'),origin=x['selected_origin'] if in_budget else x.get('fallback_label'),elapsed_s=x['elapsed_s'],
                at1=at(1),at10=at(10),at60=at(60),vehicles=(x.get('final') or {}).get('used_vehicles'),
                equivalent_loss_cost_U=(x.get('final') or {}).get('equivalent_loss_cost_U') if in_budget else None,
                checkpoint_sha256=x['checkpoint_sha256'],evidence=str(path),configuration_id=x['configuration_id'],failure=x.get('failure') or (None if in_budget else 'NO_IN_BUDGET_INCUMBENT'))
            validation.append(row);summary['validation'].append(row)
        checkpoints=[parent/'train50'/n for n in ['epoch50.pt','timeout.pt','degenerate.pt','gpu_pilot_budget_checkpoint.pt','recovery.pt','epoch20.pt']]
        checkpoints += [accepted/'epoch2.pt',accepted/'recovery.pt']
        cp=next((x for x in checkpoints if x.exists()),None)
        saved_checkpoints=[]
        for saved in [accepted/'epoch2.pt',parent/'train50/epoch20.pt',parent/'train50/epoch50.pt',cp]:
            if saved is None or not saved.exists() or any(x['path']==str(saved) for x in saved_checkpoints):continue
            import torch
            stored=torch.load(saved,map_location='cpu',weights_only=False)
            saved_checkpoints.append(dict(path=str(saved),sha256=sha(saved),cursor=stored['cursor'],epochs=stored['cursor']/228,
                schema=stored['schema'],recipe=stored['identity']['recipe'],source=stored['identity']['source'],
                model_and_Adam_present=all(k in stored for k in ['model','optimizer','rng','order'])))
        resume=load(accepted/'next_update_resume.json',{})
        status=('完成一次新验证' if len(validation)==4 else '50轮诊断未通过' if metadata and not metadata.get('passed') else
            '50轮完成待预约验证' if metadata.get('passed') else '运行失败' if failure else '训练退化停止' if degenerate else
            '含GPU探测预算限时停止' if budget_stop else '时限内未完成50轮' if timeout or (parent/'train50.exit').exists() else
            '训练门槛未通过' if acceptance and not acceptance['passed'] else '等待后续训练')
        if failure:summary['failures'].append(dict(method=method,type='runtime_failure',reason=failure['error'],evidence=str(parent)))
        if timeout:summary['failures'].append(dict(method=method,type='training_time_limit',reason='50 epochs incomplete; no early validation substitution',evidence=str(parent/'train50/timeout.json')))
        if budget_stop:summary['failures'].append(dict(method=method,type='training_time_limit_including_cuda_pilots',reason='Conservatively deducted 120 seconds for the two hardware pilots; retained last exact recovery checkpoint; no early validation',evidence=str(parent/'train50/gpu_pilot_budget_stop.json')))
        if degenerate:summary['failures'].append(dict(method=method,type='sustained_train_degeneration',reason=str(degenerate),evidence=str(parent/'train50/degeneration_stop.json')))
        if acceptance and not acceptance.get('passed'):
            for reason in acceptance['reasons']:summary['failures'].append(dict(method=method,type='train_acceptance',reason=reason,evidence=str(accepted/'train_acceptance_review.json')))
        correction=load(parent/'optimizer_correction_stop.json')
        if correction:
            summary['failures'].append(dict(method=method,type='optimizer_correction',reason=correction['reason'],evidence=str(parent/'optimizer_correction_stop.json')))
            old_history=parent/'acceptance/training.jsonl';old_count=0
            if old_history.exists():
                for line in old_history.read_text(encoding='utf-8').splitlines():
                    try:r=json.loads(line)
                    except json.JSONDecodeError:continue
                    old_count+=1
                    if not a.skip_replay:
                        for route,score in zip(r['routes'],r['scores']):replay(route,score,r['case']);total_replays+=1
            correction['completed_old_Adam_updates']=old_count
        zero=mean([int(d['advantage_abs_mean']<=1e-10) for d in di if d['multi_choice_states']>0])
        summary['methods'].append(dict(method=method,acceptance_tasks=len(by_phase.get('acceptance',[])),
            acceptance_passed=acceptance.get('passed',False),resume_exact=resume.get('passed',False),
            nonzero_gradient_batches=sum(d['policy_grad_norm_before_clipping_and_weight_decay']>1e-10 for d in di),
            zero_advantage_fraction=zero,mean_entropy=mean([d['mean_entropy'] for d in di]),reward_std=mean([d['reward_std'] for d in di]),
            advantage_std=mean([d['advantage_std'] for d in di]),mean_vehicles=mean([s['used_vehicles'] for r in last for s in r['scores']]),
            completed_epochs=(latest['update']/228 if latest else 0),completed_updates=(latest['update'] if latest else 0),
            training_elapsed_s=acceptance.get('elapsed_s',0)+(latest['elapsed_s'] if 'train50' in by_phase and latest else 0)+(correction['elapsed_s'] if correction else 0),status=status,
            checkpoint=str(cp) if cp else None,checkpoint_sha256=sha(cp) if cp else None,
            saved_checkpoints=saved_checkpoints,
            commit=identity.get('author_pin',{}).get('commit','n.a.'),dependencies=identity.get('dependencies',{}),
            command=identity.get('command',[]),evidence=str(parent),
            notes=('同策略greedy baseline，未恢复作者冻结参照。' if method=='AttentionModel' else 'AdamW v2a；原Adam短试验保留，未充作续训。' if method=='CaDA' else
                '原第二动作stopped语义保留；完整分支梯度已披露。' if method=='CaR' else '严格原实例审计；完成训练不等于收敛。')))
        curves[method]=[dict(update=r['update'],epoch=r['epoch'],phase='acceptance' if r['update']<=456 else 'train50',
            gradient=r['diagnostic']['policy_grad_norm_before_clipping_and_weight_decay'],entropy=r['diagnostic']['mean_entropy'],
            reward_std=r['diagnostic']['reward_std'],advantage_std=r['diagnostic']['advantage_std'],
            advantage_abs_U=r['diagnostic']['advantage_abs_mean']*1000,
            depot_probability=r['diagnostic']['mean_depot_probability'],saturation=r['diagnostic']['tanh_saturation_mean'],
            gradient_groups={k:v['norm_before_weight_decay'] for k,v in r['diagnostic']['gradient_groups'].items()},
            net_benefit_U=mean([s['net_benefit_U'] for s in r['scores']]),vehicles=mean([s['used_vehicles'] for s in r['scores']])) for r in all_rows]
    ledger=read(a.ledger)
    for name,value in counts(ledger).items():
        method,fold=name.rsplit('|',1)
        if int(fold)!=0:continue
        summary['budget'].append(dict(method=method,fold=int(fold),**value,evidence=str(a.ledger)))
    summary['strict_routes_replayed']=total_replays
    summary['parent_delivery_sha256']=sha(ROOT/'CC_Compare/results/ten_methods_20261021/run01/DELIVERY_SHA256.json')
    summary['failures']+=load(ROOT/'CC_Compare/results/ten_methods_20261021/run02/execution_failures.json',[])
    write(a.out/'stage2_summary.json',summary);write(a.out/'curves.json',curves)
    print(json.dumps(dict(methods=[dict(method=x['method'],updates=x['completed_updates'],status=x['status']) for x in summary['methods']],strict_routes_replayed=total_replays,new_validation_rows=len(summary['validation']))))

if __name__=='__main__':main()
