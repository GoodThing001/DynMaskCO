"""Stage3, at most 28800 NEW seconds, immutable v2 updates, exact saved cursor."""
import argparse
import copy
import importlib.metadata as md
import json
import os
from pathlib import Path
import random
import signal
import sys
import time
import traceback

def main():
    p=argparse.ArgumentParser(description=__doc__)
    for name in ['method','resume','out','acceptance-proof','plan']:p.add_argument('--'+name,required=True)
    p.add_argument('--cpu',type=int,required=True);a=p.parse_args()
    start=time.monotonic();deadline=start+28800
    os.environ.update(CUDA_VISIBLE_DEVICES='',JAX_PLATFORMS='cpu',PYTHONDONTWRITEBYTECODE='1')
    for k in ['OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','MKL_NUM_THREADS','NUMEXPR_NUM_THREADS']:os.environ[k]='1'
    import psutil
    psutil.Process().cpu_affinity([a.cpu])
    import torch
    torch.set_num_threads(1);torch.set_num_interop_threads(1);torch.use_deterministic_algorithms(True)
    sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
    from project_paths import configure_imports,WORKSPACE_ROOT as ROOT
    configure_imports(('comparison_methods_v2','comparison_methods','static_profit'))
    from comparison_stage3_scope import activate
    access,context,cases=activate(ROOT)
    from train_v2 import SCHEMA,sha,dump,load_checkpoint,checkpoint,optimizer_for,resume_next_update,one_update,rng_state,restore_rng,exact_equal
    import train_v2
    from policy_v2 import Policy
    from environment_v2 import training_panel,task_for,rollout
    from profit_core import verify_research_freeze
    out=Path(a.out);out.mkdir(parents=True,exist_ok=False);parent=Path(a.resume)
    plan=json.loads(Path(a.plan).read_text());entry=next(x for x in plan['cpu_resume'] if x['method']==a.method)
    if sha(parent)!=entry['sha256']:raise ValueError('Parent SHA differs')
    incoming=torch.load(parent,map_location='cpu',weights_only=False)
    cursor=incoming['cursor'];order=incoming['order'];identity=copy.deepcopy(incoming['identity'])
    if incoming.get('schema')!=SCHEMA or incoming['method']!=a.method or cursor!=entry['saved_cursor']:raise ValueError('Parent internal cursor/schema/method differs')
    for relative,digest in identity['source'].items():
        if sha(ROOT/relative)!=digest:raise ValueError('Pinned numeric source differs: '+relative)
    for name,version in identity['dependencies'].items():
        if version is not None and md.version(name)!=version:raise ValueError('Dependency differs: '+name)
    accepted=json.loads(Path(a.acceptance_proof).read_text())
    if not accepted['passed'] or accepted['method']!=a.method or not accepted['next_update_resume']['passed'] or accepted['checkpoint_sha256']!=identity['acceptance_checkpoint_sha256']:raise ValueError('Original condition-wise acceptance not bound')
    panel=training_panel();assert panel==identity['training_panel'] and {x['case'] for x in panel}==set(cases)
    reconstructed=[]
    for epoch in range(50):
        indices=list(range(228));random.Random(1000+epoch).shuffle(indices);reconstructed.extend(indices)
    assert reconstructed==order and len(order)==11400
    train_v2.RECIPES[a.method]=copy.deepcopy(identity['recipe'])
    identity.update(phase='stage3-cpu-resume',hard_limit_s=28800,affinity=[a.cpu],command=[sys.executable,'-B',*sys.argv],
        branch='run04_cpu_resume/'+a.method,parent_checkpoint_sha256=sha(parent),parent_cursor=cursor,
        old_logged_tail_not_counted=entry['uncheckpointed_tail'],stage3_controller_sha256=sha(__file__),stage3_plan_sha256=sha(a.plan),
        current_access_guard_sha256=sha(Path(__file__).with_name('current_experiment_scope.py')),formal_test_enabled=False)
    dump(out/'identity.json',identity);dump(out/'sealed_plan.json',dict(epoch20=4560,epoch50=11400,validation_checkpoint='epoch50.pt',seconds=28800,parent_checkpoint_sha256=sha(parent),source=identity['source'],controller_sha256=sha(__file__),created_before_training=True,early_checkpoint_validation_forbidden=True,degeneration_gate=dict(window=228,zero_advantage_fraction_above=.90,positive_gradient_batches_below=12)))
    dump(out/'freeze_before.json',verify_research_freeze())
    policy=Policy(a.method,torch.device('cpu'));optimizer=optimizer_for(policy)
    restored,saved=load_checkpoint(parent,policy,optimizer,identity);assert restored==cursor and saved==order
    dump(out/'parent_loaded.json',dict(cursor=cursor,order_sha256=__import__('hashlib').sha256(json.dumps(order).encode()).hexdigest(),model_buffers=True,optimizer_moments_steps=True,rng=True,source_files=len(identity['source']),parent_sha256=sha(parent),dependencies=identity['dependencies']))
    stop=[False]
    def interrupt(signum,frame):stop[0]=True
    signal.signal(signal.SIGINT,interrupt);signal.signal(signal.SIGTERM,interrupt)
    def save(name):checkpoint(out/(name+'.pt'),policy,optimizer,cursor,order,identity)
    def fixed(name):
        before=rng_state();model=copy.deepcopy(policy.state_dict());mode=policy.training;records=[]
        try:
            # Fixed diagnostic stream, never advances the continuation RNG.
            random.seed(73001);__import__('numpy').random.seed(73001);torch.manual_seed(73001);policy.eval()
            with torch.no_grad():
                for item in panel:
                    if item['case']!='r101':continue
                    if stop[0] or time.monotonic()>deadline-90:raise TimeoutError('No diagnostic budget remains')
                    task=task_for(item['case'],item['condition']);initial=task.initial();base=task.evaluate(initial,audit=True)
                    rr,ss,_,dd=rollout(policy,task,starts=4,sample=False)
                    sr,sc,_,sd=rollout(policy,task,starts=4,sample=True)
                    records.append(dict(item=item,greedy_routes=rr,greedy_scores=ss,sampled_routes=sr,sampled_scores=sc,initial_routes=initial,initial_score=base,greedy_minus_initial_U=max(x['net_benefit_U'] for x in ss)-base['net_benefit_U'],sampled_mean_minus_initial_U=sum(x['net_benefit_U'] for x in sc)/4-base['net_benefit_U']))
            dump(out/name,dict(cursor=cursor,records=records,train_only=True,diagnostic_seed=73001))
        finally:
            policy.load_state_dict(model,strict=True);policy.train(mode);restore_rng(before)
            assert exact_equal(before,rng_state()) and exact_equal(model,policy.state_dict())
    rows=[]
    try:
        before_rng=copy.deepcopy(incoming['rng'])
        _,_,_,proof=resume_next_update(parent,policy,optimizer,panel[order[cursor]],identity)
        # The probe executes two updates; both are discarded before real training.
        restored,saved=load_checkpoint(parent,policy,optimizer,identity)
        assert restored==cursor and exact_equal(before_rng,rng_state()) and exact_equal(incoming['model'],policy.state_dict()) and exact_equal(incoming['optimizer'],optimizer.state_dict())
        proof.update(probe_updates_discarded=True,formal_cursor_after_probe=cursor,restored_rng_before_training=True)
        dump(out/'next_update_resume.json',proof)
        fixed('train_panel_before.json')
        with (out/'training.jsonl').open('x',encoding='utf-8',buffering=1) as history:
            while cursor<11400:
                if stop[0] or time.monotonic()>deadline-90:
                    save('timeout');dump(out/'timeout.json',dict(cursor=cursor,elapsed_s=time.monotonic()-start,status='INCOMPLETE_NO_VALIDATION',formal_test_enabled=False));return
                item=panel[order[cursor]];row=one_update(policy,optimizer,item,detail=item['case']=='r101')
                cursor+=1;row.update(method=a.method,update=cursor,epoch=(cursor-1)//228+1,elapsed_s=time.monotonic()-start,branch=identity['branch'],parent_sha256=sha(parent))
                history.write(json.dumps(row,ensure_ascii=False,allow_nan=False)+'\n');rows.append(row)
                if cursor%25==0:
                    save('recovery');dump(out/'progress.json',dict(update=cursor,epoch=cursor/228,new_updates=cursor-entry['saved_cursor'],elapsed_s=time.monotonic()-start,gradient=row['diagnostic']['policy_grad_norm_before_clipping_and_weight_decay']))
                if cursor==4560:save('epoch20');fixed('train_panel_epoch20.json')
                if len(rows)>=228:
                    d=[r['diagnostic'] for r in rows[-228:] if r['diagnostic']['multi_choice_states']>0]
                    zero=sum(x['advantage_abs_mean']<=1e-10 for x in d)/max(1,len(d));active=sum(x['policy_grad_norm_before_clipping_and_weight_decay']>1e-10 for x in d)
                    if len(d)==228 and zero>.90 and active<12:
                        save('degenerate');dump(out/'degeneration_stop.json',dict(cursor=cursor,zero_advantage_fraction=zero,active=active,window=228,elapsed_s=time.monotonic()-start));return
            save('epoch50');fixed('train_panel_epoch50.json')
        from train_v2 import acceptance
        outcome=acceptance(rows[-456:],proof);outcome.update(complete_train_tasks=cursor,completed_epochs=50,checkpoint_sha256=sha(out/'epoch50.pt'),elapsed_s=time.monotonic()-start,new_updates=cursor-entry['saved_cursor'],freeze_after=verify_research_freeze())
        dump(out/'training50_complete.json',outcome)
        # Existing six-condition criteria, with the original immutable reviewer.
        from review_train_acceptance_stage3 import review
        review(a.method,out,extended=True)
    except BaseException as e:
        save('failure_checkpoint');dump(out/'failure.json',dict(cursor=cursor,error=type(e).__name__+': '+str(e),traceback=traceback.format_exc(),elapsed_s=time.monotonic()-start,validation_accessed=False));raise
    finally:
        dump(out/'resource_accounting.json',dict(parent_cursor=entry['saved_cursor'],saved_cursor=cursor,new_updates=cursor-entry['saved_cursor'],new_stage_elapsed_s=time.monotonic()-start,hard_limit_s=28800,historical_logged_updates=entry['last_logged_update'],discarded_historical_tail=entry['uncheckpointed_tail'],formal_test_enabled=False));context.__exit__(None,None,None)

if __name__=='__main__':main()
