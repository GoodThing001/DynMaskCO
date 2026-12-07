"""Bounded train-only diagnosis and at most two preregistered repair recipes."""
import argparse
import copy
import hashlib
import json
import os
from pathlib import Path
import random
import signal
import sys
import time
import traceback

RECIPES={'CaDA':['encoding_unit_rms','author_coordinate_range'], 'RouteFinder':['author_exponential_reward','encoding_unit_rms']}

def main():
    p=argparse.ArgumentParser();p.add_argument('--method',choices=list(RECIPES),required=True)
    p.add_argument('--old-root',type=Path,required=True);p.add_argument('--out',type=Path,required=True);p.add_argument('--cpu',type=int,required=True);a=p.parse_args()
    start=time.monotonic();diagnosis_deadline=start+3570;stopping=[False]
    signal.signal(signal.SIGINT,lambda s,f:stopping.__setitem__(0,True));signal.signal(signal.SIGTERM,lambda s,f:stopping.__setitem__(0,True))
    os.environ.update(CUDA_VISIBLE_DEVICES='',JAX_PLATFORMS='cpu',PYTHONDONTWRITEBYTECODE='1')
    for k in ['OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','MKL_NUM_THREADS']:os.environ[k]='1'
    import psutil
    psutil.Process().cpu_affinity([a.cpu])
    import torch
    import numpy as np
    torch.set_num_threads(1);torch.set_num_interop_threads(1);torch.use_deterministic_algorithms(True)
    sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
    from project_paths import configure_imports,WORKSPACE_ROOT as ROOT
    configure_imports(('comparison_methods_v2','comparison_methods','static_profit'))
    from comparison_stage3_scope import activate
    access,context,cases=activate(ROOT)
    from policy_v2 import Policy
    import policy_v2
    import train_v2 as tr
    from environment_v2 import training_panel,conditions,task_for,ConstructState,rollout
    from frozen_construct import features
    out=a.out;out.mkdir(parents=True,exist_ok=False)
    previous=a.old_root/'outputs'/a.method/('acceptance_adamw_v2a' if a.method=='CaDA' else 'acceptance')
    old=torch.load(previous/'epoch2.pt',map_location='cpu',weights_only=False)
    for n,h in old['identity']['source'].items():assert tr.sha(ROOT/n)==h,n
    recipe=old['identity']['recipe'];tr.RECIPES[a.method]=copy.deepcopy(recipe)
    def seed():random.seed(1000);np.random.seed(1000);torch.manual_seed(1000)
    original_features=policy_v2.parent.features
    class RepairPolicy(Policy):
        def __init__(self,variant):
            super().__init__(a.method,torch.device('cpu'));self.variant=variant;self.normalization=None
            if variant=='author_exponential_reward':
                from routefinder.models.reward_normalization import ExponentialMean
                self.normalization=ExponentialMean(alpha=.25)
        def encode(self,task):
            if self.variant=='author_coordinate_range':
                def scaled(*args):
                    f=original_features(*args);xy=f['locs'];lo=xy.amin(1,keepdim=True);span=(xy.amax(1,keepdim=True)-lo).amax(-1,keepdim=True).clamp_min(1e-12)
                    xy=(xy-lo)/span;return dict(f,locs=xy,depot=xy[:,:1],loc=xy[:,1:])
                policy_v2.parent.features=scaled
            try:super().encode(task)
            finally:policy_v2.parent.features=original_features
            if self.variant=='encoding_unit_rms':
                self.encoded=self.encoded/(self.encoded.square().mean(-1,keepdim=True)+1e-8).sqrt()
                if self.method=='CaDA':
                    m=self.native;d=self.net.decoder;self.fixed=m.PrecomputedCache(self.encoded,m.reshape_by_heads(d.Wk(self.encoded),8),m.reshape_by_heads(d.Wv(self.encoded),8),self.encoded.transpose(1,2))
                else:self.fixed=self.net.decoder._precompute_cache(self.encoded)
            return self.encoded
    def create(variant):
        seed();p=RepairPolicy(variant);return p,tr.optimizer_for(p)
    def state(policy,opt,cursor):
        return dict(schema='comparison-stage3-repair-independent-v1',method=a.method,recipe=policy.variant,cursor=cursor,model=copy.deepcopy(policy.state_dict()),optimizer=copy.deepcopy(opt.state_dict()),rng=tr.rng_state(),normalizer=copy.deepcopy(policy.normalization.__dict__) if policy.normalization else None,numerical_parent_source=old['identity']['source'],controller_sha256=tr.sha(__file__),warm_start=False,old_v2_exact_compatible=False)
    def restore(st,policy,opt):
        assert policy.variant==st['recipe'];policy.load_state_dict(st['model'],strict=True);opt.load_state_dict(st['optimizer'])
        if policy.normalization:policy.normalization.__dict__=copy.deepcopy(st['normalizer'])
        tr.restore_rng(st['rng'])
    def store(path,st):
        temp=path.with_suffix('.writing');torch.save(st,temp);os.replace(temp,path)
    def update(policy,opt,item,detail=False):
        if policy.variant!='author_exponential_reward':return tr.one_update(policy,opt,item,detail=detail)
        task=task_for(item['case'],item['condition']);policy.train();opt.zero_grad(set_to_none=True)
        rr,ss,ll,di=rollout(policy,task,starts=4,sample=True)
        rewards=torch.tensor([s['net_benefit_U'] for s in ss],dtype=torch.float32)
        # Use the pinned author's actual exponential update and division, one VRPTW variant.
        from routefinder.models.reward_normalization import BaseValues
        norm=policy.normalization;new=BaseValues();new.vrptw=float(rewards.mean());norm.update(new,'vrptw');norm.t+=1
        divisor=abs(norm.norm_vals.vrptw);assert divisor>0
        normalized=rewards/divisor;advantage=normalized-normalized.mean();loss=-(advantage.detach()*ll).mean()
        assert torch.isfinite(loss);loss.backward();groups,tensors=tr.gradient_groups(policy);grad=float(torch.nn.utils.clip_grad_norm_(policy.parameters(),1.));opt.step()
        steps=di.pop('steps');di.update(gradient_groups=groups,policy_grad_norm_before_clipping_and_weight_decay=grad,loss=float(loss.detach()),advantage_abs_mean=float(advantage.abs().mean()),advantage_std=float(advantage.std(unbiased=False)),legal_action_mean=float(np.mean([s['legal_action_mean'] for s in steps])),tanh_saturation_mean=None,baseline_identity='four_start_mean_after_author_exponential_normalization',normalizer_mean=norm.norm_vals.vrptw,normalizer_t=norm.t,diagnostic_steps=steps if detail else None,gradient_each_tensor=tensors if detail else None)
        return dict(case=task.identity(),routes=rr,scores=ss,diagnostic=di,native_improvement=None,aco_complete_paths=None)
    def tensor_stats(x):
        z=x.detach().double();return dict(shape=list(z.shape),minimum=float(z.min()),maximum=float(z.max()),mean=float(z.mean()),rms=float(z.square().mean().sqrt()))
    def observe(policy,label):
        saved=tr.rng_state();model=copy.deepcopy(policy.state_dict());mode=policy.training;records=[]
        try:
            seed();policy.eval()
            with torch.no_grad():
                for c in conditions():
                    if stopping[0] or time.monotonic()>diagnosis_deadline-90:raise TimeoutError('diagnosis budget')
                    task=task_for('r101',c);policy.encode(task);f={k:tensor_stats(v) for k,v in policy.f.items() if torch.is_tensor(v)}
                    states=[ConstructState(task) for _ in range(4)];first=[int(i) for i in np.flatnonzero(states[0].allowed()) if i>0][:4]
                    for s,i in zip(states,first):s.step(i)
                    masks=np.stack([s.allowed() for s in states]);lp=policy.log_probs(states,masks);valid=torch.as_tensor(masks);prob=lp.exp()
                    if policy.method=='CaDA':
                        d=policy.net.decoder;m=policy.native;indices=torch.tensor([s.previous for s in states]);dyn=torch.tensor([s.dynamics() for s in states],dtype=torch.float32)
                        ctx=torch.cat([policy.encoded[:,indices],torch.stack([1-dyn[:,0],torch.ones(4),dyn[:,1],dyn[:,2],torch.zeros(4)],-1)[None]],-1)
                        mask=policy_v2.additive_mask(valid)[None];q=m.reshape_by_heads(d.Wq_last(ctx),8)
                        glimpse=m.multi_head_attention(q,policy.fixed.glimpse_key,policy.fixed.glimpse_val,mask)
                        raw=(d.multi_head_combine(glimpse)@policy.fixed.logit_key)[0]/d.model_params['sqrt_embedding_dim']
                    else:
                        from tensordict import TensorDict
                        dyn=torch.tensor([s.dynamics() for s in states],dtype=torch.float32);td=policy.td.expand(4).clone()
                        td.update(dict(current_node=torch.tensor([s.previous for s in states]),used_capacity_linehaul=dyn[:,0:1],used_capacity_backhaul=torch.zeros(4,1),current_time=dyn[:,1:2],current_route_length=dyn[:,2:3],action_mask=valid))
                        raw,_=policy.net.decoder(td,policy.fixed,num_starts=4)
                    after=[]
                    for i in range(4):
                        nc=valid[i].clone();nc[0]=False
                        after.append(dict(first_customer=first[i],depot_legal=bool(valid[i,0]),legal_count=int(valid[i].sum()),raw_depot_logit=float(raw[i,0]),raw_nondepot_min=float(raw[i][nc].min()) if nc.any() else None,raw_nondepot_max=float(raw[i][nc].max()) if nc.any() else None,depot_logprob=float(lp[i,0]),depot_probability=float(prob[i,0]),nondepot_logprob_min=float(lp[i][nc].min()) if nc.any() else None,nondepot_logprob_max=float(lp[i][nc].max()) if nc.any() else None,conditional_entropy=float(-(torch.where(valid[i],lp[i],0)*prob[i]).sum())))
                    encoded=tensor_stats(policy.encoded);decoder=copy.deepcopy(getattr(policy,'last_decoder_diagnostic',{}))
                    measures=[];original=policy.log_probs
                    def capture(states,allowed):
                        q=original(states,allowed);m=torch.as_tensor(allowed);ac=torch.tensor([not s.done for s in states]);use=ac&m[:,0]&(m.sum(-1)>1)
                        if use.any():
                            ent=-(torch.where(m,q.detach(),0)*q.detach().exp()).sum(-1);measures.extend(ent[use].tolist())
                        return q
                    policy.log_probs=capture
                    try:rr,ss,_,di=rollout(policy,task,starts=4,sample=True)
                    finally:policy.log_probs=original
                    r64=np.array([s['net_benefit_U'] for s in ss]);r32=r64.astype(np.float32);a64=r64-r64.mean();a32=r32-r32.mean()
                    records.append(dict(task=task.identity(),features=f,encoding=encoded,after_first_customer=after,decoder=decoder,multichoice_with_depot_legal_entropy=measures,distinct_directed_route_sets=len({tuple(sorted(tuple(r) for r in solution)) for solution in rr}),vehicles=di['vehicles'],routes=rr,scores=ss,reward64=r64.tolist(),reward32=r32.tolist(),advantage64=a64.tolist(),advantage32=a32.tolist(),reward_cast_max_error_U=float(np.max(abs(r64-r32))),float32_lost_nonzero_advantages=int(((abs(a64)>1e-7)&(a32==0)).sum())))
            tr.dump(out/(label+'.json'),dict(method=a.method,stage=label,records=records,validation_accessed=False,formal_test_enabled=False))
            return records
        finally:policy.load_state_dict(model,strict=True);policy.train(mode);tr.restore_rng(saved)
    plan=dict(recipes=RECIPES[a.method],single_factor_definitions={'encoding_unit_rms':'One unit-RMS operation at merged encoder output, caches rebuilt; no clipping/mask/return constraints changed','author_coordinate_range':'Only coordinate feature normalization uses author max-range [0,1]; physical data and time units unchanged','author_exponential_reward':'Only author ExponentialMean alpha=.25/div on current full net benefit before within-instance baseline; decoder clipping stays0'},pilot_panel='r101 x six conditions x two passes',pilot_selection='last six: >=4 nonzero policy gradients AND at least one genuinely distinct directed route set; prefer greater active count, then mean sampled profit; ties retain first declared recipe',max_diagnosis_seconds=3570,max_two_epoch_acceptance_seconds=3600,source_sha256=tr.sha(__file__),old_checkpoint_warm_start=False,formal_test_enabled=False)
    tr.dump(out/'preregistered_recipes.json',plan)
    try:
        seed();policy=Policy(a.method,torch.device('cpu'));opt=tr.optimizer_for(policy)
        observe(policy,'step0_before_first_update')
        row=tr.one_update(policy,opt,old['identity']['training_panel'][old['order'][0]],detail=True)
        tr.dump(out/'actual_first_update.json',row);observe(policy,'after_first_update')
        first=torch.load(previous/'interrupt_step1.pt',map_location='cpu',weights_only=False)
        tr.dump(out/'first_update_historical_comparison.json',dict(model_buffers_exact=tr.exact_equal(first['model'],policy.state_dict()),optimizer_exact=tr.exact_equal(first['optimizer'],opt.state_dict()),rng_exact=tr.exact_equal(first['rng'],tr.rng_state())))
        policy.load_state_dict(old['model'],strict=True);observe(policy,'original_epoch2')
        candidates=[];pilot=[dict(case='r101',condition=c) for c in conditions()]*2
        for variant in RECIPES[a.method]:
            if stopping[0] or time.monotonic()>diagnosis_deadline-180:break
            folder=out/('pilot_'+variant);folder.mkdir();policy,opt=create(variant);rows=[]
            with (folder/'training.jsonl').open('x',encoding='utf-8') as f:
                for i,item in enumerate(pilot):
                    if stopping[0] or time.monotonic()>diagnosis_deadline-90:break
                    row=update(policy,opt,item,detail=True);row.update(method=a.method,update=i+1,epoch=1);rows.append(row);f.write(json.dumps(row,allow_nan=False)+'\n')
            last=rows[-6:];active=sum(r['diagnostic']['policy_grad_norm_before_clipping_and_weight_decay']>1e-10 for r in last)
            distinct=any(len({tuple(sorted(tuple(route) for route in solution)) for solution in r['routes']})>1 for r in last)
            score=float(np.mean([s['net_benefit_U'] for r in last for s in r['scores']])) if last else None
            result=dict(recipe=variant,updates=len(rows),active=active,distinct=distinct,mean_profit_U=score,eligible=len(rows)==12 and active>=4 and distinct)
            tr.dump(folder/'selection_evidence.json',result);candidates.append(result)
        eligible=[x for x in candidates if x['eligible']]
        selected=max(eligible,key=lambda x:(x['active'],x['mean_profit_U'])) if eligible else None
        tr.dump(out/'selected_recipe.json',dict(selected=selected,candidates=candidates,diagnosis_elapsed_s=time.monotonic()-start,training_passed=False,validation_allowed=False))
        if not selected:return
        # Fresh independent repair training; no failed-pilot warm-start.
        variant=selected['recipe'];folder=out/'repair_acceptance';folder.mkdir();policy,opt=create(variant)
        order=old['order'];panel=old['identity']['training_panel'];cursor=0;rows=[];proof={};accept_start=time.monotonic();until=accept_start+3600
        tr.dump(folder/'sealed_plan.json',dict(recipe=variant,source_sha256=tr.sha(__file__),seed=1000,target=456,starts=4,conditions=conditions(),seconds=3600,validation_allowed=False,warm_start=False,old_v2_exact_compatible=False))
        try:
            with (folder/'training.jsonl').open('x',encoding='utf-8',buffering=1) as f:
                while cursor<456:
                    if stopping[0] or time.monotonic()>until-60:
                        store(folder/'timeout.pt',state(policy,opt,cursor));tr.dump(folder/'timeout.json',dict(cursor=cursor,elapsed_s=time.monotonic()-accept_start,status='ADAPTATION_TRAINING_NOT_PASSED'));return
                    if cursor==1:
                        saved=torch.load(folder/'interrupt_step1.pt',map_location='cpu',weights_only=False)
                        expected=update(policy,opt,panel[order[cursor]],detail=True);after=state(policy,opt,cursor+1)
                        fresh,fo=create(variant);restore(saved,fresh,fo);actual=update(fresh,fo,panel[order[cursor]],detail=True);actual_state=state(fresh,fo,cursor+1)
                        checks={k:tr.exact_equal(after[k],actual_state[k]) for k in ['model','optimizer','rng','normalizer']};checks.update(routes=expected['routes']==actual['routes'],loss=expected['diagnostic']['loss']==actual['diagnostic']['loss'],gradient_groups=expected['diagnostic']['gradient_groups']==actual['diagnostic']['gradient_groups'])
                        assert all(checks.values()),checks;restore(saved,policy,opt);proof=dict(passed=True,checks=checks,probe_updates_discarded=True,formal_cursor_after_probe=1);tr.dump(folder/'next_update_resume.json',proof)
                    row=update(policy,opt,panel[order[cursor]],detail=panel[order[cursor]]['case']=='r101');cursor+=1;row.update(method=a.method,update=cursor,epoch=(cursor-1)//228+1,elapsed_s=time.monotonic()-accept_start,repair_recipe=variant)
                    rows.append(row);f.write(json.dumps(row,allow_nan=False)+'\n')
                    if cursor==1:store(folder/'interrupt_step1.pt',state(policy,opt,cursor))
                    if cursor%25==0:store(folder/'recovery.pt',state(policy,opt,cursor));tr.dump(folder/'progress.json',dict(cursor=cursor,elapsed_s=time.monotonic()-accept_start))
            store(folder/'epoch2.pt',state(policy,opt,cursor));outcome=tr.acceptance(rows,proof);outcome.update(elapsed_s=time.monotonic()-accept_start,validation_allowed=False)
            tr.dump(folder/'acceptance.json',outcome)
            from review_train_acceptance_stage3 import review
            review(a.method,folder)
        finally:tr.dump(folder/'resource_accounting.json',dict(elapsed_s=time.monotonic()-accept_start,hard_limit_s=3600,cursor=cursor,formal_test_enabled=False))
    except BaseException as e:
        tr.dump(out/'failure.json',dict(error=type(e).__name__+': '+str(e),traceback=traceback.format_exc(),elapsed_s=time.monotonic()-start,validation_accessed=False));raise
    finally:
        tr.dump(out/'diagnosis_resource_accounting.json',dict(total_elapsed_s=time.monotonic()-start,diagnosis_limit_s=3570,acceptance_limit_s=3600,formal_test_enabled=False));context.__exit__(None,None,None)

if __name__=='__main__':main()
