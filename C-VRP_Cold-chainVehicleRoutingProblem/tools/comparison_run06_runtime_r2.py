"""Shared train-only runtime for the pinned RouteFinder and CaDA repair branches."""
import copy
import json
import os
from pathlib import Path
import random
import sys
import time


def initialize(cpu):
    os.environ.update(CUDA_VISIBLE_DEVICES='', JAX_PLATFORMS='cpu', PYTHONDONTWRITEBYTECODE='1')
    for name in ('OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','MKL_NUM_THREADS','NUMEXPR_NUM_THREADS'):
        os.environ[name]='1'
    import psutil
    psutil.Process().cpu_affinity([cpu])
    import torch
    torch.set_num_threads(1);torch.set_num_interop_threads(1);torch.use_deterministic_algorithms(True)
    sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
    from project_paths import configure_imports,WORKSPACE_ROOT
    configure_imports(('comparison_methods_v2','comparison_methods','static_profit'))
    from comparison_stage3_scope import activate
    access,context,cases=activate(WORKSPACE_ROOT)
    return WORKSPACE_ROOT,context,cases


def seed():
    import numpy as np
    import torch
    random.seed(1000);np.random.seed(1000);torch.manual_seed(1000)


def policy_class():
    import torch
    import policy_v2
    from policy_v2 import Policy
    original_features=policy_v2.parent.features

    class RepairPolicy(Policy):
        def __init__(self,method,variant):
            super().__init__(method,torch.device('cpu'));self.variant=variant;self.normalization=None
            self.chain_capture=False;self.chain=[]

        def encode(self,task):
            coordinate=self.variant in ('author_coordinate_range','legal_center','legal_center_rms')
            if coordinate:
                def scaled(*args):
                    f=original_features(*args);xy=f['locs'];lo=xy.amin(1,keepdim=True)
                    span=(xy.amax(1,keepdim=True)-lo).amax(-1,keepdim=True).clamp_min(1e-12)
                    xy=(xy-lo)/span
                    return dict(f,locs=xy,depot=xy[:,:1],loc=xy[:,1:])
                policy_v2.parent.features=scaled
            try:super().encode(task)
            finally:policy_v2.parent.features=original_features
            if self.variant=='encoding_unit_rms':
                self.encoded=self.encoded/(self.encoded.square().mean(-1,keepdim=True)+1e-8).sqrt()
                self.fixed=self.net.decoder._precompute_cache(self.encoded)
            return self.encoded

        def log_probs(self,states,allowed):
            if self.method!='CaDA':return super().log_probs(states,allowed)
            d=self.net.decoder;m=self.native;count=len(states)
            indices=torch.tensor([s.previous for s in states],device=self.device)
            dynamics=torch.tensor([s.dynamics() for s in states],dtype=torch.float32,device=self.device)
            last=self.encoded[:,indices]
            context=torch.cat([last,torch.stack([1-dynamics[:,0],torch.ones(count,device=self.device),
                dynamics[:,1],dynamics[:,2],torch.zeros(count,device=self.device)],-1)[None]],-1)
            query=m.reshape_by_heads(d.Wq_last(context),head_num=8)
            valid=torch.as_tensor(allowed,dtype=torch.bool,device=self.device)
            mask=policy_v2.additive_mask(valid)[None]
            glimpse=m.multi_head_attention(query,self.fixed.glimpse_key,self.fixed.glimpse_val,mask)
            raw=(d.multi_head_combine(glimpse)@self.fixed.logit_key)[0]/d.model_params['sqrt_embedding_dim']
            preclip=raw
            if self.variant in ('legal_center','legal_center_rms'):
                n=valid.sum(-1,keepdim=True)
                preclip=raw-(raw*valid).sum(-1,keepdim=True)/n
                if self.variant=='legal_center_rms':
                    preclip=preclip/((preclip.square()*valid).sum(-1,keepdim=True)/n+1e-8).sqrt()
            squashed=preclip.tanh()
            lp=(squashed*d.model_params['logit_clipping']).masked_fill(~valid,-torch.inf).log_softmax(-1)
            self.last_decoder_diagnostic=dict(raw_abs_mean=float(raw.detach().abs().mean()),
                tanh_saturation_fraction=float((preclip.detach().abs()>3).float().mean()),
                tanh_derivative_zero_fraction=float(((1-squashed.detach().square())[valid]==0).float().mean()),
                glimpse_mask_dtype=str(mask.dtype),illegal_glimpse_keys_excluded=True,
                numerical_recipe=self.variant)
            if self.chain_capture:
                tensors=dict(raw=raw,preclip=preclip,tanh=squashed,log_probs=lp)
                rec=dict(step=len(self.chain),valid=valid.detach().clone(),
                    tensors=tensors,requires_grad={k:v.requires_grad for k,v in tensors.items()},
                    raw_abs_mean=float(raw.detach()[valid].abs().mean()),
                    zero_tanh_derivative_fraction=float(((1-squashed.detach().square())[valid]==0).float().mean()))
                for t in tensors.values():
                    if t.requires_grad:t.retain_grad()
                self.chain.append(rec)
            return lp
    return RepairPolicy


