"""Deploy and follow the isolated Linux round142 comparison."""

import argparse
import json
from pathlib import Path, PurePosixPath
import shlex
import sys
import tarfile
from time import sleep

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / 'round15'))
from deploy_smoke import RESOURCE, connect, mkdir, remote_python, transport, PYTHON

transport.LOCAL = HERE
BASE = PurePosixPath('/home/hzeng/project/MASKCO-Main')
REMOTE = BASE / '_maskco_v2_20261208' / 'round142'
SESSION = 'maskco_v2_round142'
RUNNER = REMOTE / 'bundle/research/maskco_v2_20261203/round142/runner.py'
VENDOR_SOURCE = BASE / '_maskco_v2_20261204/v1_matched01/vendor'


def write(path, value):
    with path.open('x', encoding='utf-8') as stream:
        json.dump(value, stream, indent=2, allow_nan=False)
        stream.write('\n')


def state(client):
    return json.loads(remote_python(client, f'''import json, os, subprocess, sys, shutil
from pathlib import Path
p=Path({str(REMOTE)!r}); base=Path({str(BASE)!r})
sessions=subprocess.run(['tmux','list-sessions','-F','#{{session_name}}'],capture_output=True,text=True).stdout.splitlines()
def read(name):
 q=p/name
 return json.loads(q.read_text()) if q.is_file() else None
def tail(name):
 q=p/name
 return q.read_text(errors='replace')[-1800:] if q.is_file() else None
def log_tails(name):
 d=p/name
 return {{q.name:tail(q.relative_to(p)) for q in sorted(d.glob('cpu*.log'))}}
smoke=read('smoke01/summary.json'); formal=read('formal01/summary.json')
smoke_exit=read('smoke.exit'); batch_exit=read('batch.exit')
print(json.dumps(dict(python=sys.version.split()[0],gxx=shutil.which('g++'),exists=p.exists(),
 vendor=Path({str(VENDOR_SOURCE)!r}).is_dir(),
 prepared=read('bundle_receipt.json'),smoke={{k:v for k,v in smoke.items() if k!='records'}} if smoke else None,
 smoke_exit=smoke_exit,formal={{k:v for k,v in formal.items() if k!='records'}} if formal else None,batch_exit=batch_exit,
 smoke_diagnostics=log_tails('smoke01') if smoke_exit not in (None,0) else None,
 batch_diagnostics=log_tails('formal01') if batch_exit not in (None,0) else None,
 smoke_driver=tail('smoke.log') if smoke_exit not in (None,0) else None,
 batch_driver=tail('batch.log') if batch_exit not in (None,0) else None,
 accepted_blocks=len(list((p/'formal01/blocks').glob('*.json'))),
 active=[s for s in sessions if '142' in s],
 matching_dirs=[x.relative_to(base).as_posix() for x in base.glob('_maskco*v2*/round142*') if x.is_dir()])))'''))


def choose(resources, count):
    eligible = [row for row in resources['cores'] if row['max_sibling_load'] < 40]
    if len(eligible) < count or resources['available_ram_GiB'] < max(4, count * 2) or resources['free_disk_GiB'] < 2:
        raise RuntimeError(f'Linux resource admission did not pass for {count} physical cores')
    return [item['cpu'] for item in eligible[:count]]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('mode', choices=('inspect', 'deploy', 'sync-runner', 'smoke', 'batch', 'poll', 'wait-smoke', 'wait-batch', 'pull'))
    parser.add_argument('--receipt', required=True, type=Path)
    parser.add_argument('--archive', type=Path)
    parser.add_argument('--output', type=Path)
    parser.add_argument('--workers', type=int, default=3)
    args = parser.parse_args()
    with connect() as client:
        current = state(client)
        receipt = {'mode': args.mode, 'before': current}
        if args.mode in ('wait-smoke', 'wait-batch'):
            key = 'smoke_exit' if args.mode == 'wait-smoke' else 'batch_exit'
            prior = None
            while current[key] is None and current['active']:
                count = current['accepted_blocks']
                if count != prior:
                    print(f'{count}/30 complete formal blocks' if key == 'batch_exit' else 'Smoke active', flush=True)
                    prior = count
                sleep(25)
                current = state(client)
            receipt['after'] = current
            write(args.receipt, receipt)
            print(json.dumps(current, ensure_ascii=False), flush=True)
            return
        if args.mode in ('inspect', 'smoke', 'batch'):
            receipt['resources'] = json.loads(remote_python(client, RESOURCE))
        if args.mode == 'deploy':
            deploy(client, current, args.archive)
        elif args.mode == 'sync-runner':
            if not current['prepared'] or current['active'] or current['smoke_exit'] is not None:
                raise RuntimeError('Runner updates apply only to a staged deployment before its first smoke.')
            with client.open_sftp() as sftp:
                for name in ('runner.py', 'v2_arms.py', 'v1_native.py'):
                    sftp.put(str(HERE / name), str(RUNNER.parent / name), confirm=True)
        elif args.mode in ('smoke', 'batch'):
            count = 1 if args.mode == 'smoke' else args.workers
            try:
                cpus = choose(receipt['resources'], count)
                launch(client, current, args.mode, cpus)
                receipt['cpus'] = cpus
            except RuntimeError as error:
                receipt['error'] = str(error)
                write(args.receipt, receipt)
                raise
        elif args.mode == 'pull':
            pull(client, current, args.output)
        receipt['after'] = state(client)
        write(args.receipt, receipt)
        print(json.dumps({key: value for key, value in receipt.items() if key != 'resources'}, ensure_ascii=False))


