"""Cross-study append-only identities with atomic updates and process locking.

Legacy aggregate totals are lower bounds over explicit legacy identities, never
summed as independent experiments. New reservations remain charged on failure.
"""
from __future__ import annotations
import argparse
from contextlib import contextmanager
import datetime as dt
import hashlib
import json
import os
from pathlib import Path
import sys
import tempfile
import time

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from project_paths import WORKSPACE_ROOT as ROOT, EXTENSION_ROOT as EXT

DEFAULT_LEDGER=ROOT/'CC_Compare/configs/validation_budget_global_v2.json'
CAP=12
ALIASES={
    'alns':'ALNS','vns':'VNS','ortools':'OR-Tools','pyvrp':'PyVRP',
    'attentionmodel':'AttentionModel','am':'AttentionModel','pomo':'POMO',
    'cada':'CaDA','deepaco':'DeepACO','routefinder':'RouteFinder','car':'CaR',
    'maskcobase':'MASKCO-base','objectiveadaptedmaskco':'MASKCO-base',
    'directedonly':'Ours-D-candidate','dcandidate':'Ours-D-candidate',
    'oursdcandidate':'Ours-D-candidate','dmaskco':'Ours-D-candidate',
    'qualityonly':'MASKCO-quality-only','qualitydirected':'MASKCO-quality-directed'}
ALIASES.update({''.join(c for c in v.lower() if c.isalnum()):v for v in list(ALIASES.values())})

def canonical(method):
    key=''.join(c for c in method.lower() if c.isalnum())
    if key not in ALIASES:raise ValueError('Unknown method identity: '+method)
    return ALIASES[key]

def read(p):return json.loads(Path(p).read_text(encoding='utf-8'))
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def key(x):return hashlib.sha256(json.dumps(x,sort_keys=True,separators=(',',':'),allow_nan=False).encode()).hexdigest()
def utc():return dt.datetime.now(dt.timezone.utc).isoformat()

def normalized(settings):
    x=json.loads(json.dumps(settings,allow_nan=False))
    x['method']=canonical(x['method']);x['fold']=int(x['fold'])
    if x['fold'] not in range(4):raise ValueError('fold must be 0..3')
    for k in ['seconds']: 
        if k in x:x[k]=float(x[k])
    for k in ['starts','seed','cpu_threads']:
        if k in x:x[k]=int(x[k])
    if 'backend' in x:x['backend']=x['backend'].lower()
    # Paths, timestamps and output/study labels do not define an experiment.
    for k in ['out','output','output_dir','study','study_id','checkpoint_path','recorded_at','receipt_path','budget_receipt']:x.pop(k,None)
    return x

def atomic(path,data):
    path=Path(path);path.parent.mkdir(parents=True,exist_ok=True)
    f=tempfile.NamedTemporaryFile(mode='w',encoding='utf-8',dir=path.parent,
        prefix=path.name+'.',suffix='.tmp',delete=False)
    try:
        with f:
            json.dump(data,f,ensure_ascii=False,indent=2,allow_nan=False);f.write('\n');f.flush();os.fsync(f.fileno())
        os.replace(f.name,path)
    finally:
        if Path(f.name).exists():Path(f.name).unlink()

@contextmanager
def locked(path,timeout=60):
    lock=Path(str(path)+'.lock');lock.parent.mkdir(parents=True,exist_ok=True)
    deadline=time.monotonic()+timeout
    while True:
        try:fd=os.open(lock,os.O_CREAT|os.O_EXCL|os.O_WRONLY,0o600);break
        except FileExistsError:
            if time.monotonic()>=deadline:raise TimeoutError('Budget lock busy; never steal a live lock')
            time.sleep(.025)
    try:
        with os.fdopen(fd,'w') as f:json.dump(dict(pid=os.getpid(),created_at=utc()),f)
        yield
    finally:lock.unlink()

def empty():return dict(schema='cross-study-validation-budget-v2',cap=CAP,buckets={},evidence={},events=[])
def bucket(state,method,fold):
    name=canonical(method)+'|'+str(int(fold))
    return state['buckets'].setdefault(name,dict(method=canonical(method),fold=int(fold),legacy_floor=0,legacy={},reservations={}))