def create(method,variant,recipe):
    import train_v2 as tr
    seed();tr.RECIPES[method]=copy.deepcopy(recipe)
    p=policy_class()(method,variant)
    return p,tr.optimizer_for(p)


def capture(policy,opt,cursor,identity=None,order=None):
    import train_v2 as tr
    return dict(schema='comparison-run06-repair-v1',method=policy.method,recipe=policy.variant,cursor=cursor,
        model=copy.deepcopy(policy.state_dict()),optimizer=copy.deepcopy(opt.state_dict()),rng=tr.rng_state(),
        normalizer=None,identity=identity,order=order)


def restore(st,policy,opt):
    import train_v2 as tr
    if st['method']!=policy.method or st['recipe']!=policy.variant:raise ValueError('repair identity mismatch')
    policy.load_state_dict(st['model'],strict=True);opt.load_state_dict(copy.deepcopy(st['optimizer']));tr.restore_rng(st['rng'])


def save_checkpoint(path,policy,opt,cursor,identity,order):
    import torch
    tmp=path.with_suffix('.writing');torch.save(capture(policy,opt,cursor,identity,order),tmp);os.replace(tmp,path)


def next_update_proof(parent,method,variant,recipe,item,proof_folder):
    import train_v2 as tr
    import torch
    immutable=copy.deepcopy(parent)
    p,o=create(method,variant,recipe);restore(parent,p,o)
    live=o.state_dict();pairs=shared=0
    for key,state in parent['optimizer']['state'].items():
        for name,value in state.items():
            if torch.is_tensor(value):
                pairs+=1;shared+=int(value.data_ptr()==live['state'][key][name].data_ptr())
    ownership=dict(tensor_pairs=pairs,shared_storage=shared,saved_state_unchanged=tr.exact_equal(parent,immutable),
        completed_before_probe_updates=True)
    tr.dump(proof_folder/'restore_storage_ownership.json',ownership)
    if shared or not ownership['saved_state_unchanged']:raise ValueError('Saved state aliases live optimizer')
    expected=tr.one_update(p,o,item,detail=True);after=capture(p,o,parent['cursor']+1)
    if not tr.exact_equal(parent,immutable):raise ValueError('First probe mutated saved state')
    fresh,fo=create(method,variant,recipe);restore(parent,fresh,fo)
    actual=tr.one_update(fresh,fo,item,detail=True);second=capture(fresh,fo,parent['cursor']+1)
    checks={k:tr.exact_equal(after[k],second[k]) for k in ('model','optimizer','rng','normalizer')}
    checks['saved_state_unchanged_after_both_probes']=tr.exact_equal(parent,immutable)
    checks.update(routes=expected['routes']==actual['routes'],loss=expected['diagnostic']['loss']==actual['diagnostic']['loss'],
        gradient_groups=expected['diagnostic']['gradient_groups']==actual['diagnostic']['gradient_groups'])
    if not all(checks.values()):raise ValueError(checks)
    restore(parent,p,o)
    restored=capture(p,o,parent['cursor'])
    restored_checks={k:tr.exact_equal(restored[k],immutable[k]) for k in ('model','optimizer','rng','normalizer')}
    if not all(restored_checks.values()):raise ValueError('Parent restore after discarded probes differs')
    return p,o,dict(passed=True,checks=checks,parent_cursor=parent['cursor'],probe_updates_discarded=True,
        restored_parent_checks=restored_checks,optimizer_storage=ownership),expected


