"""Conservatively merge historical identities and reserve before validation."""
import argparse
import hashlib
import json
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from project_paths import WORKSPACE_ROOT as ROOT, EXTENSION_ROOT as EXT

def read(p):return json.loads(p.read_text(encoding='utf-8'))
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()

def main():
    p=argparse.ArgumentParser();p.add_argument('--method',required=True);p.add_argument('--checkpoint',type=Path,required=True)
    p.add_argument('--out',type=Path,required=True);p.add_argument('--study',type=Path,required=True);a=p.parse_args()
    old=EXT/'results/static_delivery/algorithm_diagnostics_20261021/validation_configuration_registry_v2.json'
    charge=ROOT/'CC_Compare/results/validation_baselines_20261021/validation_configuration_charge.json'
    prior=read(old)['reserved_or_spent_fold0'].copy()
    # These charges EXTEND the same three historical ALNS/VNS identities.
    # max(ledger, prior+additional) is a union; adding totals would double count.
    for m,row in read(charge)['methods'].items():
        prior[m]=max(prior.get(m,0),row['total_count_including_this_study'])
    identity=dict(method=a.method,fold=0,checkpoint_sha256=sha(a.checkpoint),seconds=60.,starts=4,
        seed=1000,backend='cpu',cpu_threads=1,algorithm='frozen_construct_v1',
        source={q.name:sha(q) for q in Path(__file__).parent.glob('*.py')})
    config=hashlib.sha256(json.dumps(identity,sort_keys=True).encode()).hexdigest()
    a.study.mkdir(parents=True,exist_ok=True)
    receipts=[read(q) for q in a.study.glob('*.json')]
    matches=[r for r in receipts if r.get('configuration_id')==config]
    if matches:total=matches[0]['total']
    else:total=prior.get(a.method,0)+len({r['configuration_id'] for r in receipts if r.get('method')==a.method})+1
    if total>12:raise ValueError('validation configuration cap exhausted')
    receipt=dict(method=a.method,fold=0,total=total,cap=12,configuration_id=config,settings=identity,
        merge_sources={str(old.relative_to(ROOT)):sha(old),str(charge.relative_to(ROOT)):sha(charge)},
        historical_merged_counts=prior,charge_before_execution=True,failures_are_charged=True,
        duplicate_identity_reuses_charge=bool(matches),outer_test_enabled=False)
    if a.out.exists():raise ValueError('do not overwrite budget receipt')
    a.out.write_text(json.dumps(receipt,indent=2)+'\n',encoding='utf-8')
    print(json.dumps(dict(method=a.method,total=total,configuration_id=config)))

if __name__=='__main__':main()
