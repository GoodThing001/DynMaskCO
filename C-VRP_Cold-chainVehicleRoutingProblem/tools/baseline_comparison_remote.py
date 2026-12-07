"""Own two bounded CPU-only tmux jobs on the previously authorized Linux host."""
import argparse
import hashlib
import json
from pathlib import Path
import posixpath
import shlex
import zipfile

import static_rrp_remote as ssh

EXT, ROOT = ssh.EXT, ssh.ROOT
LOCAL = ROOT/'CC_Compare/results/validation_baselines_20261021/run01'


def save(path, obj):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, indent=2, allow_nan=False)+'\n', encoding='utf-8')


def remote_code(client, code):
    return ssh.execute(client, ssh.PYTHON+' -B -c '+shlex.quote(code))


def start(client, settings, args):
    LOCAL.mkdir(parents=True, exist_ok=False)
    remote = settings['remotePath'].rstrip('/')+'/C-VRP_Cold-chainVehicleRoutingProblem/research/baseline_comparison_20261021/'+args.label
    probe = json.loads(remote_code(client, '''import os,psutil,json,platform,subprocess,importlib.metadata as md
print(json.dumps(dict(affinity=sorted(os.sched_getaffinity(0)),cpu=psutil.cpu_percent(interval=1,percpu=True),
memory_GB=psutil.virtual_memory().available/2**30,model=platform.processor(),
cpu_info=subprocess.run(['lscpu'],capture_output=True,text=True).stdout,
versions={n:md.version(n) for n in ['numpy','ortools','pyvrp']},
active_tmux=subprocess.run(['tmux','list-sessions'],capture_output=True,text=True).stdout)))'''))
    idle = [i for i in probe['affinity'] if i < 92 and probe['cpu'][i] < 12]
    if len(idle) < len(args.groups) or probe['memory_GB'] < 4:
        raise RuntimeError('Need an idle CPU per group and 4 GB free memory; no existing job will be stopped')
    cores = idle[-len(args.groups):]
    lockpath = EXT/'results/static_delivery/publication_protocol_v1_scientific_freeze_20261021/FREEZE_LOCK.json'
    lock = json.loads(lockpath.read_text(encoding='utf-8'))
    files = [EXT/r['path'] for r in lock['files']]+[lockpath,lockpath.with_suffix('.sha256')]
    files += list((EXT/'scripts/static_profit').glob('*.py'))
    files += list((ROOT/'MASKCO_code').rglob('*.py'))
    alns = EXT/'comparisons/static_coldchain/upstream/ALNS'
    files += list((alns/'alns').rglob('*.py'))+list(alns.glob('LICENSE*'))+[alns/'SNAPSHOT_PROVENANCE.json']
    files += [EXT/'scripts/project_paths.py', EXT/'comparisons/static_coldchain/adapters/solomon_preliminary.py',
              ROOT/'CC_Compare/configs/baseline_study_v1.json']
    manifest = {p.relative_to(ROOT).as_posix():hashlib.sha256(p.read_bytes()).hexdigest() for p in files}
    with zipfile.ZipFile(LOCAL/'payload.zip', 'x', zipfile.ZIP_DEFLATED) as z:
        for name in manifest: z.write(ROOT/name, name)
        z.writestr('payload_manifest.json', json.dumps(manifest))
    sftp = client.open_sftp()
    try:
        ssh.parents(sftp, posixpath.dirname(remote))
        sftp.mkdir(remote)
        sftp.put(str(LOCAL/'payload.zip'), remote+'/payload.zip')
    finally: sftp.close()
    print(remote_code(client, '''import pathlib,zipfile,json,hashlib
r=pathlib.Path(%r);w=r/'workspace';w.mkdir()
with zipfile.ZipFile(r/'payload.zip') as z:
 assert all(not pathlib.PurePosixPath(n).is_absolute() and '..' not in pathlib.PurePosixPath(n).parts for n in z.namelist())
 z.extractall(w)
m=json.loads((w/'payload_manifest.json').read_text())
assert all(hashlib.sha256((w/n).read_bytes()).hexdigest()==h for n,h in m.items())
print(json.dumps(dict(verified_staged_files=len(m))))''' % remote))
    launched = []
    for group, core in zip(args.groups, cores):
        session = 'baseline_cmp_20261021_'+args.label+'_'+group
        entry = remote+'/workspace/C-VRP_Cold-chainVehicleRoutingProblem/scripts/static_profit/run_validation_benchmarks.py'
        command = ['env','OMP_NUM_THREADS=1','OPENBLAS_NUM_THREADS=1','MKL_NUM_THREADS=1',
                   'CUDA_VISIBLE_DEVICES=','JAX_PLATFORMS=cpu','nice','-n','10','taskset','-c',str(core),
                   'timeout','900s',ssh.PYTHON,'-B',entry,'--group',group,'--seconds','60','--out',remote+'/outputs/'+group]
        if args.methods:command += ['--methods']+args.methods
        install = ''
        if args.isolated_pyvrp:
            command.insert(1, 'PYTHONPATH='+remote+'/runtime')
            install_command = ['taskset','-c',str(core),'timeout','180s',ssh.PYTHON,'-B','-m','pip','install',
                               '--no-deps','--disable-pip-version-check','--target',remote+'/runtime','pyvrp==0.14.0']
            install = shlex.join(install_command)+' > '+shlex.quote(remote+'/install.log')+' 2>&1\n'
            install += 'install_code=$?\nprintf "%s\\n" "$install_code" > '+shlex.quote(remote+'/install.exit')+'\n'
            install += 'if [ "$install_code" -ne 0 ]; then printf "%s\\n" "$install_code" > '+shlex.quote(remote+'/'+group+'.exit')+'; exit "$install_code"; fi\n'
        shell = install+shlex.join(command)+' > '+shlex.quote(remote+'/'+group+'.log')+' 2>&1\nprintf "%s\\n" "$?" > '+shlex.quote(remote+'/'+group+'.exit')+'\n'
        sftp = client.open_sftp()
        try:
            with sftp.open(remote+'/'+group+'.sh','w') as f: f.write(shell)
        finally: sftp.close()
        ssh.execute(client, shlex.join(['tmux','new-session','-d','-s',session,'bash',remote+'/'+group+'.sh']))
        launched.append(dict(group=group, core=core, tmux=session, command=command))
    save(LOCAL/'started.json', dict(remote=remote, manifest=manifest, resource_probe=probe,
         launched=launched, formal_experiment=False, gpu_used=False, credentials_in_payload=False,
         max_seconds_per_job=900, outer_test_cases_used=0, isolated_pyvrp_014=args.isolated_pyvrp,
         recovery_of='run01 PyVRP 0.11.3 incompatible add_location API' if args.isolated_pyvrp else None))
    print(json.dumps(dict(status='STARTED', jobs=[dict(group=j['group'],core=j['core']) for j in launched], files=len(manifest))))


