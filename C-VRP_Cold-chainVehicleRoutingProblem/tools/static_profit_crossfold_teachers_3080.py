"""Fresh three-fold train-only teachers on the authorized Windows host; no JAX needed."""
import base64
import hashlib
import json
from pathlib import Path
import posixpath
import zipfile
import sys
import paramiko

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
from project_paths import EXTENSION_ROOT as E,WORKSPACE_ROOT as ROOT
PYTHON='D:/anaconda/envs/cc_compare/python.exe'


def main():
    out=E/'results/static_delivery/algorithm_crossfold_20261021/teachers_3080_attempt03'
    out.mkdir(exist_ok=False)
    settings=json.loads((ROOT/'.vscode/sftp.3080.json').read_text(encoding='utf-8-sig'))
    remote=settings['remotePath'].rstrip('/')+'/research_static_profit_20261021/dev05'
    if not remote.startswith('/C:/Users/zh/project/'):raise ValueError('unexpected Windows project')
    native=remote.lstrip('/')
    lock=E/'results/static_delivery/publication_protocol_v1_scientific_freeze_20261021/FREEZE_LOCK.json'
    files=[E/r['path'] for r in json.loads(lock.read_text(encoding='utf-8'))['files']]+[lock,lock.with_suffix('.sha256')]
    files+=list((E/'scripts/static_profit').glob('*.py'))+[E/'scripts/project_paths.py']
    files+=list((ROOT/'MASKCO_code').rglob('*.py'))
    alns=E/'comparisons/static_coldchain/upstream/ALNS'
    files+=list((alns/'alns').rglob('*.py'))+list(alns.glob('LICENSE*'))+[alns/'SNAPSHOT_PROVENANCE.json']
    files+=[E/'configs/static_delivery/crossfold_prereg_v1.json',E/'configs/static_delivery/crossfold_prereg_v1.sha256',
            E/'results/static_delivery/algorithm_crossfold_20261021/resource_amendment_v1.json']
    manifest={p.relative_to(ROOT).as_posix():hashlib.sha256(p.read_bytes()).hexdigest() for p in files}
    with zipfile.ZipFile(out/'payload.zip','x',zipfile.ZIP_DEFLATED) as z:
        for name in manifest:z.write(ROOT/name,name)
        z.writestr('payload_manifest.json',json.dumps(manifest))
    code='''import pathlib,zipfile,json,hashlib,ctypes,time,subprocess,platform,os
r=pathlib.Path(%r);w=r/'workspace';w.mkdir()
with zipfile.ZipFile(r/'payload.zip') as z:
 assert all(not pathlib.PurePosixPath(n).is_absolute() and '..' not in pathlib.PurePosixPath(n).parts for n in z.namelist());z.extractall(w)
m=json.loads((w/'payload_manifest.json').read_text())
def verify():assert all(hashlib.sha256((w/n).read_bytes()).hexdigest()==h for n,h in m.items())
verify()
import sys
sys.path.insert(0,str(w/'C-VRP_Cold-chainVehicleRoutingProblem/scripts/static_profit'))
from crossfold import teachers,dump
from profit_core import fold_definition,verify_research_freeze
from training_data import load_teachers
import importlib.metadata as md
o=r/'outputs';o.mkdir()
dump(o/'identity.json',dict(platform=platform.platform(),cpu=platform.processor(),affinity=[14,15],gpu_used=False,
    versions={n:md.version(n) for n in ['numpy','scipy']},source_manifest=m,role='train',seed=1000,outer_test_cases_used=0))
for fold in (1,2,3):
 f=o/('fold'+str(fold));f.mkdir();start=time.perf_counter();teachers(fold,f)
 load_teachers(f/'teachers.json',fold,fold_definition(fold)['train'])
 dump(f/'completion.json',dict(status='PASS_FRESH_FOLD_TRAIN_TEACHERS',elapsed_s=time.perf_counter()-start,freeze=verify_research_freeze()))
verify()
'''%native
    encoded=base64.b64encode(code.encode()).decode()
    childcode="import base64;exec(base64.b64decode('"+encoded+"'))"
    bootstrap='''import pathlib,subprocess,ctypes,json,hashlib,os,time
r=pathlib.Path(%r)
assert ctypes.windll.kernel32.SetProcessAffinityMask(ctypes.c_void_p(-1),ctypes.c_size_t((1<<14)|(1<<15)))
env=dict(os.environ,OMP_NUM_THREADS='1',OPENBLAS_NUM_THREADS='1',MKL_NUM_THREADS='1',PYTHONIOENCODING='utf-8')
started=time.perf_counter()
with (r/'run.log').open('w',encoding='utf-8') as log:
 p=subprocess.Popen(%r,stdout=log,stderr=subprocess.STDOUT,env=env,creationflags=subprocess.CREATE_NO_WINDOW|subprocess.BELOW_NORMAL_PRIORITY_CLASS)
 try:code=p.wait(timeout=900)
 except subprocess.TimeoutExpired:p.kill();p.wait();code=124
(r/'run.exit').write_text(str(code))
m={p.relative_to(r).as_posix():hashlib.sha256(p.read_bytes()).hexdigest() for p in (r/'outputs').rglob('*') if p.is_file()}
(r/'output_manifest.json').write_text(json.dumps(m))
print(json.dumps(dict(exit_code=code,elapsed_s=time.perf_counter()-started)))
'''%(native,[PYTHON,'-B','-c',childcode])
    encoded=base64.b64encode(bootstrap.encode()).decode()
    ps="[Console]::OutputEncoding=[System.Text.UTF8Encoding]::new($false); & '"+PYTHON+"' -B -c \"import base64;exec(base64.b64decode('"+encoded+"'))\""
    command='powershell.exe -NoLogo -NoProfile -NonInteractive -EncodedCommand '+base64.b64encode(ps.encode('utf-16le')).decode()
    client=paramiko.SSHClient();client.load_system_host_keys();client.set_missing_host_key_policy(paramiko.AutoAddPolicy())
    try:
        client.connect(settings['host'],port=settings.get('port',22),username=settings['username'],password=settings.get('password'),timeout=15,look_for_keys=False,allow_agent=False)
        sftp=client.open_sftp()
        sftp.mkdir(remote);sftp.put(str(out/'payload.zip'),remote+'/payload.zip');sftp.close()
        dump=lambda n,v:(out/n).write_text(json.dumps(v,indent=2),encoding='utf-8')
        dump('started.json',dict(remote=remote,manifest=manifest,timeout_s=900,affinity=[14,15],gpu_used=False,windows_hidden=True,formal_experiment=False))
        print(json.dumps(dict(status='STARTED_FRESH_TEACHERS_3080_CPU',folds=[1,2,3])),flush=True)
        _,stdout,stderr=client.exec_command(command,timeout=960)
        output=stdout.read().decode('utf-8','replace');err=stderr.read().decode('utf-8','replace')
        if stdout.channel.recv_exit_status():raise RuntimeError(err[-1500:])
        result=json.loads(output)
        sftp=client.open_sftp()
        sftp.get(remote+'/run.log',str(out/'run.log'));sftp.get(remote+'/run.exit',str(out/'run.exit'))
        with sftp.file(remote+'/output_manifest.json') as f:outputs=json.loads(f.read().decode())
        for name,h in outputs.items():
            target=(out/name).resolve()
            if not name.startswith('outputs/') or not target.is_relative_to(out.resolve()):raise ValueError('unsafe path')
            target.parent.mkdir(parents=True,exist_ok=True);sftp.get(remote+'/'+name,str(target))
            assert hashlib.sha256(target.read_bytes()).hexdigest()==h
        sftp.close();dump('completion.json',dict(**result,outputs_sha256=outputs))
        print(json.dumps(dict(**result,verified_files=len(outputs))))
    finally:client.close()


if __name__=='__main__':main()
