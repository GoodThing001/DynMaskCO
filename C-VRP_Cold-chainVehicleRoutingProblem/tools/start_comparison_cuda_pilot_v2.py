"""Launch one private CUDA speed pilot on the already owned CPU core."""
import json
import argparse
import posixpath
import shlex
import static_rrp_remote as ssh

def main():
    p=argparse.ArgumentParser();p.add_argument('action',choices=['start','status','isolated','isolated-status','car-device','car-device-status'],nargs='?',default='start');a=p.parse_args()
    c,s=ssh.connect(ssh.ROOT/'.vscode/sftp.json')
    r=s['remotePath'].rstrip('/')+'/C-VRP_Cold-chainVehicleRoutingProblem/research/comparison_v2_20261021/run02'
    try:
        if a.action in ['status','isolated-status','car-device-status']:
            f=c.open_sftp()
            try:
                names=['cuda_speed_pilot.json','cuda_speed_pilot.log','cuda_speed_pilot.exit'] if a.action=='status' else ['cuda_isolated_'+m+suffix for m in ['AttentionModel','POMO','DeepACO','CaR'] for suffix in ['.json','.log','.exit']] if a.action=='isolated-status' else ['cuda_CaR_native_device'+suffix for suffix in ['.json','.log','.exit']]
                for name in names:
                    try:
                        with f.file(r+'/outputs/'+name) as x:raw=x.read().decode('utf-8')
                    except FileNotFoundError:continue
                    if name.endswith('.json'):
                        records=json.loads(raw)
                        print(name+': '+json.dumps([{k:v for k,v in x.items() if k not in ['samples','traceback']} for x in records]))
                    else:print(name+': '+raw[-2000:])
                    if name.endswith('.exit'):
                        local=ssh.ROOT/'CC_Compare/results/ten_methods_20261021/run02/cuda_pilot'
                        local.mkdir(exist_ok=True)
                        selected_names=['cuda_speed_pilot.json','cuda_speed_pilot.log','cuda_speed_pilot.exit'] if a.action=='status' else [name[:-5]+suffix for suffix in ['.json','.log','.exit']]
                        for entry_name in selected_names:
                            target=local/entry_name
                            if not target.exists():f.get(r+'/outputs/'+entry_name,str(target))
            finally:f.close()
            return
        if a.action=='car-device':
            source=(ssh.EXT/'tools/benchmark_comparison_cuda_v2.py').read_text(encoding='utf-8')
            source=source.replace("for method in ['AttentionModel','POMO','DeepACO','CaR']:","for method in ['CaR']:")
            source=source.replace('random.seed(1000);np.random.seed(1000);',"torch.set_default_device(backend);record['native_default_device']=backend;random.seed(1000);np.random.seed(1000);")
            source=source.replace("vehicles=row['diagnostic']['vehicles'],", "routes=row['routes'],scores=row['scores'],task=row['case'],vehicles=row['diagnostic']['vehicles'],")
            entry=r+'/workspace/C-VRP_Cold-chainVehicleRoutingProblem/tools/benchmark_comparison_cuda_CaR_native_device.py'
            base=r+'/outputs/cuda_CaR_native_device'
            lines=['#!/bin/bash','set -u','umask 077','export PYTHONDONTWRITEBYTECODE=1 CUDA_VISIBLE_DEVICES=1 OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1','cd '+shlex.quote(r+'/workspace'),
                'timeout 65s taskset -c 92 '+shlex.quote(r+'/envs/cuda_pilot/bin/python')+' -B '+shlex.quote(entry)+' --cpu 92 --outputs '+shlex.quote(r+'/outputs')+' --out '+shlex.quote(base+'.json')+' > '+shlex.quote(base+'.log')+' 2>&1','echo $? > '+shlex.quote(base+'.exit')]
            f=c.open_sftp()
            try:
                with f.file(entry,'wx') as x:x.write(source)
                with f.file(r+'/cuda_CaR_native_device.sh','wx') as x:x.write('\n'.join(lines)+'\n')
            finally:f.close()
            ssh.execute(c,'tmux new-session -d -s compare_v2_run02_cuda_CaR_device bash '+shlex.quote(r+'/cuda_CaR_native_device.sh'))
            print('CaR default-device pilot mirrors author train.py; original device failure retained')
            return
        if a.action=='isolated':
            source=(ssh.EXT/'tools/benchmark_comparison_cuda_v2.py').read_text(encoding='utf-8')
            source=source.replace("p=argparse.ArgumentParser();p.add_argument('--outputs'", "p=argparse.ArgumentParser();p.add_argument('--method',required=True);p.add_argument('--outputs'")
            source=source.replace("for method in ['AttentionModel','POMO','DeepACO','CaR']:","for method in [a.method]:")
            entry=r+'/workspace/C-VRP_Cold-chainVehicleRoutingProblem/tools/benchmark_comparison_cuda_v2_isolated.py'
            lines=['#!/bin/bash','set -u','umask 077','export PYTHONDONTWRITEBYTECODE=1 CUDA_VISIBLE_DEVICES=1 OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1', 'cd '+shlex.quote(r+'/workspace')]
            for method in ['AttentionModel','POMO','DeepACO','CaR']:
                base=r+'/outputs/cuda_isolated_'+method
                lines+=['timeout 65s taskset -c 92 '+shlex.quote(r+'/envs/cuda_pilot/bin/python')+' -B '+shlex.quote(entry)+' --method '+method+' --cpu 92 --outputs '+shlex.quote(r+'/outputs')+' --out '+shlex.quote(base+'.json')+' > '+shlex.quote(base+'.log')+' 2>&1','echo $? > '+shlex.quote(base+'.exit')]
            f=c.open_sftp()
            try:
                with f.file(entry,'wx') as x:x.write(source)
                with f.file(r+'/cuda_isolated_pilot.sh','wx') as x:x.write('\n'.join(lines)+'\n')
            finally:f.close()
            ssh.execute(c,'tmux new-session -d -s compare_v2_run02_cuda_isolated bash '+shlex.quote(r+'/cuda_isolated_pilot.sh'))
            print('Isolated per-method CUDA pilot started; first pilot retained including import collision')
            return
        py=r+'/envs/cuda_pilot/bin/python';entry=r+'/workspace/C-VRP_Cold-chainVehicleRoutingProblem/tools/benchmark_comparison_cuda_v2.py'
        source=ssh.EXT/'tools/benchmark_comparison_cuda_v2.py'
        lines=['#!/bin/bash','set -u','umask 077','export PYTHONDONTWRITEBYTECODE=1 CUDA_VISIBLE_DEVICES=1 OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1',
            'cd '+shlex.quote(r+'/workspace'),
            '/home/hzeng/miniconda3/envs/MASKCO_env/bin/python -B -m venv --system-site-packages '+shlex.quote(r+'/envs/cuda_pilot')+' || exit 81',
            'timeout 240s taskset -c 92 '+shlex.quote(py)+' -B '+shlex.quote(entry)+' --cpu 92 --outputs '+shlex.quote(r+'/outputs')+' --out '+shlex.quote(r+'/outputs/cuda_speed_pilot.json')+' > '+shlex.quote(r+'/outputs/cuda_speed_pilot.log')+' 2>&1',
            'echo $? > '+shlex.quote(r+'/outputs/cuda_speed_pilot.exit')]
        f=c.open_sftp()
        try:
            with f.file(entry,'wx') as x:x.write(source.read_bytes())
            with f.file(r+'/cuda_speed_pilot.sh','wx') as x:x.write('\n'.join(lines)+'\n')
        finally:f.close()
        ssh.execute(c,'tmux new-session -d -s compare_v2_run02_cuda_pilot bash '+shlex.quote(r+'/cuda_speed_pilot.sh'))
        out=ssh.ROOT/'CC_Compare/results/ten_methods_20261021/run02/cuda_speed_pilot_start.json'
        with out.open('x',encoding='utf-8') as f:json.dump(dict(remote=r,gpu=1,max_gpu=1,additional_cpu_cores=0,shared_owned_cpu=92,hard_limit_s=240,
            entry=entry,environment=py,parent_read_only_cuda_environment='/home/hzeng/miniconda3/envs/MASKCO_env',train_only=True,validation_started=False),f,indent=2)
        print('Private CUDA pilot started; original CPU training continues')
    finally:c.close()
if __name__=='__main__':main()
