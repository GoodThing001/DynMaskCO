"""Launch once and recover either isolated development experiment."""

from argparse import ArgumentParser
import importlib.util
import json
from pathlib import Path
from time import sleep

HERE = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location('round142_remote', HERE.parent/'round142/remote.py')
remote = importlib.util.module_from_spec(spec)
spec.loader.exec_module(remote)
BASE = remote.REMOTE
EXPERIMENTS = {
    'masked': ('round144', 'masked_rollout.py', ('masked_rollout.py', 'parents.json', 'PROTOCOL.md'), 4, 60),
    'budget': ('round145', 'budget_runner.py', ('budget_runner.py', 'PROTOCOL.md'), 12, 16),
    'pool': ('round146', 'pool_runner.py', ('pool_runner.py', 'recombine.py', 'PROTOCOL.md'), 8, 20),
    'memo': ('round147', 'memo_runner.py', ('memo_runner.py', 'kernel.py', 'qualify.py', 'memo.inc',
                                           'heat_cases.json', 'heatmaps.npz', 'PROTOCOL.md'), 8, 20),
    'native': ('round148', 'native_runner.py', ('native_runner.py', 'kernel.py', 'qualify.py', 'slot_heap.inc',
                                               'heat_cases.json', 'heatmaps.npz', 'PROTOCOL.md'), 8, 20),
    'graph': ('round150', 'online.py', ('online.py', 'graph_suffix.py', 'PROTOCOL.md'), 12, 20),
    'midgraph': ('round151', 'online.py', ('online.py', 'midpoint.py', 'PROTOCOL.md'), 6, 30),
    'midreplay': ('round152', 'replay.py', ('replay.py', 'experiment.py', 'midpoint.py', 'parents.json', 'PROTOCOL.md'), 6, 40),
    'midverify': ('round152', 'online.py', ('online.py', 'experiment.py', 'midpoint.py', 'PROTOCOL.md'), 8, 30),
    'midscale': ('round153', 'scale.py', ('scale.py', 'native_size.py', 'midpoint.py', 'experiment.py',
                                       'panel.json', 'PROTOCOL.md'), 6, 32),
    'handoff': ('round154', 'run.py', ('run.py', 'handoff.py', 'parents.json', 'PROTOCOL.md'), 48, 32),
    'fastgraph': ('round155', 'run_fast.py', ('run_fast.py', 'fast_graph.py', 'parents.json', 'PROTOCOL.md'), 32, 32),
    'fastgraphcompact': ('round155', 'run_compact.py', ('run_compact.py', 'run_fast.py', 'fast_graph.py',
                                                     'compact_graph.py', 'parents.json', 'PROTOCOL.md',
                                                     'COMPACT_PROTOCOL.md'), 32, 32),
    'confirm500': ('confirmation500_01', 'run_confirmation.py',
                   ('run_confirmation.py', 'panel.json', 'ADMISSION.json', 'METHOD_FREEZE.md', 'PROTOCOL.md'), 4, 32),
    'resume200': ('round156', 'run200.py',
                  ('run200.py', 'resume_policy.py', 'parents.json', 'PROTOCOL.md'), 96, 24),
    'cut200': ('round157', 'cut_trial.py',
               ('cut_trial.py', 'prior_local.json', 'PROTOCOL.md'), 0, 24),
}


def deploy(client, state, local, names):
    if state['exists'] or state['active']:
        raise ValueError('This development deployment already exists or a related session is active')
    with client.open_sftp() as sftp:
        sftp.mkdir(str(remote.REMOTE))
        for name in names:
            sftp.put(str(local/name),str(remote.REMOTE/name),confirm=True)
        shared={}
        if local.name in ('round154','round155','round156','round157','confirmation500_01'):
            shared['round153']=('scale.py', 'native_size.py', 'midpoint.py', 'panel.json')
        if local.name in ('round155','round156','round157','confirmation500_01'):
            shared['round154']=('run.py', 'handoff.py')
        if local.name in ('round156','round157','confirmation500_01'):
            shared['round155']=('fast_graph.py', 'compact_graph.py', 'run_fast.py', 'parents.json')
        if local.name=='round157':
            shared['round156']=('run200.py', 'resume_policy.py')
        for folder, dependencies in shared.items():
            sftp.mkdir(str(remote.REMOTE/folder))
            for name in dependencies:
                sftp.put(str(local.parent/folder/name),str(remote.REMOTE/folder/name),confirm=True)
    remote.remote_python(client,f'''from pathlib import Path
import json,shutil,importlib.metadata as md
p=Path({str(remote.REMOTE)!r}); old=Path({str(BASE)!r}); d=Path({str(remote.RUNNER.parent)!r})
prior=json.loads((old/'formal01/summary.json').read_text()); env=json.loads((old/'bundle_receipt.json').read_text())
if prior['status']!='PASS' or prior['endpoints']!=90 or (old/'batch.exit').read_text().strip()!='0':
 raise ValueError('Source deployment lacks its complete round142 receipt')
runtime={{n:md.version(n) for n in env['runtime']}}
if runtime!=env['runtime']: raise ValueError('Shared numeric runtime changed')
shutil.copytree(old/'bundle',p/'bundle'); shutil.copytree(old/'vendor',p/'vendor'); d.mkdir()
for n in {names!r}: shutil.copyfile(p/n,d/n)
for folder in {tuple(shared)!r}: shutil.copytree(p/folder,d.parent/folder)
with (p/'bundle_receipt.json').open('x') as f: json.dump(dict(status='DEPLOYED',source='round142 development-only bundle',runtime=runtime),f)
''')


