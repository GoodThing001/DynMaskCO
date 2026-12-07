"""Train-only phase gate; exact optimizer/RNG/cursor resume on frozen originals."""
import argparse
import collections
import copy
import hashlib
import importlib.metadata as md
import json
import os
from pathlib import Path
import platform
import random
import sys
import time
import traceback

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from project_paths import configure_imports, WORKSPACE_ROOT as ROOT, EXTENSION_ROOT as EXT
configure_imports(('comparison_methods_v2','comparison_methods','static_profit'))

METHODS=['AttentionModel','POMO','CaDA','DeepACO','RouteFinder','CaR']
RECIPES={
 'AttentionModel':dict(optimizer='Adam',lr=1e-4,weight_decay=0.,source='options.py lr_model; baseline deviation explicitly retained'),
 'POMO':dict(optimizer='Adam',lr=1e-4,weight_decay=1e-6,source='NEW_py_ver/CVRP/POMO/train_n100.py'),
 'CaDA':dict(optimizer='Adam',lr=3e-4,weight_decay=1e-6,source='100/run.py; four distinct legal first customers'),
 'DeepACO':dict(optimizer='AdamW',lr=3e-4,weight_decay=.01,source='cvrp/train.ipynb; one sample group/update; native T=5 is inference only'),
 'RouteFinder':dict(optimizer='Adam',lr=3e-4,weight_decay=1e-6,source='configs/experiment/rfbase-100.yaml; four distinct starts'),
 'CaR':dict(optimizer='Adam',lr=1e-4,weight_decay=1e-6,source='train.py; native rm_n_insert plus disclosed train-only profit relocation teacher')}
SCHEMA='comparison-v2-exact-resume-6conditions'

def dump(path,value):
    path=Path(path);path.parent.mkdir(parents=True,exist_ok=True)
    temporary=path.with_name(path.name+'.writing')
    with temporary.open('w',encoding='utf-8') as f:
        json.dump(value,f,ensure_ascii=False,indent=2,allow_nan=False);f.write('\n');f.flush();os.fsync(f.fileno())
    os.replace(temporary,path)

def sha(path):return hashlib.sha256(Path(path).read_bytes()).hexdigest()
def source_identity():
    files=list(Path(__file__).parent.glob('*.py'))
    files += [EXT/'scripts/comparison_methods/construct_policies.py',EXT/'scripts/comparison_methods/frozen_construct.py']
    files += list((EXT/'scripts/static_profit').glob('*.py'))
    return {p.relative_to(ROOT).as_posix():sha(p) for p in sorted(files)}

def rng_state():
    import numpy as np
    import torch
    return dict(python=random.getstate(),numpy=np.random.get_state(),torch=torch.get_rng_state(),
        cuda=torch.cuda.get_rng_state_all() if torch.cuda.is_available() else None)

def restore_rng(r):
    import numpy as np
    import torch
    random.setstate(r['python']);np.random.set_state(r['numpy']);torch.set_rng_state(r['torch'])
    if r['cuda'] is not None:torch.cuda.set_rng_state_all(r['cuda'])

def optimizer_for(policy):
    import torch
    r=RECIPES[policy.method]
    return getattr(torch.optim,r['optimizer'])(policy.parameters(),lr=r['lr'],weight_decay=r['weight_decay'])

def checkpoint(path,policy,optimizer,cursor,order,identity):
    import torch
    value=dict(schema=SCHEMA,method=policy.method,model=policy.state_dict(),optimizer=optimizer.state_dict(),
        cursor=cursor,order=order,rng=rng_state(),identity=identity,
        exact_resume_compatible_with_v1=False,feature_schema='parent frozen features plus v2 CaDA mask/start/ACO bridge')
    path=Path(path);tmp=path.with_suffix('.writing')
    with tmp.open('wb') as f:torch.save(value,f);f.flush();os.fsync(f.fileno())
    os.replace(tmp,path)

def load_checkpoint(path,policy,optimizer,identity):
    import torch
    d=torch.load(path,map_location=policy.device,weights_only=False)
    if d.get('schema')!=SCHEMA:raise ValueError('v1/incompatible checkpoint is not an exact resume')
    for k in ['source','training_panel','recipe','seed','method']:
        if d['identity'][k]!=identity[k]:raise ValueError('Exact resume identity changed: '+k)
    policy.load_state_dict(d['model'],strict=True);optimizer.load_state_dict(d['optimizer']);restore_rng(d['rng'])
    return d['cursor'],d['order']