def collect(client, final=False):
    remote = json.loads((LOCAL/'started.json').read_text())['remote']
    sftp = client.open_sftp()
    try:
        state = {}
        groups=[j['group'] for j in json.loads((LOCAL/'started.json').read_text())['launched']]
        for group in groups:
            try:
                with sftp.open(remote+'/'+group+'.exit') as f: code=int(f.read())
            except FileNotFoundError: code=None
            try:
                with sftp.open(remote+'/'+group+'.log') as f: log=f.read().decode('utf-8','replace')
            except FileNotFoundError:log=''
            state[group] = dict(exit_code=code, completed_log_lines=len(log.splitlines()), last_line=log.splitlines()[-1:] )
            (LOCAL/(group+'.log')).write_text(log, encoding='utf-8')
            if code is not None:
                (LOCAL/(group+'.exit')).write_text(str(code))
        if final:
            if any(v['exit_code'] is None for v in state.values()):raise RuntimeError('jobs still running')
            import stat
            def fetch(r, l):
                l.mkdir(parents=True, exist_ok=True)
                for e in sftp.listdir_attr(r):
                    rp, lp=r+'/'+e.filename,l/e.filename
                    if stat.S_ISDIR(e.st_mode):fetch(rp,lp)
                    elif stat.S_ISREG(e.st_mode):sftp.get(rp,str(lp))
                    else:raise ValueError('unexpected remote link')
            fetch(remote+'/outputs', LOCAL/'outputs')
            for name in ('install.log', 'install.exit'):
                try:sftp.get(remote+'/'+name,str(LOCAL/name))
                except FileNotFoundError:pass
    finally:sftp.close()
    if final:
        verify = json.loads(remote_code(client, '''import pathlib,json,hashlib
r=pathlib.Path(%r);w=r/'workspace';m=json.loads((w/'payload_manifest.json').read_text())
assert all(hashlib.sha256((w/n).read_bytes()).hexdigest()==h for n,h in m.items())
print(json.dumps({p.relative_to(r/'outputs').as_posix():hashlib.sha256(p.read_bytes()).hexdigest() for p in (r/'outputs').rglob('*.json')}))''' % remote))
        assert all(hashlib.sha256((LOCAL/'outputs'/n).read_bytes()).hexdigest()==h for n,h in verify.items())
        save(LOCAL/'download_verification.json',dict(remote_outputs=verify, verified=len(verify), source_manifest_unchanged=True))
    save(LOCAL/'status.json',state)
    print(json.dumps(state))


def main():
    global LOCAL
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('action',choices=['start','status','fetch'])
    p.add_argument('--label',choices=['run01','run02','run03'],default='run01')
    p.add_argument('--groups',nargs='+',choices=['main','controls'],default=['main','controls'])
    p.add_argument('--methods',nargs='+',choices=['alns','vns','ortools','pyvrp'])
    p.add_argument('--isolated-pyvrp',action='store_true')
    a=p.parse_args()
    LOCAL=LOCAL.parent/a.label
    c,settings=ssh.connect(ROOT/'.vscode/sftp.json')
    try:
        if a.action=='start':start(c,settings,a)
        else:collect(c,final=a.action=='fetch')
    finally:c.close()


if __name__=='__main__':main()
