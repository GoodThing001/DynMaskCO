"""Trace CaDA's score-function gradient and accept at most one bounded repair."""
import argparse
import copy
import importlib.metadata as md
import json
from pathlib import Path
import signal
import sys
import time
import traceback


def main():
    ap=argparse.ArgumentParser()
    for n in ('parent','original-parent','parent-history','out'):ap.add_argument('--'+n,type=Path,required=True)
    ap.add_argument('--cpu',type=int,required=True);ap.add_argument('--seconds',type=float,default=7200)
    a=ap.parse_args();start=time.monotonic();deadline=start+min(a.seconds,7200);stop=[False]
    import comparison_run06_runtime as rt
    root,context,cases=rt.initialize(a.cpu)
    import torch
    import train_v2 as tr
    from environment_v2 import conditions
    a.out.mkdir(parents=True,exist_ok=False)
    signal.signal(signal.SIGINT,lambda s,f:stop.__setitem__(0,True))
    signal.signal(signal.SIGTERM,lambda s,f:stop.__setitem__(0,True))
    def remaining():return deadline-time.monotonic()
    def warm(variant):
        p,o=rt.create('CaDA',variant,recipe)
        warmstate=copy.deepcopy(parent);warmstate['recipe']=variant;rt.restore(warmstate,p,o)
        return p,o
    def chain_record(policy):
        out=[]
        for r in policy.chain:
            norms={k:(float(v.grad.detach().double().norm()) if v.grad is not None else None) for k,v in r['tensors'].items()}
            out.append(dict(step=r['step'],forced_first_action=r['step']==0,
                requires_grad=r['requires_grad'],gradient_norms=norms,raw_abs_mean=r['raw_abs_mean'],
                zero_tanh_derivative_fraction=r['zero_tanh_derivative_fraction']))
        policy.chain=[];policy.chain_capture=False
        return out
    try:
        parent,identity,panel,order=rt.bind_parent(a.parent,a.original_parent,a.parent_history,
            '69119f3134ebd663458291fb7017dd9a7595a2471989f3ed7e6082111fe5f024')
        recipe=identity['recipe']
        if parent['method']!='CaDA' or parent['recipe']!='author_coordinate_range':raise ValueError('wrong CaDA branch')
        for n,h in parent['numerical_parent_source'].items():
            if tr.sha(root/n)!=h:raise ValueError('pinned numerical source drift: '+n)
        from profit_core import verify_research_freeze
        tr.dump(a.out/'freeze_before.json',verify_research_freeze())
        tr.dump(a.out/'identity.json',dict(identity,method='CaDA',parent_cursor=456,source=parent['numerical_parent_source'],
            parent_checkpoint_sha256=tr.sha(a.parent),numerical_parent_recipe=recipe,
            command=[sys.executable,'-B',*sys.argv],controller_sha256=tr.sha(__file__),runtime_sha256=tr.sha(rt.__file__),
            original_seed=1000,actual_dependencies={k:md.version(k) for k in ['torch','numpy']},
            repair_start='warm start of model AND original AdamW moments, saved RNG',
            formal_test_enabled=False,validation_allowed=False,max_seconds=min(a.seconds,7200)))
        # Preregister the only two changes before observing their pilot results.
        tr.dump(a.out/'preregistered_recipes.json',dict(recipes=['legal_center','legal_center_rms'],
            rationale='Remove common raw-logit offset before native tanh; if needed normalize legal centered RMS.',
            legal_center='raw minus legal-action mean, differentiable; native tanh and clipping10 retained',
            legal_center_rms='legal_center then divide by legal-action RMS with epsilon1e-8',
            unchanged='author network, sparse topk encoder, mask, four starts, forced-first exclusion, AdamW, lr, objective',
            selection='12 r101 updates; last6 require >=4 active conditions, native groups, distinct canonical routes; active count then mean U',
            acceptance='fresh restore of the failed epoch2 warm-start; 456 NEW tasks; pilots discarded',
            validation_allowed=False))
        policy,opt=warm('author_coordinate_range');policy.chain_capture=True
        probe=tr.one_update(policy,opt,panel[order[456]],detail=True)
        chain=chain_record(policy);tr.dump(a.out/'original_gradient_chain.json',dict(update=probe,chain=chain))
        nonforced=[r for r in chain if not r['forced_first_action']]
        blocked=all(r['gradient_norms']['raw']==0 for r in nonforced)
        downstream=any((r['gradient_norms']['tanh'] or 0)>0 for r in nonforced)
        exactzero=all(r['zero_tanh_derivative_fraction']==1 for r in nonforced)
        cause=dict(advantage_abs_mean=probe['diagnostic']['advantage_abs_mean'],
            policy_gradient=probe['diagnostic']['policy_grad_norm_before_clipping_and_weight_decay'],
            nonforced_raw_gradient_all_zero=blocked,nonforced_tanh_output_gradient_present=downstream,
            nonforced_tanh_derivative_all_exact_zero=exactzero,
            all_stages_require_grad=all(all(r['requires_grad'].values()) for r in nonforced),
            forced_first_excluded=probe['diagnostic']['forced_first_excluded_from_gradient'],
            supported_cause='float32 native tanh saturated before the policy gradient reaches raw logits' if blocked and downstream and exactzero else 'not_yet_localized',
            post_optimizer_weight_decay_not_counted_as_policy_learning=True)
        tr.dump(a.out/'chain_cause.json',cause)
        if not(blocked and downstream and exactzero):
            tr.dump(a.out/'complete.json',dict(status='FAILED_CAUSE_NOT_CONFIRMED_NO_BLIND_REPAIR',elapsed_s=time.monotonic()-start));return
        candidates=[]
        for variant in ['legal_center','legal_center_rms']:
            if stop[0] or remaining()<1200:break
            folder=a.out/('pilot_'+variant);folder.mkdir();policy,opt=warm(variant);rows=[]
            with (folder/'training.jsonl').open('x',encoding='utf-8',buffering=1) as f:
                for i,item in enumerate([dict(case='r101',condition=c) for c in conditions()]*2):
                    if stop[0] or remaining()<1100:break
                    policy.chain_capture=i==0
                    row=tr.one_update(policy,opt,item,detail=True)
                    if i==0:tr.dump(folder/'repaired_gradient_chain.json',dict(update=row,chain=chain_record(policy)))
                    row.update(method='CaDA',update=i+1,epoch=1,recipe=variant);rows.append(row);f.write(json.dumps(row,allow_nan=False)+'\n')
            last=rows[-6:]
            active=sum(r['diagnostic']['policy_grad_norm_before_clipping_and_weight_decay']>1e-10 for r in last)
            groups=all(any(r['diagnostic']['gradient_groups'].get(g,{}).get('norm_before_weight_decay',0)>1e-10 for r in last) for g in ['encoder_or_gnn','decoder','prompt'])
            distinct=any(len({tuple(sorted(tuple(route) for route in sol)) for sol in r['routes']})>1 for r in last)
            mean=sum(s['net_benefit_U'] for r in last for s in r['scores'])/max(1,4*len(last))
            result=dict(recipe=variant,updates=len(rows),active=active,native_groups_active=groups,
                canonical_distinct=distinct,mean_profit_U=mean,eligible=len(rows)==12 and active>=4 and groups and distinct)
            tr.dump(folder/'selection_evidence.json',result);candidates.append(result)
        eligible=[r for r in candidates if r['eligible']]
        selected=max(eligible,key=lambda x:(x['active'],x['mean_profit_U'])) if eligible else None
        tr.dump(a.out/'selected_recipe.json',dict(selected=selected,candidates=candidates,pilot_updates_discarded=True))
        if selected is None:
            tr.dump(a.out/'complete.json',dict(status='ADAPTATION_TRAINING_NOT_PASSED_NO_ELIGIBLE_REPAIR',elapsed_s=time.monotonic()-start));return
        variant=selected['recipe'];folder=a.out/'acceptance';folder.mkdir();policy,opt=warm(variant);cursor=0;rows=[];proof={}
        newidentity=dict(identity,method='CaDA',repair_recipe=variant,warm_start_parent_sha256=tr.sha(a.parent),parent_cursor=456,
            new_acceptance_updates=456,recipe=recipe,seed=1000,source=parent['numerical_parent_source'],
            runtime_sha256=tr.sha(rt.__file__),controller_sha256=tr.sha(__file__),validation_allowed=False,formal_test_enabled=False)
        tr.dump(folder/'sealed_plan.json',newidentity)
        rt.fixed_panel(policy,cursor,folder/'train_panel_before.json',deadline)
        with (folder/'training.jsonl').open('x',encoding='utf-8',buffering=1) as f:
            while cursor<456:
                if stop[0] or remaining()<90:
                    rt.save_checkpoint(folder/'timeout.pt',policy,opt,cursor,newidentity,order)
                    tr.dump(a.out/'complete.json',dict(status='INCOMPLETE_NO_VALIDATION',cursor=cursor));return
                if cursor==1:
                    saved=torch.load(folder/'interrupt_step1.pt',map_location='cpu',weights_only=False)
                    policy,opt,proof,_=rt.next_update_proof(saved,'CaDA',variant,recipe,panel[order[cursor]])
                    tr.dump(folder/'next_update_resume.json',proof)
                item=panel[order[cursor]];row=tr.one_update(policy,opt,item,detail=item['case']=='r101')
                cursor+=1;row.update(method='CaDA',update=cursor,epoch=(cursor-1)//228+1,repair_recipe=variant,
                    elapsed_s=time.monotonic()-start)
                rows.append(row);f.write(json.dumps(row,allow_nan=False)+'\n')
                if cursor==1:rt.save_checkpoint(folder/'interrupt_step1.pt',policy,opt,cursor,newidentity,order)
                if cursor%25==0:
                    rt.save_checkpoint(folder/'recovery.pt',policy,opt,cursor,newidentity,order)
                    tr.dump(a.out/'progress.json',dict(cursor=cursor,epochs=cursor/228,elapsed_s=time.monotonic()-start))
            rt.save_checkpoint(folder/'epoch2.pt',policy,opt,cursor,newidentity,order)
        rt.fixed_panel(policy,cursor,folder/'train_panel_after.json',deadline)
        outcome=tr.acceptance(rows,proof);outcome.update(elapsed_s=time.monotonic()-start,validation_allowed=False,freeze_after=verify_research_freeze())
        tr.dump(folder/'acceptance.json',outcome)
        from review_train_acceptance_stage3 import review
        result=review('CaDA',folder)
        tr.dump(a.out/'complete.json',dict(status='TWO_EPOCHS_PASSED_TRAIN_ONLY' if result['passed'] else 'ADAPTATION_TRAINING_NOT_PASSED',
            recipe=variant,cursor=456,elapsed_s=time.monotonic()-start,validation_allowed=False))
    except BaseException as e:
        tr.dump(a.out/'failure.json',dict(error=type(e).__name__+': '+str(e),traceback=traceback.format_exc(),elapsed_s=time.monotonic()-start))
        raise
    finally:
        tr.dump(a.out/'resource_accounting.json',dict(elapsed_s=time.monotonic()-start,hard_limit_s=min(a.seconds,7200),
            total_budget_includes_diagnosis=True,validation_allowed=False,formal_test_enabled=False))
        context.__exit__(None,None,None)


if __name__=='__main__':main()