def gradient_groups(policy):
    """Before clipping/optimizer/weight decay, including every trainable tensor."""
    import torch
    groups={};details={}
    for name,p in policy.named_parameters():
        if not p.requires_grad:continue
        if name.startswith('business_embed'):group='business_features'
        elif name.startswith('dynamic_embed'):group='dynamic_features'
        elif 'kopt_decoder' in name:group='improvement_head.'+name.split('kopt_decoder.',1)[1].split('.')[0]
        elif 'prompt' in name:group='prompt'
        elif 'decoder' in name or 'project' in name:group='decoder'
        else:group='encoder_or_gnn'
        g=groups.setdefault(group,dict(tensors=0,none=0,zero=0,squared_norm=0.))
        g['tensors']+=1
        if p.grad is None:g['none']+=1;details[name]=None
        else:
            norm=float(torch.linalg.vector_norm(p.grad.detach()))
            if not torch.isfinite(p.grad).all():raise ValueError('Nonfinite policy gradient: '+name)
            g['zero']+=int(norm==0);g['squared_norm']+=norm*norm;details[name]=norm
    for g in groups.values():g['norm_before_weight_decay']=g.pop('squared_norm')**.5
    return groups,details

def one_update(policy,optimizer,item,*,detail=False):
    import numpy as np
    import torch
    from environment_v2 import rollout,task_for
    task=task_for(item['case'],item['condition']);start=time.perf_counter()
    policy.train();optimizer.zero_grad(set_to_none=True)
    routes,scores,ll,diagnostic=rollout(policy,task,starts=4,sample=True)
    rewards=torch.tensor([s['net_benefit_U'] for s in scores],dtype=torch.float32,device=policy.device)
    if policy.method=='AttentionModel':
        # Explicit identity: still SAME-policy greedy baseline, not the author's
        # frozen rollout snapshot/t-test update. No claim of restoring it.
        policy.eval()
        with torch.no_grad():_,base,_,_=rollout(policy,task,starts=1,sample=False,diagnostic=False)
        baseline=rewards.new_tensor(base[0]['net_benefit_U']);policy.train()
    else:baseline=rewards.mean()
    advantage=(rewards-baseline)/1000
    loss=-(advantage.detach()*ll).mean();improvement=None
    if policy.method=='CaR':
        teacher_routes=task.initial();teacher_base=task.evaluate(teacher_routes,audit=True)['net_benefit_U']
        ir,isc,ill=policy.improve(task,teacher_routes,teacher=True)
        delta=(isc['net_benefit_U']-teacher_base)/1000 if isc else 0.
        loss=loss-delta*ill.mean()
        improvement=dict(native_operator='author rm_n_insert; actual native transition',routes=ir,score=isc,
            teacher='best of 128 deterministic train-only full-profit relocations',reward_delta_U=delta*1000,
            native_second_action_stopped_ll_retained=True,diagnostic=policy.last_improvement_metadata)
    if not torch.isfinite(loss):raise ValueError('Nonfinite loss')
    loss.backward();groups,tensors=gradient_groups(policy)
    grad=float(torch.nn.utils.clip_grad_norm_(policy.parameters(),1.))
    optimizer.step()
    aco_paths=None
    if policy.method=='DeepACO':
        with torch.no_grad():aco_paths=policy.update_pheromone(routes,scores)
        # Training uses author one-sample policy-gradient recipe. This update
        # certifies bridge semantics; repeated native ACO iterations are inference.
    steps=diagnostic.pop('steps')
    decoder=[x['decoder'] for x in steps if x['decoder']]
    saturation=[x['tanh_saturation_fraction'] for x in decoder if x.get('tanh_saturation_fraction') is not None]
    diagnostic.update(legal_action_mean=float(np.mean([x['legal_action_mean'] for x in steps])),
        tanh_saturation_mean=float(np.mean(saturation)) if saturation else None,
        advantage_std=float(advantage.std(unbiased=False)),advantage_abs_mean=float(advantage.abs().mean()),
        baseline_identity='same_policy_greedy_NOT_author_frozen_rollout' if policy.method=='AttentionModel' else 'within_instance_four_start_mean',
        policy_grad_norm_before_clipping_and_weight_decay=grad,gradient_groups=groups,
        loss=float(loss.detach()),elapsed_s=time.perf_counter()-start,
        reward_tensor_precision='float32 policy gradient; float64 strict business audit retained',
        diagnostic_steps=steps if detail else None,gradient_each_tensor=tensors if detail else None)
    return dict(case=task.identity(),diagnostic=diagnostic,routes=routes,scores=scores,
        native_improvement=improvement,aco_complete_paths=aco_paths)

