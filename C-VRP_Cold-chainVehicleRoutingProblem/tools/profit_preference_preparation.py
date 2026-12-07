"""One CPU-only preparation job on the 5090 host; no training or routing."""
import argparse
import hashlib
import io
import json
from pathlib import Path
import shlex
import shutil
import zipfile
import static_profit_remote as b
from heatmap_refresh_remote import probe

E, ROOT = b.EXT, b.ROOT
O=E/'results/static_delivery/profit_preference_preparation_20261022'
REMOTE='/home/hzeng/project/MASKCO-Main/C-VRP_Cold-chainVehicleRoutingProblem/research/profit_preference_preparation_20261022/prep01'
CASES=('r101','r201','rc101','rc201')
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def read(p):return json.loads(p.read_text(encoding='utf-8'))
def save(p,x):
    with p.open('x',encoding='utf-8') as f:json.dump(x,f,indent=2,ensure_ascii=False)


def register():
    catalog=[];m=E/'results/static_delivery/alns_mechanism_20261021/remote'
    for case in CASES:
        for seed in (1000,1001):
            parent=m/('rc2' if case.startswith('rc') else 'r2')/f'outputs/mechanism/{case}_{seed}_fixed_trained_alns.json'
            p=m/f'probes2/outputs/mechanism/{case}_{seed}_same_state_probes.json'
            assert read(p)['parent_sha256']==sha(parent)
            catalog.append(dict(case=case,path=p.relative_to(E).as_posix(),family='probes',parent=parent.relative_to(E).as_posix()))
            for regime in ('fixed','wall'):
                for arm in ('original_alns','base_maskco','trained_alns','shuffled_alns'):
                    group='cpu' if arm=='original_alns' else ('rc2' if case.startswith('rc') else ('r' if arm=='base_maskco' else 'r2'))
                    p=m/group/f'outputs/mechanism/{case}_{seed}_{regime}_{arm}.json';assert p.exists(),p
                    catalog.append(dict(case=case,path=p.relative_to(E).as_posix(),family='m1',arm=arm))
            for regime in ('fixed','wall'):
                for policy in ('best_only','unconditional_feasible'):
                    for rank in ('trained','shuffled','distance_top8'):
                        p=E/f'results/static_delivery/wm_mechanism_20261021/remote/wm01/outputs/wm/{case}_{seed}_{regime}_{policy}_{rank}.json'
                        assert p.exists(),p
                        catalog.append(dict(case=case,path=p.relative_to(E).as_posix(),family='wm',arm=rank))
    for study,plan_name,label,folder in [('heatmap_refresh','heatmap_refresh_execution_v1','refresh01','refresh'),('teacher4_pair','teacher4_pair_execution_v1','pair01','pair')]:
        plan=read(E/f'configs/static_delivery/{plan_name}.json')
        for i,spec in enumerate(plan['runs']):
            assert spec['case'] in CASES and spec['seed'] in (1000,1001)
            p=E/f'results/static_delivery/{study}_20261022/remote/{label}/outputs/{folder}/cell_{i:02d}.json';assert p.exists(),p
            catalog.append(dict(case=spec['case'],path=p.relative_to(E).as_posix(),family=study,arm=spec.get('arm',spec.get('model_arm'))))
    save(O/'source_catalog.json',catalog)
    policy=dict(schema='static-profit-scope-v1',status='ACTIVE_ACCESS_POLICY',scope_id='profit-preference-preparation-v1',
        allowed=[dict(case=c,fold=0,role='train') for c in CASES],operations=[],artifacts=[])
    save(E/'configs/static_delivery/profit_preference_preparation_access_v1.json',policy)
    save(O/'registration.json',dict(status='PREPARATION_ONLY',cases=CASES,condition=dict(profile='main_Product1',minimum_quality=.8,value_multiplier=1),
        source_files=len(catalog),selection='all saved traces/probes from named train-only runs; no objective-selected sources',
        equality='same task/condition/partial routes/pending set AND base unbridged visible adjacency',
        pairs='deduplicated route sets preserving direction; separately reconstructed and current-solution anchors',
        exclusions='incomplete/no saved candidate routes; not a completion of same partial; ties/unequal K ineligible for proposed loss',
        gap_bins_U=[1,10,100],near_best='both within1U of observed context pool best; no optimality claim',
        runtime=dict(host='5090',cpu=1,threads=1,gpu=False,total_cap_s=1200),
        validation_added=0,parent_validation_used=12,training=0,search=0,collection=0,monitor='PAUSED',STOP=['teacher4','refresh','WM','m1']))
    print(json.dumps(dict(registered=True,files=len(catalog))))


