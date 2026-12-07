"""Independent CUDA multi-trajectory experiments over pinned v2 algorithms.

No CPU checkpoint is presented as an exact CUDA continuation. More trajectories
change the training recipe and are recorded as a separate train-only experiment.
"""
import argparse
import copy
import datetime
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
    p.add_argument('--method',choices=['AttentionModel','POMO','DeepACO'],required=True)
    p.add_argument('--out',type=Path,required=True);p.add_argument('--cpu',type=int,required=True)
    p.add_argument('--starts',type=int,default=16);p.add_argument('--seconds',type=float,required=True)
    p.add_argument('--deadline-utc',required=True);p.add_argument('--seed',type=int,default=1000)
    a=p.parse_args()
    if a.starts not in [16,32]:raise ValueError('Only preregistered trajectory batches 16/32')
    os.environ.update(PYTHONDONTWRITEBYTECODE='1',JAX_PLATFORMS='cpu',CUBLAS_WORKSPACE_CONFIG=':4096:8')
    for k in ['OMP_NUM_THREADS','MKL_NUM_THREADS','OPENBLAS_NUM_THREADS','NUMEXPR_NUM_THREADS']:os.environ[k]='1'
    if not os.environ.get('CUDA_VISIBLE_DEVICES'):raise ValueError('Select the one owned GPU before importing Torch')
    import psutil
    psutil.Process().cpu_affinity([a.cpu])
    import torch
    import numpy as np
    if not torch.cuda.is_available():raise RuntimeError('This experiment requires real CUDA')
    torch.set_num_threads(1);torch.set_num_interop_threads(1)
    torch.use_deterministic_algorithms(True)
    torch.backends.cuda.matmul.allow_tf32=False;torch.backends.cudnn.allow_tf32=False
    torch.cuda.set_device(0);torch.cuda.set_per_process_memory_fraction(.27,0)
    sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
    from project_paths import configure_imports,WORKSPACE_ROOT as ROOT
    configure_imports(('comparison_methods_v2','comparison_methods','static_profit'))
    import train_v2 as parent
    import environment_v2 as env
    from policy_v2 import Policy
    from profit_core import verify_research_freeze
    parent.SCHEMA='comparison-cuda-v3-independent-trajectory-batch'
    original_rollout=env.rollout
    def batched_rollout(policy,task,**kwargs):
        requested=kwargs.get('starts',4)
        kwargs['starts']=a.starts if requested==4 else requested
        answer=original_rollout(policy,task,**kwargs)
        if policy.method=='DeepACO':policy.aco.n_ants=kwargs['starts']
        return answer
    env.rollout=batched_rollout
    def load_cuda_checkpoint(path,policy,optimizer,identity):
        d=torch.load(path,map_location='cpu',weights_only=False)
        if d.get('schema')!=parent.SCHEMA:raise ValueError('No cross-version/backend exact resume')
        for key in ['source','training_panel','recipe','seed','method','starts','backend']:
            if d['identity'][key]!=identity[key]:raise ValueError('Exact CUDA resume identity changed: '+key)
        policy.load_state_dict(d['model'],strict=True);optimizer.load_state_dict(d['optimizer'])
        r=d['rng'];random.setstate(r['python']);np.random.set_state(r['numpy']);torch.set_rng_state(r['torch'].cpu())
        torch.cuda.set_rng_state_all([x.cpu() for x in r['cuda']])
        return d['cursor'],d['order']
    parent.load_checkpoint=load_cuda_checkpoint
    random.seed(a.seed);np.random.seed(a.seed);torch.manual_seed(a.seed);torch.cuda.manual_seed_all(a.seed)
    a.out.mkdir(parents=True,exist_ok=False)
    start=time.perf_counter();wall_deadline=datetime.datetime.fromisoformat(a.deadline_utc).timestamp()
    panel=env.training_panel();order=[]
    for epoch in range(50):
        permutation=list(range(228));random.Random(a.seed+epoch).shuffle(permutation);order+=permutation
    source=parent.source_identity();source[Path(__file__).relative_to(ROOT).as_posix()]=parent.sha(__file__)
    for name,digest in json.loads((ROOT/'payload_manifest.json').read_text(encoding='utf-8')).items():
        if name.startswith(('CC_Compare/models/','MASKCO_code/')) and parent.sha(ROOT/name)!=digest:
            raise ValueError('Pinned author bytes changed: '+name)
    identity=dict(schema=parent.SCHEMA,method=a.method,backend='cuda',source=source,recipe=parent.RECIPES[a.method],
        training_panel=panel,conditions=env.conditions(),seed=a.seed,starts=a.starts,epoch_tasks=228,fold=0,
        command=[sys.executable,'-B',*sys.argv],gpu_name=torch.cuda.get_device_name(0),capability=torch.cuda.get_device_capability(0),
        physical_gpu=os.environ['CUDA_VISIBLE_DEVICES'],cpu_affinity=[a.cpu],shares_existing_owned_cpu=True,
        torch=torch.__version__,cuda=torch.version.cuda,hard_limit_s=a.seconds,deadline_utc=a.deadline_utc,
        new_independent_seeded_training=True,CPU_checkpoint_used=False,CPU_to_CUDA_exact_resume_claimed=False,
        changed_recipe='16/32 real trajectories per original case-condition instead of CPU v2 four; same full-profit and hard constraints',
        original_paper_training_replicated=False,no_convergence_claim=True,validation_allowed=False,formal_test_enabled=False,
        author_pin=next(x for x in json.loads((ROOT/'CC_Compare/configs/SOURCE_PINS.json').read_text(encoding='utf-8')) if x['method']==a.method),
        freeze_before=verify_research_freeze(),dependencies={k:md.version(k) for k in ['torch','numpy','torch-geometric']})
    parent.dump(a.out/'identity.json',identity);parent.dump(a.out/'order.json',order)
    parent.dump(a.out/'prelaunch_rules.json',dict(train_only=True,two_epochs_before_extension=True,minimum_nonzero_per_final_condition=2,
        maximum_zero_advantage_fraction=.9,next_update_must_match_exactly=True,extended_checkpoints=[20,50],
        original_deadline_must_not_be_extended=True,validation_allowed=False,stop_if_gate_fails=True))
    stop=[False]
    def request_stop(signum,frame):stop[0]=True
    signal.signal(signal.SIGTERM,request_stop);signal.signal(signal.SIGINT,request_stop)
    cursor=0;rows=[];resume={};accepted=False;policy=None;optimizer=None
    try:
        policy=Policy(a.method,torch.device('cuda'));optimizer=parent.optimizer_for(policy)
        with (a.out/'training.jsonl').open('x',encoding='utf-8',buffering=1) as history:
            while cursor<11400:
                if stop[0] or time.time()>=wall_deadline-60 or time.perf_counter()-start>=a.seconds:
                    parent.checkpoint(a.out/'timeout.pt',policy,optimizer,cursor,order,identity)
                    parent.dump(a.out/'timeout.json',dict(cursor=cursor,epochs=cursor/228,elapsed_s=time.perf_counter()-start,
                        acceptance_passed=accepted,status='PARTIAL_TRAIN_ONLY_NO_VALIDATION',test_enabled=False));return
                item=panel[order[cursor]];torch.cuda.synchronize();update_start=time.perf_counter()
                if cursor==1:
                    policy,optimizer,row,resume=parent.resume_next_update(a.out/'interrupt_step1.pt',policy,optimizer,item,identity)
                    parent.dump(a.out/'next_update_resume.json',resume)
                else:row=parent.one_update(policy,optimizer,item,detail=cursor in [0,227,455] or item['case']=='r101')
                torch.cuda.synchronize();cursor+=1
                row['diagnostic']['baseline_identity']='same_policy_greedy_NOT_author_frozen_rollout' if a.method=='AttentionModel' else 'within_instance_'+str(a.starts)+'_trajectory_mean'
                row['diagnostic']['synchronized_update_s']=time.perf_counter()-update_start
                row.update(method=a.method,update=cursor,epoch=(cursor-1)//228+1,elapsed_s=time.perf_counter()-start)
                history.write(json.dumps(row,allow_nan=False)+'\n');rows.append(row)
                if cursor==1:parent.checkpoint(a.out/'interrupt_step1.pt',policy,optimizer,cursor,order,identity)
                if cursor%10==0:
                    parent.checkpoint(a.out/'recovery.pt',policy,optimizer,cursor,order,identity)
                    parent.dump(a.out/'progress.json',dict(method=a.method,update=cursor,epoch=cursor/228,starts=a.starts,
                        elapsed_s=time.perf_counter()-start,gradient=row['diagnostic']['policy_grad_norm_before_clipping_and_weight_decay'],
                        reward_std_U=row['diagnostic']['reward_std'],gpu_peak_bytes=torch.cuda.max_memory_allocated(),
                        synchronized_update_s=row['diagnostic']['synchronized_update_s'],acceptance_passed=accepted))
                    print(json.dumps(dict(method=a.method,update=cursor,epoch=cursor/228,starts=a.starts)),flush=True)
                if cursor in [228,456,4560,11400]:parent.checkpoint(a.out/('epoch'+str(cursor//228)+'.pt'),policy,optimizer,cursor,order,identity)
                if cursor==456:
                    gate=parent.acceptance(rows,resume);cells=[]
                    for condition in env.conditions():
                        rs=[r for r in rows[-228:] if r['case']['condition']==condition];di=[r['diagnostic'] for r in rs]
                        nonzero=sum(d['policy_grad_norm_before_clipping_and_weight_decay']>1e-10 for d in di)
                        zero=sum(d['advantage_abs_mean']<=1e-10 for d in di)/max(1,len(di))
                        cell=dict(condition=condition,tasks=len(rs),cases=len({r['case']['case'] for r in rs}),nonzero=nonzero,zero_advantage=zero)
                        cells.append(cell)
                        if len(rs)!=38 or cell['cases']!=38 or nonzero<2 or zero>.9:gate['reasons'].append('condition_failed:'+json.dumps(cell))
                        for group in ['encoder_or_gnn','decoder','prompt']:
                            present=any(group in d['gradient_groups'] for d in di)
                            if present and not any(d['gradient_groups'].get(group,{}).get('norm_before_weight_decay',0)>1e-10 for d in di):gate['reasons'].append('native_gradient_absent:'+group+':'+json.dumps(condition))
                    gate.update(passed=not gate['reasons'],condition_wise=cells,elapsed_s=time.perf_counter()-start,checkpoint_sha256=parent.sha(a.out/'epoch2.pt'))
                    parent.dump(a.out/'acceptance.json',gate);accepted=gate['passed']
                    if not accepted:return
                    parent.dump(a.out/'sealed_extended_plan.json',dict(created_at_cursor=456,epoch20=4560,epoch50=11400,
                        deadline_utc=a.deadline_utc,checkpoint_rule='20/50 only; never substitute partial training',
                        train_diagnostic_panel='r101 all six conditions',validation_allowed=False,formal_test_enabled=False))
                if cursor in [4560,11400]:
                    fixed=[];policy.eval()
                    with torch.no_grad():
                        for x in panel:
                            if x['case']!='r101':continue
                            t=env.task_for(x['case'],x['condition']);rs,sc,_,di=env.rollout(policy,t,starts=4,sample=False)
                            fixed.append(dict(task=t.identity(),routes=rs,scores=sc,diagnostic=di))
                    parent.dump(a.out/('train_panel_epoch'+str(cursor//228)+'.json'),fixed)
                if cursor>456 and cursor%228==0:
                    di=[r['diagnostic'] for r in rows[-228:]]
                    if sum(d['advantage_abs_mean']<=1e-10 for d in di)/228>.9 and sum(d['policy_grad_norm_before_clipping_and_weight_decay']>1e-10 for d in di)<12:
                        parent.checkpoint(a.out/'degenerate.pt',policy,optimizer,cursor,order,identity)
                        parent.dump(a.out/'degeneration_stop.json',dict(cursor=cursor,epochs=cursor/228,validation_allowed=False));return
        parent.dump(a.out/'training50_complete.json',dict(cursor=cursor,epochs=50,acceptance_passed=accepted,
            elapsed_s=time.perf_counter()-start,validation_allowed=False,checkpoint_sha256=parent.sha(a.out/'epoch50.pt'),freeze_after=verify_research_freeze()))
    except Exception as e:
        parent.dump(a.out/'failure.json',dict(error=repr(e),traceback=traceback.format_exc(),cursor=cursor,
            elapsed_s=time.perf_counter()-start,validation_accessed=False,formal_test_enabled=False))
        raise
if __name__=='__main__':main()
