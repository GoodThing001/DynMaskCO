"""Same-recipe RF CUDA warm starts, shared GPU1, and synchronized accounting."""
import argparse
import copy
import datetime as dt
import json
import os
from pathlib import Path
import random
import sys
import time

os.environ.update(CUDA_VISIBLE_DEVICES='1',JAX_PLATFORMS='cpu',CUBLAS_WORKSPACE_CONFIG=':4096:8',PYTHONDONTWRITEBYTECODE='1')
for key in ['OMP_NUM_THREADS','MKL_NUM_THREADS','OPENBLAS_NUM_THREADS','NUMEXPR_NUM_THREADS']:os.environ[key]='1'


def configure(rt):
    import torch
    import psutil
    original_capture=rt.capture
    def initialize(cpu):
        psutil.Process().cpu_affinity([cpu]);torch.set_num_threads(1);torch.set_num_interop_threads(1)
        torch.use_deterministic_algorithms(True);torch.cuda.set_device(0)
        torch.backends.cuda.matmul.allow_tf32=False;torch.backends.cudnn.allow_tf32=False
        torch.backends.cuda.enable_flash_sdp(False);torch.backends.cuda.enable_mem_efficient_sdp(False)
        torch.backends.cuda.enable_math_sdp(True)
        sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
        from project_paths import configure_imports,WORKSPACE_ROOT
        configure_imports(('comparison_methods_gpu_v3','comparison_methods_v2','comparison_methods','static_profit'))
        from comparison_stage3_scope import activate
        access,context,cases=activate(WORKSPACE_ROOT)
        import environment_v2 as env
        import rollout_gpu
        env.rollout=rollout_gpu.rollout
        install_accounting()
        return WORKSPACE_ROOT,context,cases
    def cpu_copy(x):
        if torch.is_tensor(x):return x.detach().cpu().clone()
        if isinstance(x,dict):return {k:cpu_copy(v) for k,v in x.items()}
        if isinstance(x,list):return [cpu_copy(v) for v in x]
        if isinstance(x,tuple):return tuple(cpu_copy(v) for v in x)
        return copy.deepcopy(x)
    def capture(*args,**kwargs):
        torch.cuda.synchronize();d=original_capture(*args,**kwargs)
        d['model']=cpu_copy(d['model']);d['optimizer']=cpu_copy(d['optimizer'])
        return d
    def create(method,variant,recipe):
        import train_v2 as tr
        rt.seed();tr.RECIPES[method]=copy.deepcopy(recipe)
        p=rt.policy_class()(method,variant);p.to(torch.device('cuda:0'));p.device=torch.device('cuda:0')
        return p,tr.optimizer_for(p)
    original_proof=rt.next_update_proof
    def proof(parent,*args,**kwargs):
        migrated=copy.deepcopy(parent)
        torch.cuda.manual_seed_all(1000)
        migrated['rng']['cuda']=torch.cuda.get_rng_state_all()
        p0,o0=create('RouteFinder',migrated['recipe'],args[2]);rt.restore(migrated,p0,o0)
        migrated=capture(p0,o0,migrated['cursor'],migrated.get('identity'),migrated.get('order'))
        del p0,o0
        p,o,result,row=original_proof(migrated,*args,**kwargs)
        result.update(CPU_to_CUDA_warm_start=True,CPU_GPU_bitwise_equivalence_claimed=False,cuda_seed=1000)
        return p,o,result,row
    rt.initialize=initialize;rt.create=create;rt.capture=capture;rt.next_update_proof=proof