def start():
    local=O/'remote/prep01';local.mkdir(parents=True,exist_ok=False)
    files=set(E/r['path'] for r in read(O/'source_catalog.json'))
    files.update(E/r['parent'] for r in read(O/'source_catalog.json') if 'parent' in r)
    files.update((E/'scripts/static_profit').glob('*.py'))
    files.update((ROOT/'MASKCO_code').rglob('*.py'))
    files.update([E/'scripts/project_paths.py',E/'tools/prepare_profit_preference.py',E/'tools/gvns_replay_engineering.py',
        E/'tools/preflight_publication_model_v1.py',E/'scripts/tests/test_profit_preference.py',O/'source_catalog.json',O/'registration.json',
        E/'configs/static_delivery/publication_model_v1.json',E/'configs/static_delivery/profit_preference_preparation_access_v1.json',
        E/'results/static_delivery/publication_protocol_v1_preflight_20261021/geometry_folds.json'])
    files.update((E/'comparisons/static_coldchain/adapters').glob('publication_model_v1*.py'))
    data=E/read(E/'configs/static_delivery/publication_model_v1.json')['dataset']['root']
    files.update(p for p in data.glob('*.txt') if p.stem.lower() in CASES)
    manifest={p.relative_to(ROOT).as_posix():sha(p) for p in sorted(files)}
    with zipfile.ZipFile(local/'payload.zip','x',zipfile.ZIP_DEFLATED) as z:
        for name in manifest:z.write(ROOT/name,name)
        z.writestr('payload_manifest.json',json.dumps(manifest))
    client,settings=b.ssh.connect(ROOT/'.vscode/sftp.json')
    try:
        snap=probe(client,settings['remotePath']);cpu=min(snap['affinity'],key=lambda x:(snap['cpu_percent'][x],x))
        assert snap['cpu_percent'][cpu]<20 and snap['available_memory_GB']>16 and snap['disk_free_GB']>5
        snap['selected_cpu']=cpu;save(local/'resource_snapshot.json',snap)
        s=client.open_sftp()
        try:
            try:s.lstat(REMOTE)
            except FileNotFoundError:b.ssh.parents(s,REMOTE)
            else:raise ValueError('preparation namespace exists; no duplicate start')
            s.put(str(local/'payload.zip'),REMOTE+'/payload.zip')
        finally:s.close()
        code="""import pathlib,zipfile,json,hashlib
r=pathlib.Path(%r);w=r/'workspace';w.mkdir()
with zipfile.ZipFile(r/'payload.zip') as z:z.extractall(w)
m=json.loads((w/'payload_manifest.json').read_text());assert all(hashlib.sha256((w/n).read_bytes()).hexdigest()==h for n,h in m.items())
print(len(m))"""%REMOTE
        count=b.ssh.execute(client,b.PYTHON+' -B -c '+shlex.quote(code))
        work=REMOTE+'/workspace';ext=work+'/'+E.name
        script=f'''#!/bin/bash
set -u
cd {shlex.quote(work)}
export JAX_PLATFORMS=cpu OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 NUMEXPR_NUM_THREADS=1
export PYTHONPATH={ext}/scripts/static_profit:{ext}/scripts/tests:{ext}/tools
date -u +%FT%TZ > {REMOTE}/started_utc.txt
taskset -c {cpu} {b.PYTHON} -B -m unittest test_profit_preference > {REMOTE}/tests.log 2>&1
test_rc=$?
echo "$test_rc" > {REMOTE}/tests_exit_code.txt
if [ "$test_rc" -ne 0 ]; then echo "$test_rc" > {REMOTE}/exit_code.txt; exit "$test_rc"; fi
timeout 1200s taskset -c {cpu} {b.PYTHON} -B {ext}/tools/prepare_profit_preference.py --catalog {ext}/results/static_delivery/profit_preference_preparation_20261022/source_catalog.json --out {REMOTE}/outputs > {REMOTE}/worker.log 2>&1
rc=$?
echo "$rc" > {REMOTE}/exit_code.txt
date -u +%FT%TZ > {REMOTE}/finished_utc.txt
'''
        (local/'run.sh').write_bytes(script.encode())
        s=client.open_sftp();s.put(str(local/'run.sh'),REMOTE+'/run.sh');s.close()
        session='profit_preference_prep_20261022_prep01'
        assert not b.ssh.execute(client,'tmux has-session -t '+session+' 2>/dev/null; echo $?').strip()=='0'
        b.ssh.execute(client,'tmux new-session -d -s '+session+' bash '+shlex.quote(REMOTE+'/run.sh'))
        save(local/'started.json',dict(remote=REMOTE,session=session,cpu=cpu,gpu=False,total_cap_s=1200,payload_files=int(count),manifest=manifest))
        print(json.dumps(dict(started=True,cpu=cpu,remote=REMOTE)))
    finally:client.close()


