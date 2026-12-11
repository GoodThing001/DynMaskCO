"""Stage the development-only ablations beside the original Linux round142 bundle."""

from argparse import ArgumentParser
import importlib.util
import json
from pathlib import Path
from time import sleep

HERE = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location('round142_remote', HERE.parent / 'round142/remote.py')
remote = importlib.util.module_from_spec(spec)
spec.loader.exec_module(remote)
OLD = remote.REMOTE
remote.REMOTE = OLD.with_name('round142_development143')
remote.SESSION = 'maskco_v2_round142_r143'
remote.RUNNER = remote.REMOTE / 'bundle/research/maskco_v2_20261203/round143/ablation_runner.py'
remote.transport.LOCAL = HERE


def stage(client, state):
    if state['exists'] or state['active']:
        raise RuntimeError('The ablation deployment exists or a related process is active')
    with client.open_sftp() as sftp:
        sftp.mkdir(str(remote.REMOTE))
        for name in ('ablation_runner.py', 'variants.py', 'PROTOCOL.md'):
            sftp.put(str(HERE / name), str(remote.REMOTE / name), confirm=True)
    remote.remote_python(client, f'''from pathlib import Path
import shutil,json,importlib.metadata as md
old=Path({str(OLD)!r}); p=Path({str(remote.REMOTE)!r}); runner=Path({str(remote.RUNNER)!r})
prior=json.loads((old/'formal01/summary.json').read_text()); env=json.loads((old/'bundle_receipt.json').read_text())
if prior['status']!='PASS' or prior['endpoints']!=90 or (old/'batch.exit').read_text().strip()!='0':
 raise ValueError('Round142 source deployment is not associated with a completed comparison')
runtime={{n:md.version(n) for n in env['runtime']}}
if runtime!=env['runtime']: raise ValueError('Shared numeric runtime no longer matches round142')
shutil.copytree(old/'bundle',p/'bundle'); shutil.copytree(old/'vendor',p/'vendor')
runner.parent.mkdir()
for n in ('ablation_runner.py','variants.py','PROTOCOL.md'): shutil.copyfile(p/n,runner.parent/n)
with (p/'bundle_receipt.json').open('x') as f:
 json.dump(dict(status='DEPLOYED',runtime=runtime,source='round142 audited Linux development-only bundle'),f)
''')


def main():
    p = ArgumentParser(description=__doc__)
    p.add_argument('mode', choices=('inspect','deploy','smoke','batch','poll','wait-smoke','wait-batch','pull'))
    p.add_argument('--receipt', required=True, type=Path)
    p.add_argument('--workers', type=int, default=15)
    p.add_argument('--output', type=Path)
    args = p.parse_args()
    with remote.connect() as client:
        current = remote.state(client)
        receipt = dict(mode=args.mode, before=current)
        if args.mode in ('inspect', 'smoke', 'batch'):
            receipt['resources'] = json.loads(remote.remote_python(client, remote.RESOURCE))
        if args.mode == 'deploy':
            stage(client, current)
        elif args.mode in ('smoke','batch'):
            cpus = remote.choose(receipt['resources'], 1 if args.mode=='smoke' else args.workers)
            if args.mode=='batch' and (not current['smoke'] or current['smoke']['endpoints'] != 10):
                raise ValueError('The five-arm smoke must independently replay all ten endpoints before launch')
            remote.launch(client, current, args.mode, cpus)
            receipt['cpus'] = cpus
        elif args.mode in ('wait-smoke','wait-batch'):
            key = 'smoke_exit' if args.mode=='wait-smoke' else 'batch_exit'
            old = None
            while current[key] is None and remote.SESSION in current['active']:
                count = current['accepted_blocks']
                if old != count:
                    print(f'{count}/30 complete development blocks' if key=='batch_exit' else 'Five-arm smoke active', flush=True)
                    old = count
                sleep(25)
                current = remote.state(client)
        elif args.mode == 'pull':
            remote.pull(client, current, args.output)
        receipt['after'] = remote.state(client)
        remote.write(args.receipt, receipt)
        print(json.dumps({k: v for k,v in receipt.items() if k not in ('resources','before')}, ensure_ascii=False), flush=True)


if __name__ == '__main__':
    main()
