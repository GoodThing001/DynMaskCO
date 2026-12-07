"""Preregistered train-only RouteFinder A/B continuation from cursor4685."""
import argparse
import collections
import copy
import datetime as dt
import json
from pathlib import Path
import random
import signal
import sys
import time
import traceback

BASE_RECIPE='encoding_unit_rms'
NEW_RECIPE='encoding_unit_rms_plus_legal_logit_rms'
PARENT_SHA='087c33e9af7f177721f48dbe5539a633d0b80e0ceeb84ff94a32cae38b57aebf'
CASES=['r101','r201','rc101','rc201']
SEEDS=[73001,73002,73003]


def legal_logit_rms(raw,valid):
    import torch
    valid=valid & torch.isfinite(raw)
    count=valid.sum(-1,keepdim=True)
    if not (count>0).all():raise ValueError('No legal finite decoder output')
    finite=raw.masked_fill(~valid,0.)
    centered=(finite-finite.sum(-1,keepdim=True)/count).masked_fill(~valid,0.)
    rms=torch.linalg.vector_norm(centered,dim=-1,keepdim=True)/count.sqrt()
    scaled=centered/(rms+1e-8)
    # A single legal action has an exact constant distribution and zero gradient.
    scaled=torch.where(count>1,scaled,torch.zeros_like(scaled))
    return scaled.masked_fill(~valid,-torch.inf)


def install_policy(rt):
    import torch
    original=rt.policy_class
    class PairedPolicy(original()):
        def encode(self,task):
            variant=self.variant
            self.variant=BASE_RECIPE
            try:return super().encode(task)
            finally:self.variant=variant

        def log_probs(self,states,allowed):
            if self.variant==BASE_RECIPE:return super().log_probs(states,allowed)
            from tensordict import TensorDict
            count=len(states)
            previous=torch.tensor([s.previous for s in states],device=self.device)
            dynamic=torch.tensor([s.dynamics() for s in states],dtype=torch.float32,device=self.device)
            mask=torch.as_tensor(allowed,dtype=torch.bool,device=self.device)
            td=self.td.expand(count).clone()
            td.update(dict(current_node=previous,used_capacity_linehaul=dynamic[:,0:1],
                used_capacity_backhaul=torch.zeros(count,1,device=self.device),current_time=dynamic[:,1:2],
                current_route_length=dynamic[:,2:3],action_mask=mask))
            raw,valid=self.net.decoder(td,self.fixed,num_starts=count)
            if not torch.equal(valid,mask):raise ValueError('Native action mask changed')
            logits=legal_logit_rms(raw,valid)
            self.last_decoder_diagnostic=dict(raw_abs_mean=float(raw.detach()[valid].abs().mean()),
                tanh_clipping=0,tanh_saturation_fraction=None,numerical_recipe=self.variant,
                output_normalization='legal center / (centered RMS + 1e-8)',autograd_retained=True)
            return logits.log_softmax(-1)
    rt.policy_class=lambda:PairedPolicy


def semantic_checks():
    import torch
    raw=torch.tensor([[2.,5.,-torch.inf,9.],[4.,-torch.inf,-torch.inf,-torch.inf]],requires_grad=True)
    valid=torch.tensor([[True,True,False,True],[True,False,False,False]])
    lp=legal_logit_rms(raw,valid).log_softmax(-1)
    (-lp[0,1]).backward()
    checks=dict(illegal_probability_zero=bool((lp.exp()[~valid]==0).all()),
        legal_probability_normalized=bool(torch.allclose(lp.exp().sum(-1),torch.ones(2))),
        single_action_probability_one=lp[1,0].item()==0.,
        legal_gradient_nonzero=bool((raw.grad[0,valid[0]].abs()>0).any()),
        illegal_gradient_zero=bool((raw.grad[~valid]==0).all()),
        single_action_gradient_zero=bool((raw.grad[1]==0).all()),
        finite_gradient=bool(torch.isfinite(raw.grad).all()),
        offset_invariance=bool(torch.allclose(lp,legal_logit_rms(raw.detach()+17,valid).log_softmax(-1))))
    # Equal legal scores must also have finite backward behavior at RMS zero.
    equal=torch.ones(1,3,requires_grad=True)
    z=legal_logit_rms(equal,torch.ones_like(equal,dtype=torch.bool)).log_softmax(-1)
    (-z[0,0]).backward()
    checks['equal_legal_scores_finite_backward']=bool(torch.isfinite(equal.grad).all())
    if not all(checks.values()):raise ValueError(checks)
    return checks