def used(b):return max(b['legacy_floor'],len(b['legacy']))+len(set(b['reservations'])-set(b['legacy']))
def counts(state):return {k:dict(used=used(b),cap=CAP,known_legacy_ids=len(b['legacy']),legacy_floor=b['legacy_floor'],new_ids=len(b['reservations'])) for k,b in sorted(state['buckets'].items())}

def add_legacy(state,method,fold,identifier,settings,path):
    b=bucket(state,method,fold)
    row=b['legacy'].setdefault(identifier,dict(configuration_id=identifier,settings=settings,evidence=[]))
    if path not in row['evidence']:row['evidence'].append(path)

def floor(state,method,fold,value):
    b=bucket(state,method,fold);b['legacy_floor']=max(b['legacy_floor'],int(value))

def discover(root=ROOT):
    """Scan actual evidence, excluding environments, symlinks and test ledgers."""
    roots=[root/'CC_Compare/results',root/'C-VRP_Cold-chainVehicleRoutingProblem/results/static_delivery',
        root/'C-VRP_Cold-chainVehicleRoutingProblem/research']
    found=[]
    for start in roots:
        if not start.exists():continue
        for base,dirs,names in os.walk(start,followlinks=False):
            dirs[:]=[d for d in dirs if d not in ['envs','node_modules','.git','source_at_run','reference_checkpoints','isolated_test_ledgers','fixtures','tests']
                and not Path(base,d).is_symlink() and not (hasattr(Path(base,d),'is_junction') and Path(base,d).is_junction())]
            for name in names:
                if not name.endswith('.json'):continue
                if (name=='historical_validation_budget_v2.json' or name.startswith('validation_configuration_registry')
                    or name=='validation_configuration_charge.json' or name=='classical_budget.json'
                    or Path(base).name=='budget' or 'receipt' in name.lower()):
                    found.append(Path(base,name))
    return sorted(set(found))

def merge(state,paths):
    for p in paths:
        p=Path(p);digest=sha(p);label=str(p.resolve())
        if state['evidence'].get(label)==digest:continue
        d=read(p)
        if not isinstance(d,dict):continue
        # Historical reconstructed identities (v2 normalizes 10 and 10.0).
        for r in d.get('configurations',[]):
            if 'configuration_id' in r and 'settings' in r:
                s=r['settings'];add_legacy(state,s['method'],s['fold'],r['configuration_id'],s,label)
        if 'diagnostic_settings' in d:
            for s in d['diagnostic_settings']:
                identifier='legacy-diagnostic:'+key(dict(s,method=canonical(s['method']),fold=0))
                add_legacy(state,s['method'],0,identifier,s,label)
            c=d.get('continuation_launch')
            if c:
                for m in c['methods']:
                    for branch in c['branches']:
                        s=dict(method=canonical(m),fold=0,run=c['label'],branch=branch,steps=max(c['checkpoints']))
                        add_legacy(state,m,0,'legacy-continuation:'+key(s),s,label)
        # Floor maps overlap identities above; max, never sum.
        for f,ms in d.get('counts',{}).items():
            if isinstance(ms,dict):
                for m,n in ms.items():floor(state,m,f,n)
        for m,n in d.get('reserved_or_spent_fold0',{}).items():floor(state,m,0,n)
        if p.name=='validation_configuration_charge.json':
            for m,r in d['methods'].items():
                s=dict(method=canonical(m),fold=d['fold'],study_id=d['study_id'],charge='fixed-baseline-configuration')
                if r['additional_conservative_charge']!=1:raise ValueError('Review unidentified legacy charge expansion')
                add_legacy(state,m,d['fold'],'legacy-charge:'+key(s),s,label)
                floor(state,m,d['fold'],r['total_count_including_this_study'])
        if 'new_local_fixed_60s_single_cpu_configuration' in d:
            for m,n in d['new_local_fixed_60s_single_cpu_configuration'].items():
                evidence=p.parent/canonical(m)/'validation01/identity.json'
                if not evidence.exists():raise ValueError('Explicit local charge lacks actual run identity: '+str(evidence))
                s=dict(read(evidence),method=canonical(m),fold=d['fold'])
                if n!=1:raise ValueError('Review unidentified local charge expansion')
                add_legacy(state,m,d['fold'],'legacy-classical:'+key(s),s,label)
            for m,n in d['total'].items():floor(state,m,d['fold'],n)
        if 'configuration_id' in d and 'settings' in d and 'method' in d:
            if d.get('schema')=='cross-study-reservation-v2':
                b=bucket(state,d['method'],d['fold'])
                b['reservations'].setdefault(d['configuration_id'],dict(settings=d['settings'],created_at=d['created_at'],receipt=label))
            else:add_legacy(state,d['method'],d['fold'],d['configuration_id'],d['settings'],label)
        state['evidence'][label]=digest
    for b in state['buckets'].values():
        if used(b)>CAP:raise ValueError('Historical budget already exceeds cap: '+b['method'])

