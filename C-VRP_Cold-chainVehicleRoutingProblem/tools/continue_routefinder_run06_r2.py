"""Exact continuation of the accepted encoding-unit-RMS RouteFinder branch."""
import argparse
import copy
import datetime as dt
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
    ap.add_argument('--cpu',type=int,required=True);ap.add_argument('--seconds',type=float,default=28800)
    ap.add_argument('--absolute-deadline',required=True)
    a=ap.parse_args();start=time.monotonic();deadline=start+min(a.seconds,28800)
    deadline=min(deadline,start+dt.datetime.fromisoformat(a.absolute_deadline).timestamp()-time.time())
    import comparison_run06_runtime_r2 as rt
    root,context,cases=rt.initialize(a.cpu)
    import torch
    import train_v2 as tr
    from environment_v2 import training_panel
    from profit_core import verify_research_freeze
    a.out.mkdir(parents=True,exist_ok=False);cursor=456;policy=opt=None;stop=[False]
    signal.signal(signal.SIGINT,lambda s,f:stop.__setitem__(0,True))
    signal.signal(signal.SIGTERM,lambda s,f:stop.__setitem__(0,True))
    try:
        parent,original,panel,order=rt.bind_parent(a.parent,a.original_parent,a.parent_history,
            'ba28ec2e10f5f527ab30dafbbac16c3f85352f772c44a6db6a85d9d185be4a85')
        if parent['method']!='RouteFinder' or parent['recipe']!='encoding_unit_rms':raise ValueError('wrong repair')
        if panel!=training_panel() or {x['case'] for x in panel}!=set(cases):raise ValueError('train panel drift')
        for name,sha in parent['numerical_parent_source'].items():
            if tr.sha(root/name)!=sha:raise ValueError('pinned numerical source drift: '+name)
        if not json.loads(a.parent.with_name('train_acceptance_review.json').read_text())['passed']:
            raise ValueError('parent condition gate failed')
        recipe=original['recipe']
        identity=dict(original,phase='run06-routefinder-encoding-unit-rms-continuation',
            repair_recipe='encoding_unit_rms',parent_cursor=456,parent_checkpoint_sha256=tr.sha(a.parent),
            command=[sys.executable,'-B',*sys.argv],backend='cpu',affinity=[a.cpu],hard_limit_s=min(a.seconds,28800),
            controller_sha256=tr.sha(__file__),runtime_sha256=tr.sha(rt.__file__),original_order_bound_to_456_records=True,
            actual_dependencies={k:md.version(k) for k in ('torch','numpy','tensordict','rl4co')},formal_test_enabled=False)
        tr.dump(a.out/'identity.json',identity);tr.dump(a.out/'order.json',order)
        tr.dump(a.out/'freeze_before.json',verify_research_freeze())
        tr.dump(a.out/'sealed_plan.json',dict(parent_cursor=456,target_cursor=11400,epochs=[20,50],
            validation_checkpoint='epoch50.pt',seconds=min(a.seconds,28800),starts=4,recipe=recipe,
            numerical_repair='encoding_unit_rms',window=228,stop_if_zero_advantage_above=.90,
            positive_gradient_minimum=12,condition_failure_consecutive_epochs=2,early_checkpoint_validation=False))
        policy,opt,proof,probe=rt.next_update_proof(parent,'RouteFinder','encoding_unit_rms',recipe,panel[order[456]],a.out)
        proof['parent_checkpoint_sha256']=tr.sha(a.parent)
        tr.dump(a.out/'next_update_resume.json',proof)
        tr.dump(a.out/'restore_probe_routes.json',probe)
        rt.fixed_panel(policy,cursor,a.out/'train_panel_before.json',deadline)
        rows=[];failed_epochs=0
        def save(name):rt.save_checkpoint(a.out/(name+'.pt'),policy,opt,cursor,identity,order)
        with (a.out/'training.jsonl').open('x',encoding='utf-8',buffering=1) as f:
            while cursor<11400:
                if stop[0] or time.monotonic()>deadline-90:
                    save('timeout');tr.dump(a.out/'timeout.json',dict(cursor=cursor,status='INCOMPLETE_NO_VALIDATION'));return
                item=panel[order[cursor]];row=tr.one_update(policy,opt,item,detail=item['case']=='r101')
                cursor+=1;row.update(method='RouteFinder',update=cursor,epoch=(cursor-1)//228+1,
                    elapsed_s=time.monotonic()-start,repair_recipe='encoding_unit_rms',parent_sha256=identity['parent_checkpoint_sha256'])
                rows.append(row);f.write(json.dumps(row,allow_nan=False)+'\n')
                if cursor%25==0:
                    save('recovery');tr.dump(a.out/'progress.json',dict(cursor=cursor,epochs=cursor/228,
                        elapsed_s=time.monotonic()-start,new_updates=cursor-456))
                if len(rows)>=228:
                    last=rows[-228:];active=sum(r['diagnostic']['policy_grad_norm_before_clipping_and_weight_decay']>1e-10 for r in last)
                    zero=sum(r['diagnostic']['advantage_abs_mean']<=1e-10 for r in last)/228
                    if zero>.90 and active<12:
                        save('degenerate');tr.dump(a.out/'degeneration_stop.json',dict(cursor=cursor,window=228,active=active,zero_advantage_fraction=zero));return
                if cursor%228==0:
                    epoch=cursor//228;cells={}
                    for r in rows[-228:]:
                        key=json.dumps(r['case']['condition'],sort_keys=True);cells.setdefault(key,[]).append(r)
                    bad=[]
                    for key,rs in cells.items():
                        ds=[r['diagnostic'] for r in rs]
                        if sum(d['policy_grad_norm_before_clipping_and_weight_decay']>1e-10 for d in ds)<2 or any(
                            any(g in d['gradient_groups'] for d in ds) and not any(d['gradient_groups'].get(g,{}).get('norm_before_weight_decay',0)>1e-10 for d in ds)
                            for g in ('encoder_or_gnn','decoder','prompt')):bad.append(key)
                    failed_epochs=failed_epochs+1 if bad else 0
                    tr.dump(a.out/'epoch_status.json',dict(cursor=cursor,epoch=epoch,failed_conditions=bad,
                        consecutive_failed_epochs=failed_epochs,active=active,zero_advantage_fraction=zero))
                    print(json.dumps(dict(epoch=epoch,cursor=cursor,active=active,elapsed_s=time.monotonic()-start)),flush=True)
                    if failed_epochs>=2:
                        save('degenerate');tr.dump(a.out/'degeneration_stop.json',dict(cursor=cursor,failed_conditions=bad,consecutive_epochs=2));return
                    if epoch in (20,50):save('epoch'+str(epoch));rt.fixed_panel(policy,cursor,a.out/f'train_panel_epoch{epoch}.json',deadline)
            outcome=tr.acceptance(rows[-456:],proof)
            outcome.update(complete_train_tasks=cursor,completed_epochs=50,checkpoint_sha256=tr.sha(a.out/'epoch50.pt'),
                elapsed_s=time.monotonic()-start,new_updates=cursor-456,freeze_after=verify_research_freeze())
            tr.dump(a.out/'training50_complete.json',outcome)
            from review_train_acceptance_stage3 import review
            review('RouteFinder',a.out,extended=True)
    except BaseException as e:
        if policy is not None:rt.save_checkpoint(a.out/'failure_checkpoint.pt',policy,opt,cursor,locals().get('identity'),locals().get('order'))
        tr.dump(a.out/'failure.json',dict(cursor=cursor,error=type(e).__name__+': '+str(e),traceback=traceback.format_exc()))
        raise
    finally:
        tr.dump(a.out/'resource_accounting.json',dict(parent_cursor=456,cursor=cursor,new_updates=cursor-456,
            elapsed_s=time.monotonic()-start,hard_limit_s=min(a.seconds,28800),formal_test_enabled=False))
        context.__exit__(None,None,None)


if __name__=='__main__':main()