def panel(policy,cursor,path,deadline,stop):
    import numpy as np
    import torch
    import train_v2 as tr
    from environment_v2 import conditions,task_for,rollout
    saved=tr.rng_state();state=copy.deepcopy(policy.state_dict());mode=policy.training;records=[]
    try:
        policy.eval()
        with torch.no_grad():
            for case in CASES:
                for condition in conditions():
                    task=task_for(case,condition)
                    initial=task.initial();initial_score=task.evaluate(initial,audit=True)
                    for seed in SEEDS:
                        if stop[0] or time.monotonic()>deadline-60:raise TimeoutError('Fixed panel deadline')
                        random.seed(seed);np.random.seed(seed);torch.manual_seed(seed)
                        ent=[];depot_ent=[];depot=[];span=[];step=[0];original=policy.log_probs
                        def measured(states,allowed):
                            lp=original(states,allowed);valid=torch.as_tensor(allowed,device=policy.device)
                            active=torch.tensor([not s.done for s in states],device=policy.device)
                            use=active&(valid.sum(-1)>1)
                            if step[0]>0 and use.any():
                                entropy=-(torch.where(valid,lp,0)*lp.exp()).sum(-1)
                                ent.extend(entropy[use].tolist())
                                ret=use&valid[:,0]
                                depot_ent.extend(entropy[ret].tolist());depot.extend(lp.exp()[ret,0].tolist())
                                span.extend((lp.masked_fill(~valid,-torch.inf).max(-1).values-
                                    lp.masked_fill(~valid,torch.inf).min(-1).values)[use].tolist())
                            step[0]+=1
                            return lp
                        policy.log_probs=measured
                        try:routes,scores,_,diagnostic=rollout(policy,task,starts=4,sample=True,deadline=deadline)
                        finally:policy.log_probs=original
                        diagnostic.pop('steps',None)
                        records.append(dict(item=dict(case=case,condition=condition,role='train'),seed=seed,
                            initial_routes=initial,initial_score=initial_score,routes=routes,scores=scores,
                            effective_multichoice_entropy=float(np.mean(ent)) if ent else None,
                            legal_depot_multichoice_entropy=float(np.mean(depot_ent)) if depot_ent else None,
                            legal_depot_probability=float(np.mean(depot)) if depot else None,
                            valid_log_probability_span=float(np.mean(span)) if span else None,
                            canonical_distinct_solutions=len({tuple(sorted(tuple(r) for r in sol)) for sol in routes}),
                            diagnostic=diagnostic))
                        tr.dump(path.with_name(path.stem+'_progress.json'),dict(cursor=cursor,completed=len(records),total=72))
        tr.dump(path,dict(cursor=cursor,records=records,cases=CASES,seeds=SEEDS,starts=4,
            train_only=True,weighting='four starts then three seeds per case-condition, then 24 equal cells'))
    finally:
        policy.load_state_dict(state,strict=True);policy.train(mode);tr.restore_rng(saved)
        if not tr.exact_equal(state,policy.state_dict()) or not tr.exact_equal(saved,tr.rng_state()):
            raise ValueError('Panel altered training state')


