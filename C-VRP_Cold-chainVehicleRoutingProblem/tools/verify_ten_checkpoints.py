"""Fresh-object restoration audit: full state, Adam moments, logits and routes."""
import argparse
import json
import os
from pathlib import Path
import sys
os.environ['CUDA_VISIBLE_DEVICES']=''
for k in ['OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','MKL_NUM_THREADS']:os.environ[k]='1'
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
from project_paths import configure_imports
configure_imports(('comparison_methods','static_profit'))

def equal(a,b):
    import torch
    if isinstance(a,torch.Tensor):return isinstance(b,torch.Tensor) and torch.equal(a,b)
    if isinstance(a,dict):return a.keys()==b.keys() and all(equal(a[k],b[k]) for k in a)
    if isinstance(a,(tuple,list)):return len(a)==len(b) and all(equal(x,y) for x,y in zip(a,b))
    return a==b

def main():
    p=argparse.ArgumentParser();p.add_argument('--method',required=True);p.add_argument('--checkpoint',type=Path,required=True);p.add_argument('--out',type=Path,required=True);a=p.parse_args()
    import torch
    import numpy as np
    from construct_policies import Policy
    from frozen_construct import ConstructState
    from profit_core import ProfitTask
    from run_construct import rollout
    torch.set_num_threads(1);torch.set_num_interop_threads(1)
    cp=torch.load(a.checkpoint,map_location='cpu',weights_only=False)
    policies=[];encoded=[];logits=[];routes=[]
    for seed in (987,654):
        torch.manual_seed(seed)
        policy=Policy(a.method,torch.device('cpu'));policy.load_state_dict(cp['model'],strict=True);policy.eval()
        assert equal(policy.state_dict(),cp['model'])
        optimizer=torch.optim.Adam(policy.parameters(),lr=1e-4,weight_decay=1e-6)
        optimizer.load_state_dict(cp['optimizer'])
        assert equal(optimizer.state_dict(),cp['optimizer'])
        task=ProfitTask(cp['train_cases'][0],fold=0,role='train')
        with torch.no_grad():
            encoded.append(policy.encode(task).detach().clone())
            states=[ConstructState(task) for _ in range(4)];mask=np.stack([st.allowed() for st in states])
            logits.append(policy.log_probs(states,mask).detach().clone())
            rr,sc,_,_=rollout(policy,task,starts=4,sample=False)
            routes.append(rr)
        policies.append(policy)
    assert torch.equal(encoded[0],encoded[1]) and torch.equal(logits[0],logits[1]) and routes[0]==routes[1]
    report=dict(method=a.method,full_model_state_equal=True,adam_moments_and_groups_equal=True,
        fresh_object_encoder_equal=True,fresh_object_decoder_logits_equal=True,
        full_train_routes_equal=True,route_count=4,role='train',validation_used=False,test_used=False)
    with a.out.open('x',encoding='utf-8') as f:json.dump(report,f,indent=2)
    print(json.dumps(report))

if __name__=='__main__':main()
