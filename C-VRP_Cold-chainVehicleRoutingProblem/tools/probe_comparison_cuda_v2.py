"""Read-only CUDA environment inventory; no shared environment writes."""
import json
from pathlib import Path
import shlex
import static_rrp_remote as ssh

def main():
    client,settings=ssh.connect(ssh.ROOT/'.vscode/sftp.json')
    records=[]
    try:
        for python in ['/home/hzeng/miniconda3/envs/MASKCO_env/bin/python','/home/hzeng/envs/FAD_env/bin/python']:
            code='''import json,torch,platform,importlib.metadata as m
r=dict(python=platform.python_version(),torch=torch.__version__,cuda=torch.version.cuda,available=torch.cuda.is_available())
r['packages']={}
for p in ['numpy','torch-geometric','tensordict','torchrl','entmax','rl4co','psutil']:
 try:r['packages'][p]=m.version(p)
 except m.PackageNotFoundError:r['packages'][p]=None
if r['available']:
 torch.set_num_threads(1);torch.cuda.set_device(0)
 r['name']=torch.cuda.get_device_name(0);r['capability']=torch.cuda.get_device_capability(0)
 x=torch.randn(128,128,device='cuda',requires_grad=True);loss=(x@x.T).square().mean();loss.backward();torch.cuda.synchronize()
 r['gradient_finite']=bool(torch.isfinite(x.grad).all());r['gradient_norm']=float(x.grad.norm());r['allocated']=torch.cuda.max_memory_allocated()
print(json.dumps(r))'''
            try:
                raw=ssh.execute(client,'CUDA_VISIBLE_DEVICES=1 OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 PYTHONDONTWRITEBYTECODE=1 taskset -c 92 '+python+' -B -c '+shlex.quote(code))
                row=json.loads(raw);row['executable']=python
            except Exception as e:row=dict(executable=python,error=str(e))
            records.append(row)
        out=ssh.ROOT/'CC_Compare/results/ten_methods_20261021/run02/cuda_environment_probe.json'
        with out.open('x',encoding='utf-8') as f:json.dump(records,f,indent=2)
        print(json.dumps(records))
    finally:client.close()
if __name__=='__main__':main()
