"""Versioned continuation controller over the sealed v2 numerical trainer.

Any exact cursor can resume; the policy/optimizer/update functions stay pinned.
This controller also saves safely on sustained train-only degeneracy or timeout.
"""
import argparse
import copy
import hashlib
import json
import os
from pathlib import Path
import random
import sys
import time
import traceback
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
from project_paths import configure_imports,WORKSPACE_ROOT as ROOT
configure_imports(('comparison_methods_v2','comparison_methods','static_profit'))

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--method',required=True);p.add_argument('--resume',type=Path,required=True)
    p.add_argument('--out',type=Path,required=True);p.add_argument('--cpu',type=int,required=True)
    p.add_argument('--seconds',type=float,required=True);p.add_argument('--acceptance-proof',type=Path,required=True)
    a=p.parse_args()
    for k in ['OMP_NUM_THREADS','MKL_NUM_THREADS','OPENBLAS_NUM_THREADS','NUMEXPR_NUM_THREADS']:os.environ[k]='1'
    os.environ.update(PYTHONDONTWRITEBYTECODE='1',CUDA_VISIBLE_DEVICES='',JAX_PLATFORMS='cpu')
    import psutil
    psutil.Process().cpu_affinity([a.cpu])
    import torch
    import numpy as np
    torch.set_num_threads(1);torch.set_num_interop_threads(1);torch.use_deterministic_algorithms(True)
    from train_v2 import (SCHEMA,sha,dump,source_identity,optimizer_for,checkpoint,load_checkpoint,
        resume_next_update,one_update,acceptance)
    from environment_v2 import training_panel,task_for,rollout
    from policy_v2 import Policy
    from profit_core import verify_research_freeze
    incoming=torch.load(a.resume,map_location='cpu',weights_only=False)
    if incoming.get('schema')!=SCHEMA or incoming['method']!=a.method:raise ValueError('No v1/incompatible warm-start resume')
    for relative,digest in incoming['identity']['source'].items():
        if sha(ROOT/relative)!=digest:raise ValueError('Use the pinned numerical source snapshot for exact resume: '+relative)
    # Optimizer type is part of the incoming pinned recipe (CaDA v2a is
    # AdamW; its abandoned Adam pilot is a different, incompatible identity).
    import train_v2
    train_v2.RECIPES[a.method]=copy.deepcopy(incoming['identity']['recipe'])
    accepted=json.loads(a.acceptance_proof.read_text(encoding='utf-8'))
    if not accepted['passed'] or not accepted['coverage_228_each_twice'] or not accepted['next_update_resume']['passed']:
        raise ValueError('Complete passed train-only acceptance proof required')
    if accepted.get('method')!=a.method:raise ValueError('Acceptance proof belongs to another method')
    acceptance_checkpoint=incoming['identity'].get('acceptance_checkpoint_sha256',sha(a.resume) if incoming['cursor']==456 else None)
    if accepted['checkpoint_sha256']!=acceptance_checkpoint:raise ValueError('Acceptance proof is not bound to the original two-epoch checkpoint')
    if not 456<=incoming['cursor']<11400:raise ValueError('Resume cursor must be after complete 2 epochs and before epoch50')
    panel=training_panel();order=incoming['order'];cursor=incoming['cursor']
    if panel!=incoming['identity']['training_panel']:raise ValueError('Training inputs changed')
    # Build a continuous history through the exact saved cursor; later records
    # after a recovery checkpoint remain evidence but are not replayed as updates.
    previous=a.resume.parent/'history_sources.json'
    sources=json.loads(previous.read_text(encoding='utf-8')) if previous.exists() else [str(a.resume.parent/'training.jsonl')]
    local_history=str(a.resume.parent/'training.jsonl')
    if local_history not in sources:sources.append(local_history)
    prefix={}
    for source in sources:
        with Path(source).open(encoding='utf-8') as f:
            for line in f:
                r=json.loads(line)
                if r['update']<=cursor:
                    if r['update'] in prefix and prefix[r['update']]!=r:raise ValueError('Conflicting history branches')
                    prefix[r['update']]=r
    if sorted(prefix)!=list(range(1,cursor+1)):raise ValueError('Missing exact-cursor training history')
    rows=[prefix[i] for i in range(1,cursor+1)]
    for r in rows:
        item=panel[order[r['update']-1]]
        if r['case']['case']!=item['case'] or r['case']['condition']!=item['condition']:raise ValueError('Saved order/cursor history mismatch')
    a.out.mkdir(parents=True,exist_ok=False)
    identity=copy.deepcopy(incoming['identity'])
    identity.update(phase='train50',command=[sys.executable,'-B',*sys.argv],backend='cpu',affinity=[a.cpu],
        acceptance_checkpoint_sha256=acceptance_checkpoint,acceptance_proof_sha256=sha(a.acceptance_proof),
        continuation_controller=dict(version='v2-controller-r1',sha256=sha(__file__),parent_checkpoint_sha256=sha(a.resume),
            numeric_source_unchanged=True,checkpoint_cursor=cursor),hard_limit_s=min(a.seconds,14400))
    dump(a.out/'identity.json',identity);dump(a.out/'history_sources.json',sources)
    dump(a.out/'sealed_plan.json',dict(epoch20=4560,epoch50=11400,validation_checkpoint='epoch50.pt',
        seconds=identity['hard_limit_s'],parent_checkpoint_sha256=sha(a.resume),source=identity['source'],
        controller_sha256=sha(__file__),created_before_training=True,early_checkpoint_validation_forbidden=True,
        fixed_train_panel=[x for x in panel if x['case']=='r101'],
        degeneration_gate=dict(window=228,zero_advantage_fraction_above=.90,positive_gradient_batches_below=12)))
    start=time.perf_counter();first=True
    try:
        policy=Policy(a.method,torch.device('cpu'));optimizer=optimizer_for(policy)
        restored,saved_order=load_checkpoint(a.resume,policy,optimizer,identity)
        if restored!=cursor or saved_order!=order:raise ValueError('Exact cursor/order not restored')
        with (a.out/'training.jsonl').open('x',encoding='utf-8',buffering=1) as history:
            while cursor<11400:
                if time.perf_counter()-start>=identity['hard_limit_s']:
                    checkpoint(a.out/'timeout.pt',policy,optimizer,cursor,order,identity)
                    dump(a.out/'timeout.json',dict(cursor=cursor,completed_epochs=cursor/228,elapsed_s=time.perf_counter()-start,
                        checkpoint_sha256=sha(a.out/'timeout.pt'),status='INCOMPLETE_NO_VALIDATION',outer_test_enabled=False));return
                item=panel[order[cursor]]
                if first:
                    policy,optimizer,row,resume_report=resume_next_update(a.resume,policy,optimizer,item,identity)
                    dump(a.out/'next_update_resume.json',resume_report);first=False
                else:row=one_update(policy,optimizer,item,detail=item['case']=='r101')
                cursor+=1;row.update(method=a.method,update=cursor,epoch=(cursor-1)//228+1,elapsed_s=time.perf_counter()-start)
                history.write(json.dumps(row,ensure_ascii=False,allow_nan=False)+'\n');rows.append(row)
                if cursor%25==0:
                    checkpoint(a.out/'recovery.pt',policy,optimizer,cursor,order,identity)
                    dump(a.out/'progress.json',dict(update=cursor,epoch=cursor/228,elapsed_s=time.perf_counter()-start,
                        last_case=item,gradient=row['diagnostic']['policy_grad_norm_before_clipping_and_weight_decay']))
                if cursor in [4560,11400]:
                    checkpoint(a.out/('epoch'+str(cursor//228)+'.pt'),policy,optimizer,cursor,order,identity)
                    fixed=[];policy.eval()
                    with torch.no_grad():
                        for x in panel:
                            if x['case']!='r101':continue
                            rs,sc,_,di=rollout(policy,task_for(x['case'],x['condition']),starts=4,sample=False)
                            fixed.append(dict(item=x,routes=rs,scores=sc,diagnostic=di))
                    dump(a.out/('train_panel_epoch'+str(cursor//228)+'.json'),fixed)
                # Stop a newly collapsed policy instead of burning the rest of
                # the time budget on zero score-function updates/weight decay.
                if cursor>=incoming['cursor']+228:
                    recent=[r['diagnostic'] for r in rows[-228:] if r['diagnostic']['multi_choice_states']>0]
                    zero=sum(d['advantage_abs_mean']<=1e-10 for d in recent)/max(1,len(recent))
                    active=sum(d['policy_grad_norm_before_clipping_and_weight_decay']>1e-10 for d in recent)
                    if len(recent)==228 and zero>.90 and active<12:
                        checkpoint(a.out/'degenerate.pt',policy,optimizer,cursor,order,identity)
                        dump(a.out/'degeneration_stop.json',dict(cursor=cursor,elapsed_s=time.perf_counter()-start,
                            zero_advantage_fraction=zero,positive_gradient_batches=active,window=228,
                            status='STOP_TRAIN_DEGENERATE_NO_VALIDATION',checkpoint_sha256=sha(a.out/'degenerate.pt')));return
        outcome=acceptance(rows[-456:],dict(passed=True,continuation_next_update_exact=True))
        outcome.update(complete_train_tasks=cursor,completed_epochs=50,checkpoint_sha256=sha(a.out/'epoch50.pt'),
            elapsed_s=time.perf_counter()-start,freeze_after=verify_research_freeze())
        dump(a.out/'training50_complete.json',outcome)
    except Exception as e:
        dump(a.out/'failure.json',dict(error=type(e).__name__+': '+str(e),traceback=traceback.format_exc(),cursor=cursor,
            elapsed_s=time.perf_counter()-start,validation_accessed=False,outer_test_enabled=False));raise

if __name__=='__main__':main()
