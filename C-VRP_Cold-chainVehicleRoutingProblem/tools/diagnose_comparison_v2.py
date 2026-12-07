"""Train r101 only: distinguish return collapse from vehicle-order diversity."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
from project_paths import configure_imports,WORKSPACE_ROOT as ROOT
configure_imports(('comparison_methods_v2','comparison_methods','static_profit'))

def main():
    p=argparse.ArgumentParser();p.add_argument('--method',choices=['CaDA','RouteFinder','AttentionModel'],required=True)
    p.add_argument('--checkpoint',type=Path,required=True);p.add_argument('--out',type=Path,required=True);p.add_argument('--cpu',type=int,required=True);a=p.parse_args()
    os.environ.update(CUDA_VISIBLE_DEVICES='',JAX_PLATFORMS='cpu',PYTHONDONTWRITEBYTECODE='1')
    for k in ['OMP_NUM_THREADS','MKL_NUM_THREADS','OPENBLAS_NUM_THREADS']:os.environ[k]='1'
    import psutil
    psutil.Process().cpu_affinity([a.cpu])
    import numpy as np
    import torch
    torch.set_num_threads(1);torch.set_num_interop_threads(1);torch.manual_seed(1000);np.random.seed(1000)
    from train_v2 import SCHEMA,sha
    from policy_v2 import Policy
    from environment_v2 import conditions,task_for,ConstructState,rollout
    d=torch.load(a.checkpoint,map_location='cpu',weights_only=False)
    if d.get('schema')!=SCHEMA or d['method']!=a.method or d['cursor']!=456:raise ValueError('Pinned two-epoch checkpoint required')
    for name,digest in d['identity']['source'].items():
        if sha(ROOT/name)!=digest:raise ValueError('Pinned source differs')
    policy=Policy(a.method,torch.device('cpu'));policy.load_state_dict(d['model'],strict=True);policy.eval();records=[]
    with torch.no_grad():
        for condition in conditions():
            task=task_for('r101',condition);policy.encode(task)
            states=[ConstructState(task) for _ in range(4)]
            first=[int(i) for i in np.flatnonzero(states[0].allowed()) if i>0][:4]
            for state,i in zip(states,first):state.step(i)
            masks=np.stack([s.allowed() for s in states]);lp=policy.log_probs(states,masks);prob=lp.exp()
            valid=torch.as_tensor(masks);entropy=-(torch.where(valid,lp,0)*prob).sum(-1)
            after=[dict(first_customer=i,legal_actions=int(valid[k].sum()),depot_probability=float(prob[k,0]),
                entropy_nats=float(entropy[k]),greedy_next_action=int(lp[k].argmax()),
                best_legal_non_depot_logprob=float(lp[k,1:][valid[k,1:]].max()) if valid[k,1:].any() else None) for k,i in enumerate(first)]
            decoder=policy.last_decoder_diagnostic.copy()
            rs,sc,_,di=rollout(policy,task,starts=4,sample=True)
            canonical={tuple(sorted(tuple(r) for r in solution)) for solution in rs}
            records.append(dict(task=task.identity(),after_first_customer=after,decoder=decoder,
                raw_encoded_abs_mean=float(policy.encoded.abs().mean()),
                distinct_ordered_solutions=di['distinct_solutions'],distinct_directed_route_sets=len(canonical),
                reward_std_U=di['reward_std'],vehicles=di['vehicles'],routes=rs,scores=sc,
                diagnostic=di,interpretation='Vehicle permutation alone changes neither coverage nor total net benefit. Customer order within each route remains directed.'))
    a.out.parent.mkdir(parents=True,exist_ok=True)
    with a.out.open('x',encoding='utf-8') as f:json.dump(dict(method=a.method,checkpoint_sha256=sha(a.checkpoint),
        cursor=456,data_role='train',not_a_validation_result=True,optimizer_steps_added=0,source_sha256=sha(__file__),
        evaluation_mode=True,records=records),f,ensure_ascii=False,indent=2,allow_nan=False)
    print(json.dumps(dict(method=a.method,conditions=len(records),validation_used=False)))

if __name__=='__main__':main()
