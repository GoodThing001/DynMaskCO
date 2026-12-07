"""Train-only CUDA pilot, separate from every accepted CPU training branch."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import random
import sys
import time
import traceback

def main():
    p=argparse.ArgumentParser();p.add_argument('--outputs',type=Path,required=True);p.add_argument('--out',type=Path,required=True);p.add_argument('--cpu',type=int,required=True)
    a=p.parse_args()
    import psutil
    psutil.Process().cpu_affinity([a.cpu])
    import torch
    import numpy as np
    torch.set_num_threads(1);torch.set_num_interop_threads(1)
    sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
    from project_paths import configure_imports
    configure_imports(('comparison_methods_v2','comparison_methods','static_profit'))
    from train_v2 import one_update,optimizer_for,RECIPES
    from policy_v2 import Policy
    from environment_v2 import training_panel
    rows=[]
    for method in ['AttentionModel','POMO','DeepACO','CaR']:
        checkpoint=a.outputs/method/'acceptance/epoch2.pt'
        incoming=torch.load(checkpoint,map_location='cpu',weights_only=False)
        RECIPES[method]=incoming['identity']['recipe']
        item=next(x for x in training_panel() if x['case']=='r101')
        for backend in ['cpu','cuda']:
            record=dict(method=method,backend=backend,parent_checkpoint_sha256=hashlib.sha256(checkpoint.read_bytes()).hexdigest(),
                parent_cursor=incoming['cursor'],exact_cpu_to_cuda_resume_claimed=False,torch=torch.__version__,condition=item,
                gpu=torch.cuda.get_device_name(0),physical_gpu=os.environ.get('CUDA_VISIBLE_DEVICES'))
            try:
                random.seed(1000);np.random.seed(1000);torch.manual_seed(1000);torch.cuda.manual_seed_all(1000)
                policy=Policy(method,torch.device(backend));policy.load_state_dict(incoming['model']);optimizer=optimizer_for(policy)
                # This pilot changes neither the accepted checkpoint nor its optimizer.
                # Warmup and measured updates use the same full original train instance.
                samples=[]
                for step in range(3):
                    if backend=='cuda':torch.cuda.synchronize()
                    start=time.perf_counter();row=one_update(policy,optimizer,item,detail=False)
                    if backend=='cuda':torch.cuda.synchronize()
                    elapsed=time.perf_counter()-start
                    samples.append(dict(warmup=step==0,elapsed_s=elapsed,gradient=row['diagnostic']['policy_grad_norm_before_clipping_and_weight_decay'],
                        vehicles=row['diagnostic']['vehicles'],net_benefit_U=[x['net_benefit_U'] for x in row['scores']],strict_full_original_routes_audited=len(row['routes'])))
                record.update(samples=samples,measured_mean_s=sum(x['elapsed_s'] for x in samples[1:])/2,passed=True)
            except Exception as e:record.update(passed=False,error=repr(e),traceback=traceback.format_exc())
            rows.append(record)
            a.out.write_text(json.dumps(rows,indent=2),encoding='utf-8')
            print(json.dumps({k:v for k,v in record.items() if k not in ['samples','traceback']}),flush=True)
            if 'policy' in locals():del policy
            if 'optimizer' in locals():del optimizer
            if backend=='cuda':torch.cuda.empty_cache()
if __name__=='__main__':main()
