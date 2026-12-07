"""Hash-only/static checks and append seal. No instance/teacher/network execution."""
import argparse
import ast
import datetime
import hashlib
import json
from pathlib import Path
import re
import subprocess
import sys
import tomllib
import zipfile
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
from project_paths import EXTENSION_ROOT as E,WORKSPACE_ROOT as ROOT

O=E/'results/static_delivery/method_identity_design_20261021'
A=O/'archive'
DOCS=['方法身份核对与下一阶段设计_v1.md','MASKCO完整机制对照_v1.md','实验范围守卫_v1.md','强GVNS实现规格_v1.md','MASKCO工作解策略草案_WM_v1.md']
TOOLS=['run_static_profit_scoped.py','run_static_profit_train_tests.py','fetch_method_identity_sources.py','write_method_identity_review.py','seal_method_identity_review.py','finalize_static_profit_crossfold.py']

def read(p):return json.loads(p.read_text(encoding='utf-8'))
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def dump(p,r):p.write_text(json.dumps(r,indent=2,ensure_ascii=False,allow_nan=False)+'\n',encoding='utf-8')

def static_checks():
    protected=read(O/'protected_before.json')
    for n,h in protected.items():assert sha(ROOT/n)==h,n
    old=E/'results/static_delivery/alns_mechanism_20261021'
    readonly=read(old/'readonly_before.json')
    for n,h in readonly.items():assert sha(ROOT/n)==h,n
    lockpath=E/'results/static_delivery/publication_protocol_v1_scientific_freeze_20261021/FREEZE_LOCK.json'
    assert lockpath.exists()  # Never turn a missing old seal into a new one.
    frozen=read(lockpath)
    assert sha(lockpath)==lockpath.with_suffix('.sha256').read_text().split()[0]
    for row in frozen['files']:assert sha(E/row['path'])==row['sha256'],row['path']
    assert read(old/'readiness.json')['candidate_stopped']
    tests=read(O/'gate_tests_sealed/result.json')
    assert tests['tests']==22 and tests['failures']==tests['errors']==0
    assert tests['observed_original_loader_calls']==tests['observed_initializer_calls']==0
    for n,h in tests['tested_source_sha256'].items():assert sha(E/n)==h,n
    negatives=read(O/'negative_entry_tests.json')
    assert len(negatives)==4 and all(r['exit_code']!=0 and not r['requested_output_created'] for r in negatives)
    draft=read(E/'configs/static_delivery/maskco_wm_protocol_draft_v1.json')
    assert draft['status']=='DRAFT_NOT_ACTIVE' and draft['execute'] is False
    assert draft['expected_cells']==len(draft['cases'])*len(draft['seeds'])*len(draft['factors']['working_policy'])*len(draft['factors']['ranking'])*len(draft['regimes'])==96
    assert draft['validation']['fold0_used']==12 and draft['validation']['fold0_remaining']==0
    assert draft['job_cap_s']==12600 and not draft['supersedes_m1'] and not draft['old_budgets_reset']
    budget=E/'results/static_delivery/algorithm_crossfold_20261021/validation_configuration_registry_v4.json'
    assert sha(budget)==draft['parent_budget_sha256']
    policy=read(E/'configs/static_delivery/method_audit_access_v1.json')
    assert policy['operations']==policy['artifacts']==[]
    assert {(r['fold'],r['role']) for r in policy['allowed']}=={(0,'train')}
    assert {r['case'] for r in policy['allowed']}==set(draft['cases'])
    paper=read(O/'sources/receipt.json')
    for row in paper['files']:assert sha(E/row['path'])==row['sha256']
    author_identity=read(O/'sources/full_author_local_identity.json')
    for row in author_identity:assert sha(ROOT/'MASKCO_code'/row['path'])==row['local_sha256']
    links=0
    for name in DOCS:
        path=E/'docs/static_delivery_research_20261021'/name;text=path.read_text(encoding='utf-8')
        for target in re.findall(r'\]\(([^)]+)\)',text):
            if target.startswith(('https://','http://')):continue
            match=re.fullmatch(r'(.*):(\d+)',target)
            base,line=(match[1],int(match[2])) if match else (target,None)
            p=Path(base) if re.match(r'^[A-Za-z]:/',base) else path.parent/base
            assert p.is_file(),target
            if line is not None:assert 1<=line<=len(p.read_text(encoding='utf-8').splitlines()),target
            links+=1
    native=list((E/'scripts/static_profit').glob('*.py'))+[E/'scripts/tests/test_static_profit_scope.py']+[E/'tools'/n for n in TOOLS]
    for p in native:ast.parse(p.read_text(encoding='utf-8'))
    auto=Path.home()/'.codex/automations/automation/automation.toml'
    status=tomllib.loads(auto.read_text(encoding='utf-8'))['status'] if auto.exists() else 'UNAVAILABLE'
    assert status=='PAUSED',status
    return dict(status='PASS_STATIC_REVIEW_NO_EXPERIMENT',protected_files_unchanged=len(protected),readonly_python_files_unchanged=len(readonly),
        scientific_files_unchanged=len(frozen['files']),m1='STOP',tests=22,negative_cli_checks=4,source_links_checked=links,
        new_searches=0,new_training_updates=0,new_validation_configurations=0,new_outer_test_executions=0,
        previous_access_not_erased=True,monitor=status,proposal='DRAFT_NOT_ACTIVE',base_fold0='12/12;0remaining',
        author_commit=paper['author_commit'],tested_source_sha256=tests['tested_source_sha256'])


