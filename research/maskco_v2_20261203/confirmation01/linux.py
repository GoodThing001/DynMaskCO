"""Stage, launch once, observe, and recover the isolated 18-day confirmation."""

import argparse
import importlib.util
import json
from pathlib import Path
from time import sleep

HERE = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location('round142_remote', HERE.parent / 'round142/remote.py')
remote = importlib.util.module_from_spec(spec)
spec.loader.exec_module(remote)
OLD = remote.REMOTE
remote.REMOTE = OLD.with_name('round142_confirm01')
remote.SESSION = 'maskco_v2_round142_confirm01'
remote.RUNNER = remote.REMOTE / 'bundle/research/maskco_v2_20261203/confirmation01/runner.py'
remote.transport.LOCAL = HERE


def stage(client, state, archive):
    if state['exists'] or state['active']:
        raise RuntimeError('Confirmation deployment already exists or a relevant process is active')
    with client.open_sftp() as sftp:
        sftp.mkdir(str(remote.REMOTE))
        sftp.put(str(archive), str(remote.REMOTE / 'confirmation_inputs.tar.gz'), confirm=True)
    remote.remote_python(client, f'''from pathlib import Path
from hashlib import sha256
import importlib.metadata as md,json,shutil,tarfile,subprocess,sys
old=Path({str(OLD)!r}); p=Path({str(remote.REMOTE)!r}); bundle=p/'bundle'
summary=json.loads((old/'formal01/summary.json').read_text())
if summary['status']!='PASS' or summary['endpoints']!=90 or (old/'batch.exit').read_text().strip()!='0':
 raise ValueError('Original Linux candidate matrix not complete')
shutil.copytree(old/'bundle',bundle)
shutil.copytree(old/'vendor',p/'vendor')
with tarfile.open(p/'confirmation_inputs.tar.gz') as tar: tar.extractall(bundle)
run=Path({str(remote.RUNNER)!r}); lock=json.loads((run.parent/'LOCK.json').read_text())
for rel, expected in lock['base_files'].items():
 if sha256((bundle/rel).read_bytes()).hexdigest()!=expected:
  raise ValueError('Deployed round142 asset differs: '+rel)
for name, expected in lock['confirmation_code'].items():
 if sha256((run.parent/name).read_bytes()).hexdigest()!=expected:
  raise ValueError('Confirmation code differs: '+name)
previous=json.loads((old/'bundle_receipt.json').read_text())
runtime={{name:md.version(name) for name in previous['runtime']}}
if runtime!=previous['runtime']: raise ValueError('Linux runtime differs from round142')
with (p/'bundle_receipt.json').open('x') as f:
 json.dump(dict(status='DEPLOYED',base_files=len(lock['base_files']),runtime=runtime,role='confirmation'),f)
''')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('mode', choices=('inspect', 'deploy', 'admit', 'smoke', 'batch', 'poll', 'wait-smoke', 'wait-batch', 'pull'))
    parser.add_argument('--receipt', type=Path, required=True)
    parser.add_argument('--archive', type=Path)
    parser.add_argument('--output', type=Path)
    parser.add_argument('--workers', type=int, default=9)
    args = parser.parse_args()
    with remote.connect() as client:
        current = remote.state(client)
        receipt = dict(mode=args.mode, before=current)
        if args.mode in ('inspect', 'admit', 'smoke', 'batch'):
            receipt['resources'] = json.loads(remote.remote_python(client, remote.RESOURCE))
        if args.mode == 'deploy':
            stage(client, current, args.archive)
        elif args.mode == 'admit':
            if current['active'] or not current['prepared']:
                raise ValueError('Require a prepared private deployment and no active solver')
            cpu = remote.choose(receipt['resources'], 1)[0]
            result = remote.remote_python(client, f'''from pathlib import Path
import subprocess,sys,json
run=Path({str(remote.RUNNER)!r}); out=run.parent/'linux_admission.json'
subprocess.run(['taskset','-c',{str(cpu)!r},sys.executable,'-B',str(run),'--admit',str(out)],check=True)
row=json.loads(out.read_text()); print(json.dumps(dict(status=row['status'],days=len(row['cases']),singleton_checks=row['singleton_checks'])))''')
            receipt['admission'] = json.loads(result)
        elif args.mode in ('smoke', 'batch'):
            cpus = remote.choose(receipt['resources'], 1 if args.mode == 'smoke' else args.workers)
            if args.mode == 'batch':
                checked = json.loads(remote.remote_python(client, f'''from pathlib import Path
import json
p=Path({str(remote.RUNNER.parent / 'linux_admission.json')!r}); a=json.loads(p.read_text());
print(json.dumps([a['status'],len(a['cases'])]))'''))
                if checked != ['PASS', 18]:
                    raise ValueError('All eighteen original inputs must pass Linux admission')
            remote.launch(client, current, args.mode, cpus)
            receipt['cpus'] = cpus
        elif args.mode in ('wait-smoke', 'wait-batch'):
            key = 'smoke_exit' if args.mode == 'wait-smoke' else 'batch_exit'
            prior = None
            while current[key] is None and remote.SESSION in current['active']:
                count = current['accepted_blocks']
                if count != prior:
                    print(f'{count}/54 completed blocks' if key == 'batch_exit' else 'Development smoke active', flush=True)
                    prior = count
                sleep(25)
                current = remote.state(client)
        elif args.mode == 'pull':
            remote.pull(client, current, args.output)
            with client.open_sftp() as sftp:
                sftp.get(str(remote.RUNNER.parent / 'linux_admission.json'), str(args.output / 'linux_admission.json'))
        receipt['after'] = remote.state(client)
        remote.write(args.receipt, receipt)
        print(json.dumps({k: v for k, v in receipt.items() if k not in ('resources', 'before')}, ensure_ascii=False), flush=True)


if __name__ == '__main__':
    main()
