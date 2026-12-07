import json
import shlex
import static_rrp_remote as ssh
c,s=ssh.connect(ssh.ROOT/'.vscode/sftp.json')
r=s['remotePath'].rstrip('/')+'/C-VRP_Cold-chainVehicleRoutingProblem/research/comparison_gpu_v3_20261021/run01'
code='''import torch,json
torch.set_num_threads(1);torch.use_deterministic_algorithms(True);x=torch.ones(16,101,8,device='cuda',dtype=torch.float64);out={}
for name,op in [('cumsum',lambda:x.cumsum(-1)),('cummax',lambda:x.cummax(-1).values)]:
 try:op();torch.cuda.synchronize();out[name]='passed'
 except Exception as e:out[name]=repr(e)
print(json.dumps(out))'''
try:
    result=json.loads(ssh.execute(c,'CUDA_VISIBLE_DEVICES=1 CUBLAS_WORKSPACE_CONFIG=:4096:8 OMP_NUM_THREADS=1 taskset -c 95 '+r+'/envs/POMO/bin/python -B -c '+shlex.quote(code)))
    p=ssh.ROOT/'CC_Compare/results/ten_methods_20261021/run03_gpu_parallel/mask_deterministic_operators.json'
    with p.open('x',encoding='utf-8') as f:json.dump(result,f,indent=2)
    print(json.dumps(result))
finally:c.close()