def exact_equal(a,b):
    import torch
    import numpy as np
    if type(a)!=type(b):return False
    if torch.is_tensor(a):return torch.equal(a,b)
    if isinstance(a,np.ndarray):return np.array_equal(a,b)
    if isinstance(a,dict):return a.keys()==b.keys() and all(exact_equal(a[k],b[k]) for k in a)
    if isinstance(a,(list,tuple)):return len(a)==len(b) and all(exact_equal(x,y) for x,y in zip(a,b))
    return a==b

def resume_next_update(path,policy,optimizer,item,identity):
    """Actual next update vs fresh-object disk restore, not just inference reload."""
    import torch
    from policy_v2 import Policy
    before=torch.load(path,map_location='cpu',weights_only=False)
    expected=one_update(policy,optimizer,item,detail=True)
    model_after=copy.deepcopy(policy.state_dict());adam_after=copy.deepcopy(optimizer.state_dict());rng_after=rng_state()
    fresh=Policy(policy.method,policy.device);new_optimizer=optimizer_for(fresh)
    cursor,order=load_checkpoint(path,fresh,new_optimizer,identity)
    if cursor!=before['cursor'] or order!=before['order']:raise ValueError('Restored cursor/order differs')
    actual=one_update(fresh,new_optimizer,item,detail=True)
    checks=dict(model_and_buffers_exact=exact_equal(model_after,fresh.state_dict()),
        adam_moments_and_steps_exact=exact_equal(adam_after,new_optimizer.state_dict()),
        rng_after_next_step_exact=exact_equal(rng_after,rng_state()),
        routes_exact=expected['routes']==actual['routes'],loss_exact=expected['diagnostic']['loss']==actual['diagnostic']['loss'],
        gradient_groups_exact=expected['diagnostic']['gradient_groups']==actual['diagnostic']['gradient_groups'])
    if not all(checks.values()):raise ValueError('Interrupted NEXT UPDATE mismatch: '+str(checks))
    report=dict(checks,checkpoint_sha256=sha(path),next_item=item,passed=True,
        checkpoint_cursor=cursor,order_sha256=hashlib.sha256(json.dumps(order).encode()).hexdigest(),
        comparison='disk checkpoint -> differently initialized fresh object -> identical next stochastic training update')
    return fresh,new_optimizer,actual,report

