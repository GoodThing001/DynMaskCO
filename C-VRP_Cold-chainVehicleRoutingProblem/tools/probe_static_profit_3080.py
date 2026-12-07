"""Read-only resource/runtime probe of the previously authorized Windows host."""
import base64
import argparse
import json
from pathlib import Path
import sys
import paramiko

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
from project_paths import EXTENSION_ROOT as E,WORKSPACE_ROOT as ROOT


def main():
    p=argparse.ArgumentParser();p.add_argument('--teacher-status',action='store_true');args=p.parse_args()
    settings=json.loads((ROOT/'.vscode/sftp.3080.json').read_text(encoding='utf-8-sig'))
    client=paramiko.SSHClient();client.load_system_host_keys();client.set_missing_host_key_policy(paramiko.AutoAddPolicy())
    try:
        client.connect(settings['host'],port=settings.get('port',22),username=settings['username'],password=settings.get('password'),timeout=15,look_for_keys=False,allow_agent=False)
        if args.teacher_status:
            remote=settings['remotePath'].rstrip('/')+'/research_static_profit_20261021/dev05'
            sftp=client.open_sftp()
            with sftp.file(remote+'/run.log') as f:log=f.read().decode('utf-8','replace')
            try:
                with sftp.file(remote+'/run.exit') as f:exit_code=int(f.read())
            except FileNotFoundError:exit_code=None
            sftp.close()
            print(json.dumps(dict(exit_code=exit_code,completed_teacher_lines=len([s for s in log.splitlines() if s.startswith('{')]),tail=log[-1000:])));return
        code='''import platform,json,subprocess,importlib.metadata as md,os
r=dict(platform=platform.platform(),cpu=platform.processor(),cpu_count=os.cpu_count())
native="[Console]::OutputEncoding=[System.Text.UTF8Encoding]::new($false); $os=Get-CimInstance Win32_OperatingSystem; $cpu=Get-CimInstance Win32_PerfFormattedData_PerfOS_Processor; @{available_memory_GB=$os.FreePhysicalMemory/1MB;cpu=@($cpu | Select-Object Name,PercentProcessorTime)} | ConvertTo-Json -Depth 4 -Compress"
p=subprocess.run(['powershell.exe','-NoProfile','-NonInteractive','-Command',native],capture_output=True,timeout=20)
r['native_resources']=json.loads(p.stdout.decode('utf-8-sig'))
r['versions']={}
for n in ['jax','jaxlib','flax','optax','torch']:
 try:r['versions'][n]=md.version(n)
 except md.PackageNotFoundError:r['versions'][n]=None
for name,cmd in [('gpu',['nvidia-smi','--query-gpu=index,name,memory.total,memory.free,utilization.gpu','--format=csv,noheader,nounits']),('wsl',['wsl.exe','--list','--quiet'])]:
 try:
  p=subprocess.run(cmd,capture_output=True,timeout=15);r[name]=dict(exit_code=p.returncode,stdout=p.stdout.decode('utf-16le' if name=='wsl' else 'utf-8',errors='replace'),stderr=p.stderr.decode('utf-8',errors='replace')[:300])
 except Exception as exc:r[name]=dict(error=type(exc).__name__+': '+str(exc))
os.environ['JAX_PLATFORMS']='cpu'
try:
 import jax
 r['jax_cpu_devices']=[str(d) for d in jax.devices()]
except Exception as exc:r['jax_error']=type(exc).__name__+': '+str(exc)
print(json.dumps(r))'''
        encoded=base64.b64encode(code.encode()).decode()
        ps="[Console]::OutputEncoding=[System.Text.UTF8Encoding]::new($false); & 'D:/anaconda/envs/cc_compare/python.exe' -B -c \"import base64;exec(base64.b64decode('"+encoded+"'))\""
        command='powershell.exe -NoLogo -NoProfile -NonInteractive -EncodedCommand '+base64.b64encode(ps.encode('utf-16le')).decode()
        _,stdout,stderr=client.exec_command(command,timeout=60)
        data=stdout.read().decode('utf-8','replace');error=stderr.read().decode('utf-8','replace')
        if stdout.channel.recv_exit_status():raise RuntimeError(error[-1000:])
        result=json.loads(data)
        (E/'results/static_delivery/algorithm_crossfold_20261021/resources_3080.json').write_text(json.dumps(result,indent=2),encoding='utf-8')
        print(json.dumps(result))
    finally:client.close()


if __name__=='__main__':main()