def install_accounting():
    import torch
    import train_v2 as tr
    from profit_core import ProfitTask
    original_update=tr.one_update;original_dump=tr.dump
    original_init=ProfitTask.__init__;original_evaluate=ProfitTask.evaluate
    measured={'route_cpu_s':0.,'strict_evaluate_cpu_s':0.}
    def initialize_task(self,*args,**kwargs):
        original_init(self,*args,**kwargs);original_route=self.route
        def route(*a,**kw):
            t=time.perf_counter()
            try:return original_route(*a,**kw)
            finally:measured['route_cpu_s']+=time.perf_counter()-t
        self.route=route
    def evaluate(self,*args,**kwargs):
        t=time.perf_counter()
        try:return original_evaluate(self,*args,**kwargs)
        finally:measured['strict_evaluate_cpu_s']+=time.perf_counter()-t
    ProfitTask.__init__=initialize_task;ProfitTask.evaluate=evaluate
    def update(policy,opt,item,**kwargs):
        torch.cuda.synchronize();start=time.perf_counter();before=measured.copy()
        observed={};step=opt.step
        def timed_step(*args,**kw):
            torch.cuda.synchronize();t=time.perf_counter();answer=step(*args,**kw);torch.cuda.synchronize()
            observed['optimizer_step_s']=time.perf_counter()-t
            observed['all_trainable_parameters_cuda']=all(p.device.type=='cuda' for p in policy.parameters())
            observed['all_present_gradients_cuda']=all(p.grad.device.type=='cuda' for p in policy.parameters() if p.grad is not None)
            observed['adam_moments_cuda']=all(v.device.type=='cuda' for state in opt.state.values() for k,v in state.items() if torch.is_tensor(v) and k!='step')
            return answer
        opt.step=timed_step
        try:row=original_update(policy,opt,item,**kwargs)
        finally:opt.step=step
        torch.cuda.synchronize()
        row['diagnostic']['cuda_accounting']=dict(synchronized_update_s=time.perf_counter()-start,
            route_cpu_s=measured['route_cpu_s']-before['route_cpu_s'],
            strict_evaluate_cpu_s=measured['strict_evaluate_cpu_s']-before['strict_evaluate_cpu_s'],
            peak_allocated_bytes=torch.cuda.max_memory_allocated(),**observed)
        return row
    def dump(path,value):
        if Path(path).name=='identity.json':
            import subprocess
            value.update(phase='run09-gpu1-paired-warm-start',backend='cuda',physical_gpu_index=1,
                visible_devices=os.environ['CUDA_VISIBLE_DEVICES'],logical_device='cuda:0',cuda_seed=1000,
                CPU_to_CUDA_warm_start_both=True,CPU_GPU_bitwise_equivalence_claimed=False,
                torch_version=torch.__version__,cuda_version=torch.version.cuda,
                actual_gpu_name=torch.cuda.get_device_name(0),TF32=False,SDPA='deterministic math',
                gpu_mask='original float64 GPU v3-r2; selected prefixes/full routes strict CPU audited',
                gpu_snapshot=subprocess.run(['nvidia-smi','-i','1','--query-gpu=index,uuid,name,memory.used,memory.free,utilization.gpu','--format=csv,noheader'],capture_output=True,text=True).stdout)
        return original_dump(path,value)
    tr.one_update=update;tr.dump=dump


def adaptation(args):
    import comparison_run06_runtime_r2 as rt
    configure(rt);root,context,cases=rt.initialize(args.cpu)
    import torch
    import train_v2 as tr
    import paired_routefinder_run08 as paired
    import gpu_masks
    start=time.monotonic();args.out.mkdir(parents=True,exist_ok=False)
    try:
        paired.install_policy(rt)
        parent=torch.load(args.parent,map_location='cpu',weights_only=False)
        assert parent['cursor']==4685 and tr.sha(args.parent)==paired.PARENT_SHA
        torch.cuda.manual_seed_all(1000);parent['rng']['cuda']=torch.cuda.get_rng_state_all()
        p,o=rt.create('RouteFinder',paired.BASE_RECIPE,parent['identity']['recipe']);rt.restore(parent,p,o)
        immutable=copy.deepcopy(parent);before=rt.capture(p,o,4685)
        original_allowed=gpu_masks.MaskOracle.allowed;bits=[0]
        def checked(self,states):
            gpu=original_allowed(self,states)
            cpu=torch.as_tensor([s.allowed() if not s.done else [True]+[False]*100 for s in states],device=gpu.device)
            if not torch.equal(gpu,cpu):raise ValueError('Migrated GPU mask differs from original strict CPU mask')
            bits[0]+=gpu.numel();return gpu
        gpu_masks.MaskOracle.allowed=checked
        item=parent['identity']['training_panel'][parent['order'][4685]]
        try:row=tr.one_update(p,o,item,detail=True)
        finally:gpu_masks.MaskOracle.allowed=original_allowed
        tr.dump(args.out/'real_cuda_update.json',row)
        rt.restore(parent,p,o);after=rt.capture(p,o,4685)
        restored={k:tr.exact_equal(before[k],after[k]) for k in ['model','optimizer','rng','normalizer']}
        if not all(restored.values()) or not tr.exact_equal(parent,immutable):raise ValueError('Adaptation probe did not restore parent state')
        with torch.device('cuda:0'):semantics=paired.semantic_checks()
        info=dict(passed=True,original100_client_task=item,discarded_probe_updates=1,cursor=4685,
            mask_bits_matched=bits[0],restored=restored,output_semantics=semantics,
            cuda_accounting=row['diagnostic']['cuda_accounting'],allocated_bytes=torch.cuda.max_memory_allocated(),
            reserved_bytes=torch.cuda.max_memory_reserved(),elapsed_s=time.monotonic()-start,
            physical_gpu_index=1,logical_device='cuda:0',gpu_name=torch.cuda.get_device_name(0),
            torch=torch.__version__,cuda=torch.version.cuda,formal_test_enabled=False)
        tr.dump(args.out/'acceptance.json',info);print(json.dumps(info),flush=True)
    finally:context.__exit__(None,None,None)


if __name__=='__main__':
    if '--adaptation' in sys.argv:
        ap=argparse.ArgumentParser();ap.add_argument('--adaptation',action='store_true')
        ap.add_argument('--cpu',type=int,required=True);ap.add_argument('--parent',type=Path,required=True);ap.add_argument('--out',type=Path,required=True)
        adaptation(ap.parse_args())
    else:
        import comparison_run06_runtime_r2 as rt
        configure(rt)
        from paired_routefinder_run08 import main
        main()