def fixed_panel(policy,cursor,path,deadline):
    import numpy as np
    import torch
    import train_v2 as tr
    from environment_v2 import conditions,task_for,rollout
    saved=tr.rng_state();state=copy.deepcopy(policy.state_dict());mode=policy.training;records=[]
    try:
        random.seed(73001);np.random.seed(73001);torch.manual_seed(73001);policy.eval()
        with torch.no_grad():
            for condition in conditions():
                if time.monotonic()>deadline-60:raise TimeoutError('fixed train panel budget')
                task=task_for('r101',condition);initial=task.initial();score=task.evaluate(initial,audit=True)
                rr,ss,_,dd=rollout(policy,task,starts=4,sample=False)
                conditional=[];original=policy.log_probs;step=[0]
                def measured(states,allowed):
                    lp=original(states,allowed);valid=torch.as_tensor(allowed,device=policy.device)
                    active=torch.tensor([not s.done for s in states],device=policy.device)
                    use=active&valid[:,0]&(valid.sum(-1)>1)
                    if step[0]>0 and use.any():
                        entropy=-(torch.where(valid,lp,0)*lp.exp()).sum(-1)
                        conditional.extend(entropy[use].tolist())
                    step[0]+=1
                    return lp
                policy.log_probs=measured
                sample_rng=tr.rng_state()
                try:sr,sc,_,sd=rollout(policy,task,starts=4,sample=True)
                finally:policy.log_probs=original
                next_rng=tr.rng_state()
                # Measure the score-function gradient on the same fixed train
                # condition without an optimizer step or advancing training RNG.
                policy.train();policy.zero_grad(set_to_none=True);tr.restore_rng(sample_rng)
                with torch.enable_grad():
                    pr,ps,pll,_=rollout(policy,task,starts=4,sample=True,diagnostic=False)
                    reward=torch.tensor([s['net_benefit_U'] for s in ps],dtype=torch.float32)
                    advantage=(reward-reward.mean())/1000
                    loss=-(advantage.detach()*pll).mean();loss.backward()
                    gradient_groups,_=tr.gradient_groups(policy)
                    grad=sum(g['norm_before_weight_decay']**2 for g in gradient_groups.values())**.5
                policy.zero_grad(set_to_none=True);policy.load_state_dict(state,strict=True);policy.eval();tr.restore_rng(next_rng)
                sd.pop('steps')
                records.append(dict(item=dict(case='r101',condition=condition),initial_routes=initial,initial_score=score,
                    greedy_routes=rr,greedy_scores=ss,sampled_routes=sr,sampled_scores=sc,
                    gradient_routes=pr,gradient_scores=ps,gradient_groups=gradient_groups,
                    policy_grad_norm_before_clipping_and_weight_decay=grad,
                    gradient_probe_loss=float(loss.detach()),gradient_probe_optimizer_step=False,
                    sampled_mean_minus_initial_U=float(np.mean([s['net_benefit_U'] for s in sc])-score['net_benefit_U']),
                    greedy_minus_initial_U=max(s['net_benefit_U'] for s in ss)-score['net_benefit_U'],
                    sample_diagnostic=sd,conditional_entropy_mean=float(np.mean(conditional)),
                    canonical_distinct_solutions=len({tuple(sorted(tuple(r) for r in sol)) for sol in sr})))
        tr.dump(path,dict(cursor=cursor,records=records,train_only=True,diagnostic_seed=73001))
    finally:
        policy.load_state_dict(state,strict=True);policy.train(mode);tr.restore_rng(saved)
        if not tr.exact_equal(saved,tr.rng_state()):raise ValueError('diagnostic advanced RNG')


def bind_parent(parent_path,old_path,history_path,expected_sha):
    import torch
    import train_v2 as tr
    if tr.sha(parent_path)!=expected_sha:raise ValueError('repair parent SHA mismatch')
    parent=torch.load(parent_path,map_location='cpu',weights_only=False)
    old=torch.load(old_path,map_location='cpu',weights_only=False)
    panel=old['identity']['training_panel'];order=old['order']
    rows=[json.loads(x) for x in history_path.read_text().splitlines()]
    if parent['cursor']!=456 or len(rows)!=456 or len(order)!=11400:raise ValueError('unexpected parent progress')
    for i,row in enumerate(rows):
        item=panel[order[i]]
        if row['update']!=i+1 or row['case']['case']!=item['case'] or row['case']['condition']!=item['condition']:
            raise ValueError('historical case-condition order mismatch')
    return parent,old['identity'],panel,order