def epoch_gate(rows,criteria,proof):
    import train_v2 as tr
    groups=collections.defaultdict(list)
    for r in rows:groups[json.dumps(r['case']['condition'],sort_keys=True)].append(r)
    reasons=[];cells=[]
    if len(rows)!=228 or len(groups)!=6:reasons.append('incomplete_epoch')
    if not proof['passed']:reasons.append('resume_not_exact')
    for name,rs in sorted(groups.items()):
        ds=[r['diagnostic'] for r in rs];multi=[d for d in ds if d['multi_choice_states']>0]
        active=sum(d['policy_grad_norm_before_clipping_and_weight_decay']>1e-10 for d in ds)
        zero=sum(d['advantage_abs_mean']<=1e-10 for d in multi)/max(1,len(multi))
        native={g:sum(d['gradient_groups'].get(g,{}).get('norm_before_weight_decay',0)>1e-10 for d in ds)
            if any(g in d['gradient_groups'] for d in ds) else None for g in criteria['required_native_gradient_groups_if_present']}
        if len(rs)!=38 or len({r['case']['case'] for r in rs})!=38:reasons.append('coverage:'+name)
        if active<criteria['minimum_nonzero_gradient_batches_per_final_condition']:reasons.append('gradient:'+name)
        if zero>criteria['maximum_zero_advantage_fraction_per_final_condition']:reasons.append('zero_advantage:'+name)
        if any(v==0 for v in native.values() if v is not None):reasons.append('native_group:'+name)
        cells.append(dict(condition=json.loads(name),tasks=len(rs),nonzero_policy_gradients=active,
            zero_advantage_fraction=zero,native_group_nonzero_batches=native))
    if sum(r['diagnostic']['policy_grad_norm_before_clipping_and_weight_decay']>1e-10 for r in rows)<12:
        reasons.append('aggregate_gradient')
    return dict(passed=not reasons,reasons=reasons,cells=cells,complete_tasks=len(rows))


