"""Train / validate pinned author constructive networks on original frozen cases."""
import argparse
import hashlib
import importlib.metadata as md
import json
import math
import os
from pathlib import Path
import platform
import random
import shutil
import sys
import time
import traceback

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from project_paths import configure_imports, WORKSPACE_ROOT as ROOT
configure_imports(('comparison_methods','static_profit'))


def dump(path,x):
    path=Path(path);path.parent.mkdir(parents=True,exist_ok=True)
    path.write_text(json.dumps(x,ensure_ascii=False,indent=2,allow_nan=False)+'\n',encoding='utf-8')


def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def validate_receipt(args):
    """A receipt cannot authorize another checkpoint, backend, or configuration."""
    if not args.checkpoint or not args.budget_receipt:raise ValueError('checkpoint and reserved validation budget required')
    receipt=json.loads(args.budget_receipt.read_text(encoding='utf-8'))
    settings=receipt['settings']
    if (receipt['method']!=args.method or receipt['fold']!=args.fold or not 1<=receipt['total']<=12
        or settings['checkpoint_sha256']!=sha(args.checkpoint) or settings['seconds']!=args.seconds
        or settings['starts']!=args.starts or settings['seed']!=args.seed or settings['backend']!=args.device):
        raise ValueError('budget receipt does not match actual validation configuration')
    for name,digest in settings['source'].items():
        if sha(Path(__file__).parent/name)!=digest:raise ValueError('changed adapter requires a new budget identity')
    return receipt