def verify_archive():
    lock=read(A/'LOCK.json');manifest=read(A/'MANIFEST.json')
    assert sha(A/'MANIFEST.json')==lock['manifest_sha256'] and sha(A/'bundle.zip')==lock['zip_sha256']
    with zipfile.ZipFile(A/'bundle.zip') as z:
        assert len(z.namelist())==len(set(z.namelist()))==len(manifest)
        for n,h in manifest.items():assert hashlib.sha256(z.read(n)).hexdigest()==h,n
    return dict(status='PASS_REVIEW_ARCHIVE_SHA',members=len(manifest),lock_sha256=sha(A/'LOCK.json'))


def main():
    p=argparse.ArgumentParser();p.add_argument('--verify',action='store_true');args=p.parse_args()
    checks=static_checks()
    if args.verify:print(json.dumps(dict(checks=checks,archive=verify_archive())));return
    if A.exists():raise ValueError('review archive exists; use --verify, never overwrite')
    dump(O/'verification.json',checks)
    report='''# 方法核对与下一阶段设计：交付凭证

本轮仅源码修复、数据无关门禁测试、论文来源核验与未启用设计；没有新的路由搜索、网络训练、验证实验或GPU运行。m1保持STOP；此前失败/恢复/范围越界、v0—v3和m1原件未改。

交付入口：docs/static_delivery_research_20261021/方法身份核对与下一阶段设计_v1.md。22项测试及4条CLI拒绝检查均通过；原实例加载/初解构造调用均0，测试源SHA已绑定。72冻结、901只读Python和221项旧证据/预算原字节检查通过。

机制表核对了标签、客户行CE、掩码分布、完成度日程、多步解码、精确重建、接受、停止及计算实现。作者commit与本地来源不同的6个文件保留diff，未修改上游；不声称当前适配等同作者完整复现。单调工作轨迹、训练—推理分布、静态热图是有源码依据的差异，是否造成瓶颈仍是假设。

强VNS明确选GVNS通用框架的自实现适配；给出VND全枚举、扰动、接受、时间截断和测试规格，尚未实现或跑资格性能，不覆盖当前原生VNS。

唯一WM草案恢复独立工作解；96单元只作为未启用的train机制矩阵。它是原机制恢复，不能直接宣称创新；即使将来通过，fold0基础12/12也不自动开放validation。没有重置预算、改名借槽或重开m1消融。历史几何可见性与先前范围偏离保留。

复查（只做静态/字节验证）：

```powershell
python -B C-VRP_Cold-chainVehicleRoutingProblem/tools/seal_method_identity_review.py --verify
```

单独运行门禁测试（只用全新输出目录；不使用通用discover）：

```powershell
python -B C-VRP_Cold-chainVehicleRoutingProblem/tools/run_static_profit_train_tests.py --out <全新目录>
```

原始论文PDF、作者固定commit ZIP/逐件SHA、代码对照diff、全部本轮测试与拒绝日志、访问盘点和源码位置见本目录。archive/包含本轮审查源字节与逐件SHA。定时监控仍PAUSED；无提交/推送。
'''
    (O/'RESULTS.md').write_text(report,encoding='utf-8')
    files=[p for p in O.rglob('*') if p.is_file()]
    files+=list((E/'scripts/static_profit').glob('*.py'))+[E/'scripts/tests/test_static_profit_scope.py']
    files+=[E/'tools'/n for n in TOOLS]
    files+=[E/'docs/static_delivery_research_20261021'/n for n in DOCS]
    files+=[E/'configs/static_delivery'/n for n in ('method_audit_access_v1.json','maskco_wm_protocol_draft_v1.json')]
    files+=[E/'项目当前状态.md',E/'docs/文档索引与版本状态.md',E/'scripts/static_profit/README.md',E/'results/static_delivery/algorithm_dev_20261021/development_ledger.json']
    files=sorted(set(files));manifest={p.relative_to(ROOT).as_posix():sha(p) for p in files}
    A.mkdir(exist_ok=False);dump(A/'MANIFEST.json',manifest)
    with zipfile.ZipFile(A/'bundle.zip','x',zipfile.ZIP_DEFLATED,compresslevel=6) as z:
        for path in files:z.write(path,path.relative_to(ROOT).as_posix())
    dump(A/'LOCK.json',dict(identity='method-identity-design-audit-v1_NOT_EXPERIMENT',created_utc=datetime.datetime.now(datetime.timezone.utc).isoformat(),
        manifest_sha256=sha(A/'MANIFEST.json'),zip_sha256=sha(A/'bundle.zip'),members=len(manifest),
        formal_test_open=False,proposal_active=False,prior_study_status='m1 STOP; v0-v3 unchanged'))
    print(json.dumps(verify_archive()))

if __name__=='__main__':main()