def bootstrap(ledger=DEFAULT_LEDGER,paths=None):
    with locked(ledger):
        state=read(ledger) if Path(ledger).exists() else empty()
        merge(state,discover() if paths is None else paths)
        state['updated_at']=utc();atomic(ledger,state)
        return counts(state)

def reserve(settings,receipt,*,ledger=DEFAULT_LEDGER,paths=None):
    s=normalized(settings)
    for required in ['checkpoint_sha256','source','backend','starts','seconds','training_conditions','training_identity_sha256']:
        if required not in s:raise ValueError('Missing bound configuration field '+required)
    fingerprint=key(s);receipt=Path(receipt)
    with locked(ledger):
        if receipt.exists():raise FileExistsError('Never overwrite an existing reservation receipt')
        state=read(ledger) if Path(ledger).exists() else empty()
        merge(state,discover() if paths is None else paths)
        b=bucket(state,s['method'],s['fold']);identifier=fingerprint;duplicate=False
        for group in [b['legacy'],b['reservations']]:
            for old_id,r in group.items():
                if key(normalized(r['settings']))==fingerprint:identifier=old_id;duplicate=True;break
            if duplicate:break
        if not duplicate:
            if used(b)>=CAP:raise ValueError('Validation cap exhausted: '+s['method']+' fold '+str(s['fold']))
            b['reservations'][identifier]=dict(settings=s,created_at=utc(),receipt=str(receipt.resolve()))
        total=used(b)
        r=dict(schema='cross-study-reservation-v2',method=s['method'],fold=s['fold'],configuration_id=identifier,
            settings=s,total=total,cap=CAP,duplicate_configuration=duplicate,created_at=utc(),
            global_ledger=str(Path(ledger).resolve()),failures_remain_charged=True,outer_test_enabled=False)
        state['events'].append(dict(action='repeat' if duplicate else 'reserve',configuration_id=identifier,
            method=s['method'],fold=s['fold'],receipt=str(receipt.resolve()),created_at=r['created_at']))
        state['updated_at']=utc();atomic(ledger,state)
        receipt.parent.mkdir(parents=True,exist_ok=True)
        with receipt.open('x',encoding='utf-8') as f:json.dump(r,f,ensure_ascii=False,indent=2);f.write('\n');f.flush();os.fsync(f.fileno())
        return r

def check_receipt(receipt,settings,ledger=DEFAULT_LEDGER):
    r=read(receipt);s=normalized(settings)
    with locked(ledger):
        state=read(ledger);b=bucket(state,s['method'],s['fold'])
        record=b['reservations'].get(r['configuration_id']) or b['legacy'].get(r['configuration_id'])
        if record is None or normalized(record['settings'])!=s or r['settings']!=s:raise ValueError('Receipt is not the bound global reservation')
        if used(b)>CAP:raise ValueError('Global cap exceeded')
    return r

def main():
    p=argparse.ArgumentParser();p.add_argument('action',choices=['bootstrap','reserve'])
    p.add_argument('--ledger',type=Path,default=DEFAULT_LEDGER);p.add_argument('--settings',type=Path);p.add_argument('--receipt',type=Path)
    p.add_argument('--no-discovery',action='store_true',help='Only for isolated regression ledgers')
    a=p.parse_args();paths=[] if a.no_discovery else None
    if a.no_discovery and a.ledger.resolve()==DEFAULT_LEDGER.resolve():
        raise ValueError('The real global ledger can never disable historical discovery')
    if a.ledger.resolve()!=DEFAULT_LEDGER.resolve() and not a.no_discovery:
        raise ValueError('Alternative ledgers are exclusively for explicit isolated regression tests')
    d=bootstrap(a.ledger,paths) if a.action=='bootstrap' else reserve(read(a.settings),a.receipt,ledger=a.ledger,paths=paths)
    print(json.dumps(d,ensure_ascii=False))

if __name__=='__main__':main()