def main():
    ap=argparse.ArgumentParser();ap.add_argument('--parent',type=Path,required=True)
    ap.add_argument('--out',type=Path,required=True);ap.add_argument('--branch',choices=['A','B'],required=True)
    ap.add_argument('--cpu',type=int,required=True);ap.add_argument('--absolute-deadline',required=True)
    a=ap.parse_args();start=time.monotonic();deadline=min(start+7200,start+dt.datetime.fromisoformat(a.absolute_deadline).timestamp()-time.time())
    import comparison_run06_runtime_r2 as rt
    root,context,cases=rt.initialize(a.cpu)
    import torch
    import train_v2 as tr
    from environment_v2 import training_panel
    a.out.mkdir(parents=True,exist_ok=False);cursor=4685;policy=opt=None;stop=[False]
    for sig in (signal.SIGINT,signal.SIGTERM):signal.signal(sig,lambda s,f:stop.__setitem__(0,True))
    try:
        if tr.sha(a.parent)!=PARENT_SHA:raise ValueError('Wrong parent checkpoint')
        parent=torch.load(a.parent,map_location='cpu',weights_only=False)
        if parent['cursor']!=4685 or parent['recipe']!=BASE_RECIPE:raise ValueError('Wrong parent identity')
        identity=parent['identity'];order=parent['order'];tasks=identity['training_panel'];recipe=identity['recipe']
        if len(order)!=11400 or tasks!=training_panel() or not set(CASES)<=set(cases):raise ValueError('Panel/order drift')
        for name,digest in identity['source'].items():
            if tr.sha(root/name)!=digest:raise ValueError('Numerical source drift: '+name)
        variant=BASE_RECIPE if a.branch=='A' else NEW_RECIPE
        install_policy(rt)
        if a.branch=='B':tr.dump(a.out/'output_semantics.json',semantic_checks())
        branch_parent=copy.deepcopy(parent);branch_parent['recipe']=variant
        info=dict(identity,phase='run08-paired-train-diagnostic',branch=a.branch,branch_recipe=variant,
            parent_identity=identity,parent_checkpoint_sha256=PARENT_SHA,parent_cursor=4685,
            parent_recipe=BASE_RECIPE,new_recipe_warm_start=a.branch=='B',command=[sys.executable,'-B',*sys.argv],
            affinity=[a.cpu],hard_limit_s=7200,target_cursor=5244,new_updates_planned=559,
            controller_sha256=tr.sha(__file__),validation_allowed=False,formal_test_enabled=False)
        tr.dump(a.out/'identity.json',info);tr.dump(a.out/'order.json',order)
        policy,opt,proof,probe=rt.next_update_proof(branch_parent,'RouteFinder',variant,recipe,tasks[order[cursor]],a.out)
        proof.update(parent_checkpoint_sha256=PARENT_SHA,within_branch_recipe=variant,parent_weights_optimizer_rng_inherited=True)
        tr.dump(a.out/'next_update_resume.json',proof);tr.dump(a.out/'restore_probe_routes.json',probe)
        panel(policy,cursor,a.out/'panel_before.json',deadline,stop)
        rows=[];criteria=json.loads((root/'CC_Compare/configs/TRAIN_ACCEPTANCE_V2_1.json').read_text())
        def save(name):rt.save_checkpoint(a.out/(name+'.pt'),policy,opt,cursor,info,order)
        with (a.out/'training.jsonl').open('x',encoding='utf-8',buffering=1) as f:
            while cursor<5244:
                if stop[0] or time.monotonic()>deadline-90:
                    save('timeout');tr.dump(a.out/'timeout.json',dict(cursor=cursor,new_updates=cursor-4685,status='INCOMPLETE'));return
                row=tr.one_update(policy,opt,tasks[order[cursor]],detail=tasks[order[cursor]]['case'] in CASES)
                if cursor==4685 and (row['routes']!=probe['routes'] or row['diagnostic']['loss']!=probe['diagnostic']['loss']):
                    raise ValueError('Panel changed first formal stochastic update')
                cursor+=1;row.update(method='RouteFinder',branch=a.branch,update=cursor,epoch=(cursor-1)//228+1,
                    elapsed_s=time.monotonic()-start,repair_recipe=variant)
                rows.append(row);f.write(json.dumps(row,allow_nan=False)+'\n')
                tr.dump(a.out/'progress.json',dict(cursor=cursor,new_updates=cursor-4685,target=5244,elapsed_s=time.monotonic()-start))
                if cursor%25==0:save('recovery')
                if cursor in (5016,5244):
                    epoch=cursor//228;save('epoch'+str(epoch))
                    tr.dump(a.out/f'epoch{epoch}_review.json',epoch_gate(rows[-228:],criteria,proof))
        panel(policy,cursor,a.out/'panel_after.json',deadline,stop)
        tr.dump(a.out/'complete.json',dict(cursor=cursor,new_updates=559,elapsed_s=time.monotonic()-start,
            epoch22=json.loads((a.out/'epoch22_review.json').read_text()),epoch23=json.loads((a.out/'epoch23_review.json').read_text()),
            checkpoint='epoch23.pt',checkpoint_sha256=tr.sha(a.out/'epoch23.pt'),formal_test_enabled=False,validation_allowed=False))
    except BaseException as e:
        if policy is not None:rt.save_checkpoint(a.out/'failure_checkpoint.pt',policy,opt,cursor,locals().get('info'),locals().get('order'))
        tr.dump(a.out/'failure.json',dict(cursor=cursor,error=type(e).__name__+': '+str(e),traceback=traceback.format_exc()))
        raise
    finally:
        tr.dump(a.out/'resource_accounting.json',dict(parent_cursor=4685,cursor=cursor,new_updates=cursor-4685,
            elapsed_s=time.monotonic()-start,hard_limit_s=7200,branch=a.branch,affinity=[a.cpu],validation=0))
        context.__exit__(None,None,None)


if __name__=='__main__':main()
