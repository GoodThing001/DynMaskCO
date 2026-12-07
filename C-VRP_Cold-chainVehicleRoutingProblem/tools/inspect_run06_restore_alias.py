"""Read-only inspection of optimizer checkpoint tensor ownership; zero updates."""
import argparse
import copy
import json
from pathlib import Path


def main():
    ap=argparse.ArgumentParser();ap.add_argument('--cpu',type=int,required=True)
    ap.add_argument('--checkpoint',type=Path,required=True);ap.add_argument('--original',type=Path,required=True)
    ap.add_argument('--out',type=Path,required=True);a=ap.parse_args()
    import comparison_run06_runtime as old
    import comparison_run06_runtime_r2 as new
    root,context,cases=old.initialize(a.cpu)
    import torch
    import train_v2 as tr
    saved=torch.load(a.checkpoint,map_location='cpu',weights_only=False)
    original=torch.load(a.original,map_location='cpu',weights_only=False)
    recipe=original['identity']['recipe'];observations=[]
    for label,runtime in [('original',old),('independent_copy',new)]:
        before=copy.deepcopy(saved);policy,opt=runtime.create(saved['method'],saved['recipe'],recipe)
        runtime.restore(saved,policy,opt);live=opt.state_dict();pairs=shared=0
        for key,state in saved['optimizer']['state'].items():
            for name,value in state.items():
                if torch.is_tensor(value):
                    pairs+=1;shared+=int(value.data_ptr()==live['state'][key][name].data_ptr())
        observations.append(dict(implementation=label,tensor_pairs=pairs,shared_tensor_storage=shared,
            checkpoint_state_unchanged=tr.exact_equal(before,saved)))
    report=dict(method=saved['method'],cursor=saved['cursor'],checkpoint_sha256=tr.sha(a.checkpoint),
        observations=observations,real_updates=0,loss_or_gradient_evaluations=0,
        optimizer_recipe_changed=False,formal_test_enabled=False)
    tr.dump(a.out,report);print(json.dumps(report));context.__exit__(None,None,None)


if __name__=='__main__':main()