def rollout(policy,task,*,starts,sample,deadline=math.inf,forced=True,encode=True):
    import torch
    import numpy as np
    from frozen_construct import ConstructState
    from profit_search import BudgetExpired
    if encode:policy.encode(task)
    states=[ConstructState(task) for _ in range(starts)]
    logs=[];paths=[]
    for step in range(201):
        if all(s.done for s in states):break
        if time.perf_counter()>=deadline:raise BudgetExpired()
        masks=np.stack([s.allowed(deadline) if not s.done else np.arange(101)==0 for s in states])
        lp=policy.log_probs(states,masks)
        if not torch.isfinite(lp[torch.as_tensor(masks,device=policy.device)]).all():
            raise ValueError('nonfinite probability for allowed action')
        dist=torch.distributions.Categorical(logits=lp)
        selected=dist.sample() if sample else lp.argmax(-1)
        if policy.method=='POMO' and step==0 and forced:
            legal=np.flatnonzero(masks[0]);legal=legal[legal>0]
            selected=torch.tensor([int(legal[k%len(legal)]) for k in range(starts)],device=policy.device)
        chosen=lp.gather(1,selected[:,None]).squeeze(1)
        active=torch.tensor([not s.done for s in states],device=policy.device)
        if policy.method=='POMO' and step==0 and forced:chosen=chosen*0
        logs.append(torch.where(active,chosen,torch.zeros_like(chosen)))
        actions=selected.detach().cpu().tolist();paths.append(actions)
        for s,i in zip(states,actions):
            if not s.done:s.step(i)
    else:raise ValueError('nonterminating construction')
    routes=[s.solution() for s in states]
    scores=[task.evaluate(r,audit=True) for r in routes]
    return routes,scores,torch.stack(logs).sum(0),paths


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('action',choices=['train','validation'])
    p.add_argument('--method',choices=['AttentionModel','POMO','CaDA','DeepACO','RouteFinder','CaR'],required=True)
    p.add_argument('--out',type=Path,required=True);p.add_argument('--checkpoint',type=Path)
    p.add_argument('--device',choices=['cpu','cuda'],required=True)
    p.add_argument('--cpu',type=int,required=True);p.add_argument('--steps',type=int,default=32)
    p.add_argument('--starts',type=int,default=4);p.add_argument('--seconds',type=float,default=60)
    p.add_argument('--fold',type=int,choices=[0],required=True);p.add_argument('--seed',type=int,choices=[1000],required=True)
    p.add_argument('--budget-receipt',type=Path)
    a=p.parse_args()
    for k in ['OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','MKL_NUM_THREADS']:os.environ[k]='1'
    os.environ['PYTHONDONTWRITEBYTECODE']='1'
    os.environ['JAX_PLATFORMS']='cpu'
    if a.device=='cpu':os.environ['CUDA_VISIBLE_DEVICES']=''
    elif 'CUDA_VISIBLE_DEVICES' not in os.environ:raise ValueError('explicit CUDA_VISIBLE_DEVICES required')
    import psutil
    psutil.Process().cpu_affinity([a.cpu])
    import numpy as np
    from profit_core import ProfitTask,fold_definition,verify_research_freeze
    a.out.mkdir(parents=True,exist_ok=False)
    identity=dict(method=a.method,action=a.action,fold=0,seed=1000,role=a.action,arguments=vars(a).copy(),
        python=platform.python_version(),python_executable=sys.executable,command=[sys.executable,'-B',*sys.argv],affinity=psutil.Process().cpu_affinity(),
        train_cases=fold_definition(0)['train'],validation_cases=fold_definition(0)['validation'],
        source_pin=next(x for x in json.loads((ROOT/'CC_Compare/configs/SOURCE_PINS.json').read_text()) if x['method']==a.method),
        adapter_sha256={p.name:sha(p) for p in Path(__file__).parent.glob('*.py')},
        freeze=verify_research_freeze(),outer_test_enabled=False,formal_experiment=False,
        initialization='from_scratch; not original-CVRP pretrained weights',
        objective='frozen net benefit U; whole-prefix dispatch/quality/return oracle',
        method_scope='development cold-chain adaptation; no claim of original-paper byte-for-byte replication')
    identity['arguments']={k:str(v) if isinstance(v,Path) else v for k,v in identity['arguments'].items()}
    dump(a.out/'identity.json',identity)
    snapshot=a.out/'source_at_run';snapshot.mkdir()
    for source in Path(__file__).parent.glob('*.py'):
        shutil.copyfile(source,snapshot/source.name)
    try:
        import torch
        from construct_policies import Policy
        if a.device=='cuda' and not torch.cuda.is_available():raise RuntimeError('CUDA requested but unavailable; no CPU fallback')
        torch.set_num_threads(1);torch.set_num_interop_threads(1)
        random.seed(1000);np.random.seed(1000);torch.manual_seed(1000)
        device=torch.device(a.device)
        start=time.perf_counter();policy=Policy(a.method,device)
        sync=lambda:torch.cuda.synchronize() if a.device=='cuda' else None
        versions={}
        for pkg in ['torch','numpy','torch-geometric','rl4co','tensordict','entmax']:
            try:versions[pkg]=md.version(pkg)
            except md.PackageNotFoundError:versions[pkg]=None
        identity.update(versions=versions,parameters=sum(t.numel() for t in policy.parameters()),
            model_loading_s=time.perf_counter()-start,device=str(device))
        dump(a.out/'identity.json',identity)
        if a.action=='train':
            if a.steps<2 or a.starts<2:raise ValueError('actual multi-sample gradient training required')
            optimizer=torch.optim.Adam(policy.parameters(),lr=1e-4,weight_decay=1e-6)
            history=[];cases=fold_definition(0)['train'];before={k:v.detach().clone() for k,v in policy.state_dict().items()}
            training_start=time.perf_counter()
            for step in range(a.steps):
                task=ProfitTask(cases[step%len(cases)],fold=0,role='train')
                policy.train();optimizer.zero_grad(set_to_none=True)
                routes,scores,ll,paths=rollout(policy,task,starts=a.starts,sample=True)
                rewards=torch.tensor([s['net_benefit_U'] for s in scores],dtype=torch.float32,device=device)
                if a.method=='AttentionModel':
                    # Greedy rollout baseline on the SAME original training case.
                    policy.eval()
                    with torch.no_grad():_,base,_,_=rollout(policy,task,starts=1,sample=False)
                    baseline=rewards.new_tensor(base[0]['net_benefit_U'])
                    policy.train()
                else:baseline=rewards.mean()
                loss=-(((rewards-baseline)/1000).detach()*ll).mean()
                improvement=None
                if a.method=='CaR':
                    teacher_routes=task.initial()
                    teacher_base=task.evaluate(teacher_routes,audit=True)['net_benefit_U']
                    ir,isc,ill=policy.improve(task,teacher_routes,teacher=True)
                    delta=(isc['net_benefit_U']-teacher_base)/1000 if isc else 0.
                    loss=loss-delta*ill.mean()
                    improvement=dict(native_operator='author_rm_n_insert',feasible=isc is not None,reward_delta_U=delta*1000,
                        diagnostic=policy.last_improvement_metadata,training_teacher='best of 128 seeded whole-profit relocations of train-only online witness')
                if not torch.isfinite(loss):raise ValueError('nonfinite gradient loss')
                loss.backward();grad=float(torch.nn.utils.clip_grad_norm_(policy.parameters(),1.0))
                optimizer.step();sync()
                row=dict(step=step+1,case=task.ins['name'],role='train',loss=float(loss.detach()),
                    grad_norm=grad,best_net_benefit_U=max(s['net_benefit_U'] for s in scores),
                    baseline='greedy_rollout' if a.method=='AttentionModel' else 'within_instance_multistart_mean',
                    elapsed_s=time.perf_counter()-training_start,native_improvement=improvement)
                history.append(row);dump(a.out/'training_history.json',history)
                print(json.dumps(row),flush=True)
            changed=[k for k,v in policy.state_dict().items() if not torch.equal(before[k],v)]
            if not changed:raise ValueError('no parameter update')
            policy.eval();task=ProfitTask(cases[0],fold=0,role='train')
            with torch.no_grad():expected=policy.encode(task).detach().clone()
            checkpoint=a.out/'checkpoint.pt'
            torch.save(dict(model=policy.state_dict(),optimizer=optimizer.state_dict(),step=a.steps,
                method=a.method,fold=0,seed=1000,train_cases=cases,identity=identity),checkpoint)
            restored=torch.load(checkpoint,map_location=device,weights_only=False)
            policy.load_state_dict(restored['model'],strict=True);optimizer.load_state_dict(restored['optimizer'])
            with torch.no_grad():
                actual=policy.encode(task).detach()
                if not torch.equal(expected,actual):raise ValueError('checkpoint reload mismatch')
                routes,scores,_,_=rollout(policy,task,starts=a.starts,sample=False)
            dump(a.out/'training_complete.json',dict(status='TRAINED_RELOADED_TRAIN_INFERENCE_AUDITED',
                steps=a.steps,changed_parameter_tensors=changed,parameters=identity['parameters'],
                checkpoint_sha256=sha(checkpoint),optimizer_restored=True,encoded_tensor_exact_match=True,
                elapsed_s=time.perf_counter()-training_start,routes=routes,scores=scores,train_case=task.identity(),
                freeze_after=verify_research_freeze(),validation_used=False))
        else:
            from timed_search import SearchClock
            from profit_search import BudgetExpired
            receipt=validate_receipt(a)
            data=torch.load(a.checkpoint,map_location=device,weights_only=False)
            if data['method']!=a.method or data['fold']!=0 or data['train_cases']!=fold_definition(0)['train']:raise ValueError('checkpoint/split identity mismatch')
            if data['step']<2:raise ValueError('untrained checkpoint')
            policy.load_state_dict(data['model'],strict=True);policy.eval()
            # All imports/loading/warmup run only on TRAIN data; fresh validation task/cache.
            warm=time.perf_counter()
            with torch.no_grad():rollout(policy,ProfitTask(fold_definition(0)['train'][0],fold=0,role='train'),starts=a.starts,sample=False)
            sync();warmup=time.perf_counter()-warm
            for case in fold_definition(0)['validation']:
                task=ProfitTask(case,fold=0,role='validation');clock=SearchClock(task,a.seconds,sync=sync)
                completed=0;candidate_records=[];policy_best=None
                try:
                    clock.initialize()
                    with torch.no_grad():
                        while clock.elapsed()<a.seconds:
                            rs,sc,_,paths=rollout(policy,task,starts=a.starts,sample=completed>0,deadline=clock.deadline,
                                encode=completed==0 or a.method!='DeepACO')
                            sync()
                            for routes,score in zip(rs,sc):
                                accepted=clock.offer(routes,completed+1)
                                candidate_records.append(dict(net_benefit_U=score['net_benefit_U'],accepted=accepted,elapsed_s=clock.elapsed()))
                                if clock.elapsed()<=a.seconds and (policy_best is None or score['net_benefit_U']>policy_best['score']['net_benefit_U']):
                                    policy_best=dict(routes=routes,score=score,elapsed_s=clock.elapsed())
                            if a.method=='CaR':
                                for routes in rs:
                                    if clock.elapsed()>=a.seconds:raise BudgetExpired()
                                    ir,isc,_=policy.improve(task,routes)
                                    candidate_records.append(dict(native_improvement=True,feasible=isc is not None,
                                        diagnostic=policy.last_improvement_metadata,elapsed_s=clock.elapsed()))
                                    if ir is not None:
                                        clock.offer(ir,completed+1)
                                        if clock.elapsed()<=a.seconds and (policy_best is None or isc['net_benefit_U']>policy_best['score']['net_benefit_U']):
                                            policy_best=dict(routes=ir,score=isc,elapsed_s=clock.elapsed())
                            if a.method=='DeepACO':
                                seq=torch.tensor(paths,device=device)
                                costs=torch.tensor([s['equivalent_loss_cost_U'] for s in sc],device=device)
                                policy.aco.update_pheronome(seq,costs)
                            completed+=1
                except BudgetExpired:pass
                except Exception as e:clock.failure=type(e).__name__+': '+str(e)
                sync()
                result=clock.finish(a.method,completed,task=task.identity(),checkpoint_sha256=sha(a.checkpoint),
                    warmup_train_only_s=warmup,candidates=candidate_records,source_pin=identity['source_pin'],
                    cpu_affinity=[a.cpu],device=str(device),eligible_primary_result=bool(clock.events) and not clock.failure)
                result['policy_best']=policy_best
                result['selected_origin']='COMMON_ONLINE_INITIALIZER' if clock.events and clock.events[-1]['iteration']==0 else 'TRAINED_POLICY'
                if result['routes']:
                    sched=[task.route(tuple(r)) for r in result['routes']]
                    result['schedule']=[dict(route=list(r.route),departure=r.departure,returned=r.returned,stops=r.stops) for r in sched]
                    result['final']['waiting_min']=sum(s['wait'] for r in sched for s in r.stops)
                dump(a.out/(case+'.json'),result)
                print(json.dumps(dict(case=case,status=result['status'],iterations=completed,final=result['final'])),flush=True)
            dump(a.out/'validation_complete.json',dict(cases=fold_definition(0)['validation'],freeze=verify_research_freeze(),test_enabled=False))
    except Exception as e:
        dump(a.out/'failure.json',dict(error=type(e).__name__+': '+str(e),traceback=traceback.format_exc(),
            role=a.action,validation_output_exists=any(a.out.glob('c20*.json'))))
        raise

if __name__=='__main__':main()