def pull():
    local=O/'remote/prep01';client,_=b.ssh.connect(ROOT/'.vscode/sftp.json')
    try:
        status='for n in tests.log worker.log exit_code.txt; do p='+shlex.quote(REMOTE)+'/"$n"; if [ -f "$p" ]; then tail -n 3 "$p"; fi; done'
        print(b.ssh.execute(client,status))
        code="""import pathlib,json,hashlib
r=pathlib.Path(%r);files=[p for p in (r/'outputs').glob('*') if p.is_file()]+[r/n for n in ['tests.log','tests_exit_code.txt','worker.log','exit_code.txt','started_utc.txt','finished_utc.txt'] if (r/n).exists()]
print(json.dumps({str(p.relative_to(r)):hashlib.sha256(p.read_bytes()).hexdigest() for p in files}))"""%REMOTE
        m=json.loads(b.ssh.execute(client,b.PYTHON+' -B -c '+shlex.quote(code)))
        s=client.open_sftp()
        archive=None
        if 'exit_code.txt' in m:
            archive_code="""import pathlib,zipfile,hashlib
r=pathlib.Path(%r);p=r/'preparation_outputs.zip'
if not p.exists():
 with zipfile.ZipFile(p,'x',zipfile.ZIP_DEFLATED) as z:
  for f in (r/'outputs').glob('*'):
   if f.is_file():z.write(f,str(f.relative_to(r)))
print(hashlib.sha256(p.read_bytes()).hexdigest())"""%REMOTE
            h=b.ssh.execute(client,b.PYTHON+' -B -c '+shlex.quote(archive_code)).strip()
            p=local/'preparation_outputs.zip'
            if not p.exists():s.get(REMOTE+'/preparation_outputs.zip',str(p))
            assert sha(p)==h
            archive=zipfile.ZipFile(p)
        for name,h in m.items():
            if 'exit_code.txt' not in m and name=='worker.log':continue
            dest=local/name;dest.parent.mkdir(parents=True,exist_ok=True)
            if name=='worker.log' and dest.exists() and sha(dest)!=h:
                dest=local/'worker_final.log'
            if not dest.exists():
                if archive is not None and name.startswith('outputs/'):
                    with archive.open(name) as src,dest.open('xb') as dst:shutil.copyfileobj(src,dst)
                else:s.get(REMOTE+'/'+name,str(dest))
            assert sha(dest)==h,name
        if archive is not None:archive.close()
        s.close()
        if (local/'exit_code.txt').exists():save(local/'download_verification.json',dict(files=m,all_match=True))
    finally:client.close()