def main():
    p=ArgumentParser(description=__doc__)
    p.add_argument('experiment',choices=EXPERIMENTS)
    p.add_argument('mode',choices=('deploy','smoke','batch','wait-smoke','wait-batch','pull','poll'))
    p.add_argument('--receipt',required=True,type=Path)
    p.add_argument('--workers',type=int,default=6)
    p.add_argument('--attempt',type=int,default=1)
    p.add_argument('--output',type=Path)
    a=p.parse_args()
    folder,runner,names,smoke_count,blocks=EXPERIMENTS[a.experiment]
    local=HERE.parent/folder
    suffix='_online' if a.experiment=='midverify' else ''
    if a.experiment=='fastgraphcompact':
        suffix='_compact'
    if a.attempt!=1:
        suffix+=f'_attempt{a.attempt:02}'
    remote.REMOTE=BASE.with_name('round142_'+folder+suffix)
    remote.SESSION='maskco_v2_round142_'+folder+suffix
    remote.RUNNER=remote.REMOTE/f'bundle/research/maskco_v2_20261203/{folder}/{runner}'
    remote.transport.LOCAL=local
    if a.experiment=='midverify' and a.mode in ('deploy','smoke','batch'):
        replay=json.loads((local/'replay_return01/formal01/summary.json').read_text(encoding='utf-8'))
        if replay['status']!='PASS' or replay['blocks']!=40 or replay['endpoints']!=120:
            raise ValueError('Complete the same-parent replay before the new online comparison')
    if a.experiment=='midscale' and a.mode in ('deploy','smoke','batch'):
        verified=local.parent/'round152'
        formal=json.loads((verified/'online_return01/formal01/summary.json').read_text(encoding='utf-8'))
        replay=json.loads((verified/'online_local01.json').read_text(encoding='utf-8'))
        if (formal['status']!='PASS' or formal['endpoints']!=120 or not formal['gate']['economic_first']
                or replay['status']!='PASS' or replay['endpoints']!=120):
            raise ValueError('Scale trial requires a complete double-control pass and local endpoint replay')
    fast_graph=a.experiment in ('fastgraph','fastgraphcompact')
    if fast_graph and a.mode in ('deploy','smoke','batch'):
        name='compact_speed.json' if a.experiment=='fastgraphcompact' else 'speed.json'
        speed=json.loads((local/name).read_text(encoding='utf-8'))
        if speed['status']!='PASS' or speed['parents']!=16 or speed['timely']!=16:
            raise ValueError('The sparse graph must return within 150 ms on the registered fixed parents')
    if a.experiment=='confirm500' and a.mode in ('deploy','smoke','batch'):
        admission=json.loads((local/'ADMISSION.json').read_text(encoding='utf-8'))
        developed=local.parent/'round155'
        gate=json.loads((developed/'compact_local01.json').read_text(encoding='utf-8'))
        if admission['status']!='PASS' or len(admission['chosen'])!=16 or not gate['scale']['500']['passes_both']:
            raise ValueError('Confirmation requires the frozen development pass and the complete prospective admission')
    if a.experiment=='pool' and a.mode in ('deploy','smoke','batch'):
        replay=json.loads((local/'replay01.json').read_text(encoding='utf-8'))
        if replay['pairs']!=30 or not replay['gate']:
            raise ValueError('The development route pool must pass its registered mechanism gate')
    if a.experiment=='graph' and a.mode in ('deploy','smoke','batch'):
        replay=json.loads((local.parent/'round149/graph_pair_control01.json').read_text(encoding='utf-8'))
        if replay['endpoints']!=105 or not all(row['gate'] for row in replay['against_pair'].values()):
            raise ValueError('The V1 graph module must pass the same-parent economic control')
    with remote.connect() as client:
        current=remote.state(client)
        receipt=dict(mode=a.mode,before=current)
        if a.mode=='deploy': deploy(client,current,local,names)
        elif a.mode in ('smoke','batch'):
            receipt['resources']=json.loads(remote.remote_python(client,remote.RESOURCE))
            parallel_smoke=fast_graph or a.experiment in ('handoff','resume200')
            cpus=remote.choose(receipt['resources'],1 if a.mode=='smoke' and not parallel_smoke else a.workers)
            if a.mode=='batch' and (not current['smoke'] or current['smoke']['endpoints']!=smoke_count):
                raise ValueError('The full planned smoke replay is required before formal launch')
            if a.mode=='batch' and fast_graph and not current['smoke']['gate']:
                raise ValueError('The same-parent sparse graph did not pass the added-value gate')
            if a.mode=='batch' and a.experiment=='confirm500' and current['smoke']['graph_accepted']<1:
                raise ValueError('The known development smoke must record an accepted four-neighbor graph')
            remote.launch(client,current,a.mode,cpus)
            receipt['cpus']=cpus
        elif a.mode in ('wait-smoke','wait-batch'):
            key='smoke_exit' if a.mode=='wait-smoke' else 'batch_exit'
            prior=None
            while current[key] is None and remote.SESSION in current['active']:
                count=current['accepted_blocks']
                if count!=prior:
                    print(f'{count}/{blocks} complete blocks' if key=='batch_exit' else 'Smoke active',flush=True)
                    prior=count
                sleep(20)
                current=remote.state(client)
        elif a.mode=='pull': remote.pull(client,current,a.output)
        receipt['after']=remote.state(client)
        remote.write(a.receipt,receipt)
        print(json.dumps({k:v for k,v in receipt.items() if k not in ('resources','before')},ensure_ascii=False),flush=True)


if __name__=='__main__': main()