def acceptance(rows,resume):
    """Predeclared learning gate; feasibility alone never qualifies a model."""
    last=rows[-228:];multi=[r for r in last if r['diagnostic']['multi_choice_states']>0]
    meaningful=[r for r in last if r['diagnostic']['policy_grad_norm_before_clipping_and_weight_decay']>1e-10]
    zero=sum(r['diagnostic']['advantage_abs_mean']<=1e-10 for r in multi)/max(1,len(multi))
    actual=collections.Counter((r['case']['case'].lower(),json.dumps(r['case']['condition'],sort_keys=True)) for r in rows)
    coverage=len(actual)==228 and set(actual.values())=={2}
    reasons=[]
    if not coverage:reasons.append('incomplete_two_epoch_six_condition_coverage')
    if not resume.get('passed'):reasons.append('next_update_resume_not_exact')
    if len(meaningful)<12:reasons.append('less_than_5_percent_final_epoch_nonzero_policy_gradients')
    if zero>.90:reasons.append('over_90_percent_multichoice_batches_zero_advantage')
    if rows and rows[0]['method']=='CaR':
        names=set(k for r in last for k in r['diagnostic']['gradient_groups'] if k.startswith('improvement_head.'))
        inactive=[k for k in sorted(names) if not any(r['diagnostic']['gradient_groups'].get(k,{}).get('norm_before_weight_decay',0)>1e-10 for r in last)]
        if inactive:reasons.append('inactive_native_improvement_branches:'+','.join(inactive))
    return dict(passed=not reasons,reasons=reasons,complete_train_tasks=len(rows),coverage_228_each_twice=coverage,
        last_epoch_nonzero_gradient_batches=len(meaningful),last_epoch_zero_advantage_fraction=zero,
        strict_feasible_audits=sum(len(r['scores']) for r in rows),next_update_resume=resume,
        convergence_claim=False,validation_accessed=False,outer_test_enabled=False)

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--method',choices=METHODS,required=True);p.add_argument('--out',type=Path,required=True)
    p.add_argument('--phase',choices=['acceptance','train50'],required=True);p.add_argument('--cpu',type=int,required=True)
    p.add_argument('--resume',type=Path);p.add_argument('--seconds',type=float,default=14400)
    p.add_argument('--profile',choices=['all'],default='all');p.add_argument('--quality',choices=['all'],default='all')
    p.add_argument('--value-multiplier',type=float,choices=[1],default=1)
    a=p.parse_args()
    for k in ['OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','MKL_NUM_THREADS','NUMEXPR_NUM_THREADS']:os.environ[k]='1'
    os.environ.update(PYTHONDONTWRITEBYTECODE='1',JAX_PLATFORMS='cpu',CUDA_VISIBLE_DEVICES='')
    import psutil
    psutil.Process().cpu_affinity([a.cpu])
    import torch
    import numpy as np
    from policy_v2 import Policy
    from environment_v2 import training_panel,conditions
    from profit_core import verify_research_freeze
    torch.set_num_threads(1);torch.set_num_interop_threads(1);torch.use_deterministic_algorithms(True)
    random.seed(1000);np.random.seed(1000);torch.manual_seed(1000)
    a.out.mkdir(parents=True,exist_ok=False)
    panel=training_panel();order=[]
    for epoch in range(50):
        permutation=list(range(len(panel)));random.Random(1000+epoch).shuffle(permutation);order.extend(permutation)
    identity=dict(schema=SCHEMA,method=a.method,phase=a.phase,source=source_identity(),training_panel=panel,
        recipe=RECIPES[a.method],seed=1000,starts=4,fold=0,conditions=conditions(),nominal_value_only=True,
        epoch_tasks=228,command=[sys.executable,'-B',*sys.argv],backend='cpu',affinity=[a.cpu],
        python=platform.python_version(),torch=torch.__version__,cpu_gradient_only=True,formal_test_enabled=False,
        author_pin=next(x for x in json.loads((ROOT/'CC_Compare/configs/SOURCE_PINS.json').read_text()) if x['method']==a.method),
        freeze_before=verify_research_freeze(),gate_predeclared=dict(final_epoch_positive_grad_batches_minimum=12,
          maximum_multichoice_zero_advantage_fraction=.90,all_CaR_improvement_branches_must_receive_nonzero_gradient=True),
        no_convergence_claim=True,old_v1_checkpoint_exact_resume=False,
        AM_baseline='same-policy greedy explicitly retained; not author frozen rollout snapshot',
        strict_audit='every complete original 100-customer rollout, all hard constraints, independent continuous waiting oracle',
        hard_limit_s=min(14400,a.seconds),price_interface='task_for accepts current value_multiplier; training only 1; test disabled')
    identity['dependencies']={}
    for name in ['numpy','torch','tensordict','torch-geometric','rl4co','entmax']:
        try:identity['dependencies'][name]=md.version(name)
        except md.PackageNotFoundError:identity['dependencies'][name]=None
    dump(a.out/'identity.json',identity);dump(a.out/'order.json',order)
    rows=[];resume_report={};cursor=0;start=time.perf_counter()
    try:
        policy=Policy(a.method,torch.device('cpu'));optimizer=optimizer_for(policy)
        if a.resume:
            cursor,saved_order=load_checkpoint(a.resume,policy,optimizer,identity)
            if saved_order!=order:raise ValueError('Training shuffle order changed')
        if a.phase=='train50':
            if not a.resume or cursor!=456:raise ValueError('train50 requires passed two epoch checkpoint')
            accepted=json.loads((a.resume.parent/'acceptance.json').read_text())
            if not accepted['passed']:raise ValueError('Train-only gate failed')
            dump(a.out/'sealed_plan.json',dict(epoch20=4560,epoch50=11400,
                validation_checkpoint='epoch50.pt',seconds=identity['hard_limit_s'],train_only_fixed_panel=[x for x in panel if x['case']=='r101'],
                early_checkpoint_validation_forbidden=True,baseline_recipe=RECIPES[a.method],
                parent_checkpoint_sha256=sha(a.resume),source=identity['source'],created_before_training=True))
        target=456 if a.phase=='acceptance' else 11400
        with (a.out/'training.jsonl').open('x',encoding='utf-8',buffering=1) as history:
            while cursor<target:
                if time.perf_counter()-start>=identity['hard_limit_s']:
                    checkpoint(a.out/'timeout.pt',policy,optimizer,cursor,order,identity)
                    dump(a.out/'timeout.json',dict(cursor=cursor,completed_epochs=cursor/228,
                        elapsed_s=time.perf_counter()-start,status='INCOMPLETE_NO_VALIDATION',outer_test_enabled=False));return
                item=panel[order[cursor]];detailed=item['case']=='r101' or cursor in [0,1,227,455]
                if cursor==1 and a.phase=='acceptance':
                    policy,optimizer,row,resume_report=resume_next_update(a.out/'interrupt_step1.pt',policy,optimizer,item,identity)
                    dump(a.out/'next_update_resume.json',resume_report)
                else:row=one_update(policy,optimizer,item,detail=detailed)
                cursor+=1;row.update(method=a.method,update=cursor,epoch=(cursor-1)//228+1,elapsed_s=time.perf_counter()-start)
                history.write(json.dumps(row,ensure_ascii=False,allow_nan=False)+'\n');rows.append(row)
                if cursor==1:checkpoint(a.out/'interrupt_step1.pt',policy,optimizer,cursor,order,identity)
                if cursor%25==0:
                    checkpoint(a.out/'recovery.pt',policy,optimizer,cursor,order,identity)
                    dump(a.out/'progress.json',dict(update=cursor,epoch=cursor/228,elapsed_s=time.perf_counter()-start,
                        last_case=item,gradient=row['diagnostic']['policy_grad_norm_before_clipping_and_weight_decay']))
                if cursor%228==0:
                    checkpoint(a.out/('epoch'+str(cursor//228)+'.pt'),policy,optimizer,cursor,order,identity)
                    print(json.dumps(dict(method=a.method,epoch=cursor//228,elapsed_s=time.perf_counter()-start)),flush=True)
                    # Only fixed TRAIN panel is eligible for extended checkpoints.
                    if a.phase=='train50' and cursor in [4560,11400]:
                        from environment_v2 import rollout,task_for
                        fixed=[];policy.eval()
                        with torch.no_grad():
                            for x in panel:
                                if x['case']!='r101':continue
                                rs,sc,_,di=rollout(policy,task_for(x['case'],x['condition']),starts=4,sample=False)
                                fixed.append(dict(item=x,routes=rs,scores=sc,diagnostic=di))
                        dump(a.out/('train_panel_epoch'+str(cursor//228)+'.json'),fixed)
            if a.phase=='acceptance':
                outcome=acceptance(rows,resume_report);outcome['elapsed_s']=time.perf_counter()-start
                dump(a.out/'acceptance.json',outcome)
            else:
                # Same learning gate evaluated on two final full epochs.
                outcome=acceptance(rows[-456:],dict(passed=True,parent_checkpoint_resume_exact=True))
                outcome.update(complete_train_tasks=cursor,completed_epochs=50,
                    checkpoint_sha256=sha(a.out/'epoch50.pt'),elapsed_s=time.perf_counter()-start)
                dump(a.out/'training50_complete.json',outcome)
            dump(a.out/'freeze_after.json',verify_research_freeze())
    except Exception as e:
        dump(a.out/'failure.json',dict(error=type(e).__name__+': '+str(e),traceback=traceback.format_exc(),
            cursor=cursor,elapsed_s=time.perf_counter()-start,validation_accessed=False,outer_test_enabled=False))
        raise

if __name__=='__main__':main()