def tests():
    local=O/'remote/prep01';record=read(local/'started.json');cpu=record['cpu']
    client,_=b.ssh.connect(ROOT/'.vscode/sftp.json');remote=REMOTE+'/math02'
    try:
        assert b.ssh.execute(client,'cat '+shlex.quote(REMOTE+'/exit_code.txt')).strip()=='0','wait for inventory completion'
        names=[n for n in record['manifest'] if '/results/' not in n or n.endswith('/geometry_folds.json')]
        names.append((E/'tools/summarize_profit_preference.py').relative_to(ROOT).as_posix())
        files={n:sha(ROOT/n) for n in names}
        payload=local/'math02_payload.zip'
        with zipfile.ZipFile(payload,'x',zipfile.ZIP_DEFLATED) as z:
            for name in files:z.write(ROOT/name,name)
            z.writestr('payload_manifest.json',json.dumps(files))
        s=client.open_sftp()
        try:
            try:s.lstat(remote)
            except FileNotFoundError:b.ssh.parents(s,remote)
            else:raise ValueError('math02 exists')
            s.put(str(payload),remote+'/payload.zip')
        finally:s.close()
        code="""import pathlib,zipfile,json,hashlib
r=pathlib.Path(%r);w=r/'workspace';w.mkdir()
with zipfile.ZipFile(r/'payload.zip') as z:z.extractall(w)
m=json.loads((w/'payload_manifest.json').read_text());assert all(hashlib.sha256((w/n).read_bytes()).hexdigest()==h for n,h in m.items())
print(len(m))"""%remote
        count=b.ssh.execute(client,b.PYTHON+' -B -c '+shlex.quote(code))
        ext=remote+'/workspace/'+E.name
        script=f'''#!/bin/bash
set -u
export JAX_PLATFORMS=cpu OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 NUMEXPR_NUM_THREADS=1
export PYTHONPATH={ext}/scripts/static_profit:{ext}/scripts/tests:{ext}/tools
taskset -c {cpu} {b.PYTHON} -B -m unittest test_profit_preference > {REMOTE}/outputs/final_tests.log 2>&1
rc=$?
if [ "$rc" -eq 0 ]; then timeout 300s taskset -c {cpu} {b.PYTHON} -B {ext}/tools/summarize_profit_preference.py {REMOTE}/outputs > {REMOTE}/outputs/pair_analysis.log 2>&1; rc=$?; fi
echo "$rc" > {REMOTE}/outputs/final_tests_exit_code.txt
'''
        p=local/'math02_run.sh';p.write_bytes(script.encode())
        s=client.open_sftp();s.put(str(p),remote+'/run.sh');s.close()
        b.ssh.execute(client,'tmux new-session -d -s profit_preference_math02 bash '+shlex.quote(remote+'/run.sh'))
        save(local/'math02_started.json',dict(remote=remote,cpu=cpu,threads=1,gpu=False,cap_s=300,files=files,payload_files=int(count),
            training=0,search=0,neural_model_forwards=0,purpose='final algebra and saved-pair input-interface check'))
        print(json.dumps(dict(started_math02=True,cpu=cpu)))
    finally:client.close()


def derived():
    """Preserve initial summary and add cross-context duplication/collision examples."""
    local=O/'remote/prep01';cpu=read(local/'started.json')['cpu']
    client,_=b.ssh.connect(ROOT/'.vscode/sftp.json');remote=REMOTE+'/derived03'
    try:
        assert b.ssh.execute(client,'cat '+shlex.quote(REMOTE+'/outputs/final_tests_exit_code.txt')).strip()=='0'
        source=E/'tools/summarize_profit_preference.py'
        s=client.open_sftp()
        try:
            try:s.lstat(remote)
            except FileNotFoundError:b.ssh.parents(s,remote)
            else:raise ValueError('derived03 already exists')
            s.put(str(source),remote+'/summarize_profit_preference.py')
        finally:s.close()
        ext=REMOTE+'/math02/workspace/'+E.name
        script=f'''#!/bin/bash
export JAX_PLATFORMS=cpu OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 NUMEXPR_NUM_THREADS=1
export PYTHONPATH={ext}/scripts:{ext}/scripts/static_profit:{ext}/tools
timeout 300s taskset -c {cpu} {b.PYTHON} -B {remote}/summarize_profit_preference.py {REMOTE}/outputs --tag _v2 > {REMOTE}/outputs/derived_summary.log 2>&1
echo "$?" > {REMOTE}/outputs/derived_summary_exit_code.txt
'''
        p=local/'derived03_run.sh';p.write_bytes(script.encode())
        s=client.open_sftp();s.put(str(p),remote+'/run.sh');s.close()
        b.ssh.execute(client,'tmux new-session -d -s profit_preference_derived03 bash '+shlex.quote(remote+'/run.sh'))
        save(local/'derived03_started.json',dict(remote=remote,cpu=cpu,gpu=False,cap_s=300,source_sha256=sha(source),
             purpose='cross-context full-route-pair duplicate count and actual anchor collision examples',training=0,search=0))
        print(json.dumps(dict(started_derived=True)))
    finally:client.close()


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('action',choices=['register','start','pull','tests','derived']);a=p.parse_args()
    globals()[a.action]()
