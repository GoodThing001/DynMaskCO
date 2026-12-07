"""V2 rollout semantics with vectorized GPU masks and original strict scores."""
import math
import time
import numpy as np
import torch
from frozen_construct import ConstructState
from profit_search import BudgetExpired
from gpu_masks import MaskOracle

def rollout(policy,task,*,starts=4,sample=True,encode=True,deadline=math.inf,diagnostic=True):
    if encode:policy.encode(task)
    states=[ConstructState(task) for _ in range(starts)]
    oracle=MaskOracle(task,policy.device);logs=[];measure=[];forced_actions=[]
    force=policy.method in ['POMO','CaDA','RouteFinder']
    for step in range(201):
        if all(s.done for s in states):break
        if time.perf_counter()>=deadline:raise BudgetExpired()
        active=torch.tensor([not s.done for s in states],device=policy.device)
        valid=oracle.allowed(states)
        lp=policy.log_probs(states,valid)
        if not torch.isfinite(lp[valid]).all():raise ValueError('nonfinite legal log probability')
        dist=torch.distributions.Categorical(logits=lp);selected=dist.sample() if sample else lp.argmax(-1)
        is_forced=force and step==0
        if is_forced:
            first=valid[0].nonzero().squeeze(-1);first=first[first>0]
            if len(first)<starts:raise ValueError('not enough distinct original first customers')
            selected=first[:starts];forced_actions=selected.detach().cpu().tolist()
        chosen=lp.gather(1,selected[:,None]).squeeze(1)
        if is_forced:chosen=chosen*0
        logs.append(torch.where(active,chosen,torch.zeros_like(chosen)))
        if diagnostic:
            prob=lp.detach().exp();entropy=-(torch.where(valid,lp.detach(),0)*prob).sum(-1)
            legal=valid.sum(-1);multi=active&(legal>1);depot_legal=valid[:,0]&active
            measure.append(dict(step=step,active=int(active.sum()),multi_choice=int(multi.sum()),
                legal_action_mean=float(legal[active].float().mean()),entropy_mean=float(entropy[active].mean()),
                depot_probability_mean=float(prob[depot_legal,0].mean()) if depot_legal.any() else None,
                depot_probability_max=float(prob[depot_legal,0].max()) if depot_legal.any() else None,
                log_probability_span=float((torch.where(valid,lp.detach(),-torch.inf).max(-1).values-
                    torch.where(valid,lp.detach(),torch.inf).min(-1).values)[active].mean()),
                forced_first_action=is_forced,decoder=getattr(policy,'last_decoder_diagnostic',{})))
        for state,action in zip(states,selected.detach().cpu().tolist()):
            if not state.done:state.step(action)  # original CPU full-prefix strict oracle
    else:raise ValueError('Construction did not terminate')
    routes=[s.solution() for s in states];scores=[task.evaluate(r,audit=True) for r in routes]
    desc=dict(steps=measure,forced_first_customers=forced_actions,forced_first_excluded_from_gradient=force,
        distinct_solutions=len({tuple(r) for r in routes}),vehicles=[len(r) for r in routes],net_benefits=[s['net_benefit_U'] for s in scores],
        reward_std=float(np.std([s['net_benefit_U'] for s in scores])),mean_entropy=float(np.mean([m['entropy_mean'] for m in measure])) if measure else None,
        multi_choice_states=sum(m['multi_choice'] for m in measure),mean_depot_probability=float(np.mean([m['depot_probability_mean'] for m in measure if m['depot_probability_mean'] is not None])) if measure else None,
        mask_implementation='gpu-v3-r2-float64-analytic-prefix',selected_prefixes_and_full_routes_checked_by_original_CPU_oracle=True)
    return routes,scores,torch.stack(logs).sum(0),desc
