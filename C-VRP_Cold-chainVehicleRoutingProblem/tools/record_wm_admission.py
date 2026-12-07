"""Static, write-once WM preregistration receipt; no instance/network execution."""
import ast
import datetime
import hashlib
import json
from pathlib import Path
import sys
import tomllib
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
from project_paths import EXTENSION_ROOT as E,WORKSPACE_ROOT as ROOT

O=E/'results/static_delivery/wm_mechanism_20261021'
def read(p):return json.loads(p.read_text(encoding='utf-8'))
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def dump(p,v):
    if p.exists():raise ValueError('write-once receipt exists')
    p.write_text(json.dumps(v,indent=2,ensure_ascii=False,allow_nan=False)+'\n',encoding='utf-8')

def main():
    planpath=E/'configs/static_delivery/wm_mechanism_execution_v1.json';plan=read(planpath)
    assert sha(planpath)==planpath.with_suffix('.sha256').read_text().split()[0]
    protected=read(O/'protected_before.json')
    for n,h in protected.items():assert sha(ROOT/n)==h,n
    readonly=read(E/'results/static_delivery/alns_mechanism_20261021/readonly_before.json')
    for n,h in readonly.items():assert sha(ROOT/n)==h,n
    lock=E/'results/static_delivery/publication_protocol_v1_scientific_freeze_20261021/FREEZE_LOCK.json'
    assert sha(lock)==lock.with_suffix('.sha256').read_text().split()[0]
    for row in read(lock)['files']:assert sha(E/row['path'])==row['sha256']
    tests=read(O/'datafree_tests/result.json')
    assert tests['tests']==36 and tests['failures']==tests['errors']==0
    for n,h in tests['source_sha256'].items():assert sha(E/n)==h,n
    scope=read(E/plan['access_policy']);assert sha(E/plan['access_policy'])==plan['access_policy_sha256']
    assert {tuple(r[k] for k in ('fold','role','case')) for r in scope['allowed']}=={(0,'train',c) for c in plan['cases']}
    assert set(scope['operations'])=={'initialize','warmup','infer','search'}
    auto=Path.home()/'.codex/automations/automation/automation.toml'
    assert tomllib.loads(auto.read_text(encoding='utf-8'))['status']=='PAUSED'
    sources=list((E/'scripts/static_profit').glob('*.py'))+[E/'tools'/n for n in ('wm_mechanism_remote.py','verify_wm_mechanism.py',
        'finalize_wm_mechanism.py','audit_wm_remote_evidence.py','record_wm_admission.py')]
    for path in sources:ast.parse(path.read_text(encoding='utf-8'))
    record=dict(status='REGISTERED_WAITING_FOR_IDLE_GPU_NOT_STARTED',created_utc=datetime.datetime.now(datetime.timezone.utc).isoformat(),
        plan_sha256=sha(planpath),cells=96,tests=36,protected_files_unchanged=len(protected),readonly_sources_unchanged=len(readonly),
        scientific_files_unchanged=72,primary_started=False,new_training_steps=0,new_validation_configurations=0,
        m1='STOP',monitor='PAUSED',formal_test_open=False,parent_budget='maskco_base/fold0 12/12; no reset',
        caveat='Resource headroom does not prove absence of co-resident experiments; no primary launch until admitted.',
        tested_source_sha256=tests['source_sha256'],static_checked_source_sha256={p.relative_to(E).as_posix():sha(p) for p in sources})
    dump(O/'admission_receipt.json',record)
    ledger=E/'results/static_delivery/algorithm_dev_20261021/development_ledger.json'
    before=O/'development_ledger_before_registration.json';before.write_bytes(ledger.read_bytes());l=read(ledger)
    l['wm_train_mechanism_registration']=dict(**record,entry='docs/static_delivery_research_20261021/WM训练集机制执行_v1.md',
        previous_ledger_sha256=sha(before));ledger.write_text(json.dumps(l,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    banner='> 当前新增：WM训练集机制96单元已独立登记，36项数据无关测试通过；尚未启动主实验，等待符合要求的空闲5090。执行入口：docs/static_delivery_research_20261021/WM训练集机制执行_v1.md。只允许四例fold0/train，新增训练与validation均0；m1仍STOP，基础预算12/12，监控PAUSED。以下已完成结果及草案状态是历史记录。\n\n'
    for entry in (E/'项目当前状态.md',E/'docs/文档索引与版本状态.md',E/'scripts/static_profit/README.md'):
        snapshot=O/('entry_before_registration_'+entry.name)
        if snapshot.exists():raise ValueError('registration entry snapshot exists')
        original=entry.read_bytes();snapshot.write_bytes(original);entry.write_text(banner+original.decode('utf-8'),encoding='utf-8')
    print(json.dumps({k:v for k,v in record.items() if 'source_sha256' not in k}))

if __name__=='__main__':main()
