"""All 38 frozen train instances x six conditions; no validation I/O."""
import argparse
import json
import os
from pathlib import Path
import sys
import time
import numpy as np
os.environ.update(CUBLAS_WORKSPACE_CONFIG=':4096:8',PYTHONDONTWRITEBYTECODE='1',JAX_PLATFORMS='cpu')
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from project_paths import configure_imports
configure_imports(('comparison_methods_v2','comparison_methods','static_profit'))
from environment_v2 import training_panel,task_for,ConstructState
from gpu_masks import MaskOracle
import torch

def main():
    p=argparse.ArgumentParser();p.add_argument('--out',type=Path,required=True);a=p.parse_args()
    torch.set_num_threads(1);torch.set_num_interop_threads(1)
    start=time.perf_counter();records=[];total=0
    for item in training_panel():
        task=task_for(item['case'],item['condition']);states=[ConstructState(task) for _ in range(4)]
        oracle=MaskOracle(task,'cuda');prefixes=0;legal=0;illegal=0
        for step in range(16):
            reference=np.stack([s.allowed() for s in states]);actual=oracle.allowed(states).cpu().numpy()
            if not np.array_equal(reference,actual):raise AssertionError('Mask mismatch: '+json.dumps(dict(item=item,step=step,mismatch=np.argwhere(reference!=actual).tolist())))
            prefixes+=4;total+=reference.size;legal+=int(reference.sum());illegal+=int((~reference).sum())
            for k,state in enumerate(states):
                options=np.flatnonzero(reference[k]);customers=options[options>0]
                action=0 if (len(customers)==0 or (0 in options and step%7==6)) else int(customers[(k+step)%len(customers)])
                state.step(action)
        records.append(dict(item=item,prefix_states=prefixes,legal_bits=legal,illegal_bits=illegal))
    a.out.parent.mkdir(parents=True,exist_ok=True)
    with a.out.open('x',encoding='utf-8') as f:json.dump(dict(passed=True,cases=38,conditions=6,case_conditions=len(records),
        compared_action_bits=total,prefix_states=sum(r['prefix_states'] for r in records),records=records,elapsed_s=time.perf_counter()-start,
        torch=torch.__version__,gpu=torch.cuda.get_device_name(0),formal_test_enabled=False,validation_accessed=False),f,indent=2)
    print(json.dumps(dict(passed=True,case_conditions=len(records),compared_action_bits=total,elapsed_s=time.perf_counter()-start)))
if __name__=='__main__':main()
