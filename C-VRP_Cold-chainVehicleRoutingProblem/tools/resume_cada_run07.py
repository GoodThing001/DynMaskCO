"""Continue the selected CaDA repair from its saved first acceptance update."""
import argparse
import copy
import datetime as dt
import json
from pathlib import Path
import signal
import sys
import time
import traceback


def main():
    ap=argparse.ArgumentParser()
    for name in ['resume','prior','out']:ap.add_argument('--'+name,type=Path,required=True)
    ap.add_argument('--cpu',type=int,required=True);ap.add_argument('--seconds',type=float,required=True)
    ap.add_argument('--absolute-deadline',required=True)
    a=ap.parse_args();start=time.monotonic();deadline=start+min(a.seconds,7200);stop=[False]
    deadline=min(deadline,start+dt.datetime.fromisoformat(a.absolute_deadline).timestamp()-time.time())
    import comparison_run06_runtime_r2 as rt
    root,context,cases=rt.initialize(a.cpu)
    import torch
    import train_v2 as tr
    from environment_v2 import training_panel
    from profit_core import verify_research_freeze
    signal.signal(signal.SIGINT,lambda s,f:stop.__setitem__(0,True))
    signal.signal(signal.SIGTERM,lambda s,f:stop.__setitem__(0,True))
    a.out.mkdir(parents=True,exist_ok=False);policy=opt=None;cursor=1
    try:
        if tr.sha(a.resume)!='58805001ed576190251b8ca359bcdfa2da32ab07c18dad32267c04bff0449f47':raise ValueError('Saved acceptance checkpoint differs')
        parent=torch.load(a.resume,map_location='cpu',weights_only=False)
        if parent['cursor']!=1 or parent['method']!='CaDA' or parent['recipe']!='legal_center':raise ValueError('Wrong saved acceptance state')
        prior=[json.loads(s) for s in (a.prior/'training.jsonl').read_text().splitlines()]
        if len(prior)!=1 or prior[0]['update']!=1:raise ValueError('Saved acceptance history differs')
        identity=parent['identity'];order=parent['order'];panel=identity['training_panel'];recipe=identity['recipe']
        if panel!=training_panel():raise ValueError('Original train panel differs')
        for n,h in identity['source'].items():
            if tr.sha(root/n)!=h:raise ValueError('Pinned numerical source differs: '+n)
        selection=json.loads((a.prior.parent/'selected_recipe.json').read_text())
        if selection['selected']['recipe']!='legal_center':raise ValueError('No original selection binding')
        identity=dict(identity,phase='run07-cada-acceptance',controller_sha256=tr.sha(__file__),runtime_sha256=tr.sha(rt.__file__),
            resume_checkpoint_sha256=tr.sha(a.resume),resume_acceptance_cursor=1,prior_compute_s=json.loads((a.prior.parent/'resource_accounting.json').read_text())['elapsed_s'],
            command=[sys.executable,'-B',*sys.argv],additional_repair_recipes=0,formal_test_enabled=False)
        tr.dump(a.out/'identity.json',identity);tr.dump(a.out/'freeze_before.json',verify_research_freeze())
        tr.dump(a.out/'sealed_plan.json',dict(identity,target=456,seconds=a.seconds))
        tr.dump(a.out/'inherited_step1.json',prior[0])
        policy,opt,proof,probe=rt.next_update_proof(parent,'CaDA','legal_center',recipe,panel[order[1]],a.out)
        tr.dump(a.out/'next_update_resume.json',proof);tr.dump(a.out/'restore_probe_routes.json',probe)
        rt.fixed_panel(policy,cursor,a.out/'train_panel_before.json',deadline)
        rows=list(prior)
        with (a.out/'training.jsonl').open('x',encoding='utf-8',buffering=1) as f:
            f.write(json.dumps(prior[0],allow_nan=False)+'\n')
            while cursor<456:
                if stop[0] or time.monotonic()>deadline-90:
                    rt.save_checkpoint(a.out/'timeout.pt',policy,opt,cursor,identity,order)
                    tr.dump(a.out/'complete.json',dict(status='INCOMPLETE_NO_VALIDATION',cursor=cursor));return
                item=panel[order[cursor]];row=tr.one_update(policy,opt,item,detail=item['case']=='r101')
                cursor+=1;row.update(method='CaDA',update=cursor,epoch=(cursor-1)//228+1,repair_recipe='legal_center',
                    elapsed_s=time.monotonic()-start,continued_from_actual_acceptance_step1=True)
                print(json.dumps(dict(cursor=cursor,epoch=row['epoch'],elapsed_s=row['elapsed_s'])),flush=True)
                rows.append(row);f.write(json.dumps(row,allow_nan=False)+'\n')
                if cursor==228:rt.save_checkpoint(a.out/'epoch1.pt',policy,opt,cursor,identity,order)
                if cursor%25==0 or cursor%228==0:
                    rt.save_checkpoint(a.out/'recovery.pt',policy,opt,cursor,identity,order)
                    tr.dump(a.out/'progress.json',dict(cursor=cursor,epochs=cursor/228,elapsed_s=time.monotonic()-start))
            rt.save_checkpoint(a.out/'epoch2.pt',policy,opt,cursor,identity,order)
        rt.fixed_panel(policy,cursor,a.out/'train_panel_after.json',deadline)
        outcome=tr.acceptance(rows,proof);outcome.update(elapsed_s=time.monotonic()-start,validation_allowed=False,freeze_after=verify_research_freeze())
        tr.dump(a.out/'acceptance.json',outcome)
        from review_train_acceptance_stage3 import review
        result=review('CaDA',a.out)
        tr.dump(a.out/'complete.json',dict(status='TWO_EPOCHS_PASSED_TRAIN_ONLY' if result['passed'] else 'ADAPTATION_TRAINING_NOT_PASSED',
            recipe='legal_center',cursor=456,validation_allowed=False))
    except BaseException as e:
        if policy is not None:rt.save_checkpoint(a.out/'failure_checkpoint.pt',policy,opt,cursor,identity,order)
        tr.dump(a.out/'failure.json',dict(cursor=cursor,error=type(e).__name__+': '+str(e),traceback=traceback.format_exc()));raise
    finally:
        tr.dump(a.out/'resource_accounting.json',dict(cursor=cursor,new_updates=cursor-1,elapsed_s=time.monotonic()-start,
            hard_limit_s=a.seconds,formal_test_enabled=False,validation_allowed=False))
        context.__exit__(None,None,None)


if __name__=='__main__':main()