def deploy(client, current, archive):
    if current['exists'] or current['active'] or current['matching_dirs']:
        raise RuntimeError('A round142 deployment already exists. Inspect it before acting.')
    if not current['gxx'] or archive is None:
        raise RuntimeError('Linux compiler and local bundle are needed.')
    with client.open_sftp() as sftp:
        mkdir(sftp, REMOTE.parent)
        sftp.mkdir(str(REMOTE))
        sftp.put(str(archive), str(REMOTE / 'bundle.tar.gz'), confirm=True)
    remote_python(client, f'''from pathlib import Path
import importlib.metadata as md,json,shutil,subprocess,sys,tarfile
p=Path({str(REMOTE)!r})
(p/'bundle').mkdir()
with tarfile.open(p/'bundle.tar.gz') as tar: tar.extractall(p/'bundle')
vendor=p/'vendor'
if Path({str(VENDOR_SOURCE)!r}).is_dir():
 shutil.copytree({str(VENDOR_SOURCE)!r},vendor)
else:
 with (p/'vendor.log').open('x') as log:
  subprocess.run([sys.executable,'-m','pip','install','--disable-pip-version-check','--no-deps','--only-binary=:all:','--target',str(vendor),'numba==0.61.2','llvmlite==0.44.0'],stdout=log,stderr=subprocess.STDOUT,check=True)
round_dir=p/'bundle/research/maskco_v2_20261203/round142'
native=p/'bundle/research/maskco_v2_20261203/round47/size01/sized_split.cpp'
subprocess.run(['g++','-O3','-std=c++17','-shared','-fPIC','-D__declspec(x)=',str(native),'-o',str(round_dir/'sized_split.so')],check=True)
with (p/'bundle_receipt.json').open('x') as f:
 json.dump(dict(status='DEPLOYED',files=sum(q.is_file() for q in (p/'bundle').rglob('*')),
  vendor={{d.metadata['Name']:d.version for d in md.distributions(path=[str(vendor)])}},
  runtime={{n:md.version(n) for n in ('numpy','jax','jaxlib','flax','psutil')}}),f)
''')


def launch(client, current, mode, cpus):
    if not current['prepared'] or current['active']:
        raise RuntimeError('Need the deployed bundle and a free round142 session.')
    if mode == 'smoke' and (current['smoke'] or current['smoke_exit'] is not None):
        raise RuntimeError('Inspect the prior smoke receipt before attempting another.')
    if mode == 'batch' and (current['smoke_exit'] != 0 or not current['smoke'] or current['smoke']['status'] != 'PASS'
                            or current['formal'] or current['batch_exit'] is not None or current['accepted_blocks']):
        raise RuntimeError('The common-start, clock, and accepted-trajectory smoke must pass before first batch launch.')
    output = REMOTE / ('smoke01' if mode == 'smoke' else 'formal01')
    command = ['env', f'PYTHONPATH={REMOTE}/vendor', 'JAX_PLATFORMS=cpu', 'CUDA_VISIBLE_DEVICES=',
               'OMP_NUM_THREADS=1', 'OPENBLAS_NUM_THREADS=1', 'MKL_NUM_THREADS=1', 'NUMBA_NUM_THREADS=1',
               PYTHON, '-B', str(RUNNER), '--output', str(output), '--cpus', *map(str, cpus)]
    if mode == 'smoke':
        command.append('--smoke')
    script = REMOTE / f'{mode}.sh'
    payload = ('#!/bin/bash\n' + shlex.join(command) + ' > ' + shlex.quote(str(REMOTE / f'{mode}.log')) + ' 2>&1\n'
               'result=$?\nprintf "%s\\n" "$result" > ' + shlex.quote(str(REMOTE / f'{mode}.exit')) + '\nexit "$result"\n')
    with client.open_sftp() as sftp:
        try:
            script_size = sftp.stat(str(script)).st_size
        except FileNotFoundError:
            script_size = None
        if script_size not in (None, 0):
            raise RuntimeError('The launch script already has content. Inspect the existing run.')
        with sftp.file(str(script), 'wx' if script_size is None else 'w') as stream:
            stream.write(payload)
    transport.remote_exec(client, shlex.join(['tmux', 'new-session', '-d', '-s', SESSION, 'bash', str(script)]))


def pull(client, current, output):
    if output is None or current['active']:
        raise RuntimeError('Specify a local destination and wait until the worker has exited.')
    output.mkdir(parents=True, exist_ok=False)
    with client.open_sftp() as sftp:
        for name in ('smoke.log', 'batch.log', 'smoke.exit', 'batch.exit', 'bundle_receipt.json'):
            try:
                sftp.get(str(REMOTE / name), str(output / name))
            except FileNotFoundError:
                continue
        for name in ('smoke01', 'formal01'):
            if (name == 'smoke01' and current['smoke_exit'] is None) or (name == 'formal01' and current['batch_exit'] is None):
                continue
            remote = REMOTE / f'{name}.tar.gz'
            remote_python(client, f'''from pathlib import Path
import tarfile
p=Path({str(REMOTE)!r})
with tarfile.open({str(remote)!r},'w:gz') as tar: tar.add(p/{name!r},arcname={name!r})
''')
            local = output / remote.name
            sftp.get(str(remote), str(local))
            with tarfile.open(local) as tar:
                tar.extractall(output, filter='data')


if __name__ == '__main__':
    main()
