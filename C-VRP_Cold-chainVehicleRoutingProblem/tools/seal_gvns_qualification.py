"""Audit and append-seal an INCOMPLETE training qualification; no experiments."""
import argparse
import ast
import csv
import datetime
import hashlib
import json
from pathlib import Path
import statistics
import sys
import tomllib
import zipfile
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
from project_paths import EXTENSION_ROOT as E,WORKSPACE_ROOT as ROOT
O=E/'results/static_delivery/gvns_qualification_20261022'
A=E/'results/static_delivery/algorithm_mechanism_archives/gvns_train_qualification_v1_incomplete'
D=E/'docs/static_delivery_research_20261021/GVNS框架适配与训练资格_v1.md'

def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def read(p):return json.loads(p.read_text(encoding='utf-8'))
def dump(p,v):p.write_text(json.dumps(v,indent=2,ensure_ascii=False,allow_nan=False)+'\n',encoding='utf-8')
def csvout(path,rows):
    with path.open('w',encoding='utf-8-sig',newline='') as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)

def archive_verify():
    lock=read(A/'LOCK.json');manifest=read(A/'MANIFEST.json')
    assert sha(A/'MANIFEST.json')==lock['manifest_sha256'] and sha(A/'bundle.zip')==lock['zip_sha256']
    with zipfile.ZipFile(A/'bundle.zip') as z:
        assert len(z.namelist())==len(set(z.namelist()))==len(manifest)
        for n,h in manifest.items():assert hashlib.sha256(z.read(n)).hexdigest()==h,n
    return dict(status='PASS_GVNS_INCOMPLETE_EVIDENCE_ARCHIVE',members=len(manifest),lock_sha256=sha(A/'LOCK.json'))

def checks():
    planpath=E/'configs/static_delivery/gvns_qualification_execution_v1.json';plan=read(planpath)
    assert sha(planpath)==planpath.with_suffix('.sha256').read_text().split()[0]
    for n,h in plan['native_sha256'].items():assert sha(E/'scripts/static_profit'/n)==h,n
    protected=read(O/'protected_before.json')
    for n,h in protected.items():assert sha(ROOT/n)==h,n
    readonly=read(E/'results/static_delivery/alns_mechanism_20261021/readonly_before.json')
    for n,h in readonly.items():assert sha(ROOT/n)==h,n
    frozen=E/'results/static_delivery/publication_protocol_v1_scientific_freeze_20261021/FREEZE_LOCK.json'
    assert sha(frozen)==frozen.with_suffix('.sha256').read_text().split()[0]
    for row in read(frozen)['files']:assert sha(E/row['path'])==row['sha256']
    tests=read(O/'datafree_tests_v2/result.json');assert tests['tests']==41 and tests['failures']==tests['errors']==0
    for n,h in tests['source_sha256'].items():assert sha(E/n)==h,n
    delivery=read(O/'delivery_guard_tests_v2/result.json');assert delivery['tests']==4 and delivery['failures']==delivery['errors']==0
    for n,h in delivery['source_sha256'].items():assert sha(E/n)==h,n
    local=O/'remote/gvns01';manifest=read(local/'output_manifest.json');download=read(local/'download_verification.json')
    assert download['exit_code']==1
    for n,h in manifest.items():assert sha(local/n)==h,n
    evidence=read(O/'remote_evidence_receipt.json')
    for row in evidence.values():assert sha(E/row['path'])==row['sha256']
    assert int((local/'process.raw.exit.original').read_text())==int((local/'run.raw.exit').read_text())==1
    assert read(local/'payload_manifest.remote.json')==read(local/'stage.json')['manifest']
    support=read(O/'execution_support_lock.json')
    for n,h in support['source_sha256'].items():assert sha(O/'executed_support'/Path(n).name)==h,n
    directory=local/'outputs/qualification';failure=read(directory/'failure.json');codes=read(directory/'cell_exit_codes.json')
    assert failure['remaining']==21 and codes=={'0':1,'1':1,'2':1}
    assert not list(directory.glob('cell_*.json')) or set(p.name for p in directory.glob('cell_*.json'))=={'cell_exit_codes.json'}
    assert not (directory/'completion.json').exists()
    for index in range(3):
        log=(directory/f'cell_{index:02d}.log').read_text(encoding='utf-8')
        assert 'ProjectLayoutError' in log and 'missing directories: maskco_root=' in log and 'from profit_core import verify_research_freeze' in log
    auto=Path.home()/'.codex/automations/automation/automation.toml';assert tomllib.loads(auto.read_text(encoding='utf-8'))['status']=='PAUSED'
    return dict(status='INCOMPLETE_STOP_NO_RETRY_NO_PERFORMANCE_RESULTS',expected_cells=24,attempted_cells=3,failed_before_task=3,unstarted_cells=21,
        valid_cells=0,independently_recomputed_route_sets=0,route_recomputation_status='NOT_APPLICABLE_NO_ROUTES_PRODUCED',
        initial_datafree_tests=41,delivery_tests=4,delivery_test_v1_environment_error_preserved=True,
        mechanism_qualified=False,mechanism_static_core_tests_pass=True,known_registered_deadline_defect=True,
        deadline_defect='A final non-improving N4 oracle can finish after the deadline and v1 can incorrectly timestamp a local-optimum declaration after60s. Best profit remains unchanged.',
        prospective_deadline_guard='gvns_deadline_guard.py:DeadlineCheckedGVNS; data-free tested only; not integrated into the registered runner or executed on any instance',
        failure='Packaging omitted MASKCO_code required by project_paths.validate_layout; all3 initial processes failed before solve()/ProfitTask construction.',
        packing_repair='Current remote helper includes read-only MASKCO Python tree and checks validate_layout before launch; original executed helper bytes retained.',
        performance_vs_vns=None,performance_vs_alns=None,validation_ready=False,new_validation=0,vns_parent_used=4,vns_parent_remaining=8,
        maskco_fold0_used=12,m1='STOP',WM='STOP',formal_test_open=False,monitor='PAUSED',training_updates=0,
        scientific_files_unchanged=72,readonly_sources_unchanged=len(readonly),protected_old_files_unchanged=len(protected),
        plan_sha256=sha(planpath),primary_retries=0,registered_source_unchanged=True,original_exit_code=1)

def main():
    p=argparse.ArgumentParser();p.add_argument('--verify',action='store_true');a=p.parse_args()
    audit=checks()
    if a.verify:print(json.dumps(dict(audit=audit,archive=archive_verify())));return
    if A.exists():raise ValueError('archive exists; --verify only')
    if (O/'audit.json').exists():raise ValueError('completion already recorded; no overwrite')
    plan=read(E/'configs/static_delivery/gvns_qualification_execution_v1.json');codes=read(O/'remote/gvns01/outputs/qualification/cell_exit_codes.json')
    rows=[dict(**spec,status='FAILED_BEFORE_TASK' if str(i) in codes else 'NOT_STARTED_AFTER_FAILURE',exit_code=codes.get(str(i)),
        net_benefit_U=None,feasible=None,full_vnd_scans=None,truncated_vnd_scans=None,candidate_requests=None,cache_misses=None,
        shake_failures=None,accepted=None,incumbent_1s_U=None,incumbent_10s_U=None,incumbent_60s_U=None) for i,spec in enumerate(plan['runs'])]
    pairs=[dict(case=c,seed=s,comparator=m,GVNS_minus_reference_U=None,status='NOT_AVAILABLE_NO_VALID_CELLS') for c in plan['cases'] for s in plan['seeds'] for m in ('vns','alns')]
    csvout(O/'per_cell.csv',rows);csvout(O/'paired_differences.csv',pairs);dump(O/'audit.json',audit)
    dump(O/'readiness.json',dict(status='NOT_QUALIFIED_INCOMPLETE',**{k:audit[k] for k in ('mechanism_qualified','known_registered_deadline_defect','performance_vs_vns','performance_vs_alns','validation_ready','new_validation','vns_parent_used','vns_parent_remaining','WM','m1','monitor')}))
    report='''# GVNS框架适配与训练资格：未完成、保留失败

**结论：尚不具备进入后续基线验证的条件。** 24个预登记单元中，首块3个进程在读取实例/构造ProfitTask之前因打包布局错误退出1，后续21个未启动；有效求解0，原始退出码1。未自动重试，未新增validation或训练，不填充任何利润/可行率/扫描/候选计数。

## 已实现与测试证据

新增自实现`gvns_framework.py`，只调用冻结净效益与硬约束；不修改原vns_search、第三方库或MASKCO配方。四邻域为完整relocate、swap、路线内有向段2-opt、跨路线有向尾段2-opt-star；规范化仅排序车辆列表、删除空车。当前、扰动、下降和最好解分别为不可变状态。VND取完整扫描的最好邻居，严格改善后重置N1；k_max4，RVNS初始化16提议、每步64次shake尝试、外层100000提议安全上限，均沿用旧规格，没有选参。

执行前41项显式数据无关测试通过，涵盖覆盖、空车、方向、去重、完整邻域/重启、shake失败与最好解、迟到审计和数据读取前范围拒绝；真实实例/初始化/路由搜索均0。测试并非形式化证明，后续边界检查发现一个遗漏：最后一个不改善的N4原子评价若越过60秒，v1会把完整局部最优的时间戳记在截止之后。该可控反例不提高最好净效益，但违反严谨的预算内局部最优表述，不能据41项测试宣称机制已完全合格。

补充4项数据无关交付测试明确复现旧边界缺陷，并验证单独`gvns_deadline_guard.py`的候选修复能把该扫描记为截断、保留旧最好解。此修复没有接入已登记执行器，也未在任何真实实例运行；不能把修复后的测试资格追溯给失败的v1。第一次补充测试因Windows沙箱临时目录权限失败1项，原日志与源SHA保留；改成全Mock路径元数据后4项通过，没有生成客户、坐标或物理参数。

## 运行失败及具体修复

本次CPU-only打包遗漏`MASKCO_code/`，而`project_paths.validate_layout`仍要求其models/training/helpers/modules/decoding目录。三种方法均在导入profit_core时失败，尚未进入solve、原实例加载或路由评价。错误来自本次打包，不是三种算法的性能退步。原始执行支持源码与payload ZIP、退出码、24行执行状态、3份worker日志和逐件SHA均保存。

当前远端打包工具已补充只读MASKCO Python树，并在实验启动前调用布局检查；原实际执行的工具字节单独保存在executed_support/，没有改写旧任务、原payload或预登记。没有使用修复工具重新启动gvns01。

## 本轮能回答什么

1. 原GVNS机制大部分有源码与数据无关证据，但已知截止声明缺陷以及真实实例核验缺失，整体机制资格尚未成立。当前VNS仍是原随机四邻域方法，不追溯称强GVNS。
2. 60秒内的实际下降过程、完整/截断VND扫描、候选数、缓存miss、shake失败、接受数、1/10/60秒incumbent全部缺失。不能把缺失填0，也不能声称完成某个下降阶段。
3. 没有与原VNS或ALNS的有效利润配对，因此竞争力未知。逐实例/种子预期对照保留在paired_differences.csv，数值为空并标识缺失。
4. 尚不能进入后续基线验证。至少须明确集成截止修复、保留新旧源码身份、另行授权和登记同参数的纠错训练资格矩阵，完成真实路线/时间/品质/金额重算。当前原登记规定primary_retries=0及失败后不自动重跑，不能事后把失败改成预检、修改停止规则或自行补做。

## 冻结、资源及预算

只授权fold0/train的r101、r201、rc101、rc201与搜索种子1000/1001，访问策略只含initialize/search、无教师/权重权限。24单元为三方法×四实例×两搜索种子，各60秒；同实例/种子块内三个独立单核进程，线程1、CPU轮换，最多3进程，无GPU，主保护900秒、单元保护90秒。资源准入快照与CPU91/88/87分配在remote/gvns01/started.json。

本轮是资格检查，新增validation配置0；未来GVNS仍继承vns父谱系，第0折4/12、剩8，不能改名重置。原账本与CC_Compare历史4项费用为相同身份的并集，不相加双计。基础MASKCO仍12/12。m1和WM均STOP；所有历史几何可见性和先前失败保留，72科研冻结、901只读源码及旧封存原字节核验通过。监控PAUSED，未用正式101—110或outer-test，无提交/推送。

本地资源技能脚本先遇GBK输出编码错误，UTF8后又遇Windows磁盘available_gb缺项；改用已保存的远端原生CPU/内存/磁盘探测。它们是资源工具失败，不计为路由结果，也没有降低资源门槛。

## 路径与复查

- 执行配置：configs/static_delivery/gvns_qualification_execution_v1.json及SHA。
- 原始日志：本目录remote/gvns01/outputs/qualification/cell_00.log至cell_02.log。
- 缺失清单：per_cell.csv（24行）、paired_differences.csv（16行）。
- 审计：audit.json；原始远端字节凭证：remote_evidence_receipt.json。
- 单独封存：algorithm_mechanism_archives/gvns_train_qualification_v1_incomplete，不是已完成强基线或性能封存。

```powershell
python -B C-VRP_Cold-chainVehicleRoutingProblem/tools/seal_gvns_qualification.py --verify
python -B C-VRP_Cold-chainVehicleRoutingProblem/tools/audit_and_seal_publication_protocol_v1.py
```

仅复查封存/字节，不加载实例求解、训练或重跑矩阵。因为没有产出任何路线，本轮独立路线重算是“不适用/没有路线”，不能宣称重算通过。
'''
    (O/'RESULTS.md').write_text(report,encoding='utf-8');D.write_text(report,encoding='utf-8')
    ledger=E/'results/static_delivery/algorithm_dev_20261021/development_ledger.json';before=O/'development_ledger_before_qualification.json'
    if before.exists():raise ValueError('ledger snapshot exists')
    before.write_bytes(ledger.read_bytes());l=read(ledger);l['gvns_train_qualification']=dict(**audit,previous_ledger_sha256=sha(before),result=(O/'RESULTS.md').relative_to(E).as_posix());dump(ledger,l)
    banner='> GVNS训练资格未完成：3进程在实例加载前因打包缺MASKCO布局退出1，21单元未启动，0有效性能结果；原登记禁止自动重试。41项执行前数据无关测试通过；补充测试发现截止声明缺陷，独立修复仅数据无关验证。结果：results/static_delivery/gvns_qualification_20261022/RESULTS.md。WM/m1仍STOP，validation/正式测试及监控关闭。以下历史记录保留。\n\n'
    entries=[E/'项目当前状态.md',E/'docs/文档索引与版本状态.md',E/'scripts/static_profit/README.md']
    for entry in entries:
        old=entry.read_bytes();p=O/('entry_before_qualification_'+entry.name)
        if p.exists():raise ValueError('entry snapshot exists')
        p.write_bytes(old);entry.write_text(banner+old.decode('utf-8'),encoding='utf-8')
    tools=['register_gvns_qualification.py','gvns_qualification_matrix.py','gvns_qualification_remote.py','test_gvns_datafree.py',
        'test_gvns_delivery_datafree.py','verify_gvns_qualification.py','seal_gvns_qualification.py']
    files=[p for p in O.rglob('*') if p.is_file()]+[E/'tools'/n for n in tools]+list((E/'scripts/static_profit').glob('*.py'))
    files+=[E/'scripts/tests'/n for n in ('test_static_profit_scope.py','test_gvns_framework.py','test_gvns_delivery_guards.py')]
    files+=[E/'configs/static_delivery'/n for n in ('gvns_qualification_access_v1.json','gvns_qualification_execution_v1.json','gvns_qualification_execution_v1.sha256')]
    files+=[D,ledger]+entries;files=sorted(set(files))
    for path in files:
        assert path.is_file() and not path.is_symlink()
        if path.suffix=='.py':ast.parse(path.read_text(encoding='utf-8'))
    manifest={p.relative_to(ROOT).as_posix():sha(p) for p in files};A.mkdir(parents=True,exist_ok=False);dump(A/'MANIFEST.json',manifest)
    with zipfile.ZipFile(A/'bundle.zip','x',zipfile.ZIP_DEFLATED,compresslevel=6) as z:
        for path in files:z.write(path,path.relative_to(ROOT).as_posix())
    dump(A/'LOCK.json',dict(identity='GVNS_TRAIN_QUALIFICATION_INCOMPLETE_NOT_PERFORMANCE',members=len(manifest),manifest_sha256=sha(A/'MANIFEST.json'),
        zip_sha256=sha(A/'bundle.zip'),created_utc=datetime.datetime.now(datetime.timezone.utc).isoformat(),original_exit_code=1,mechanism_qualified=False,valid_cells=0,primary_retries=0))
    print(json.dumps(dict(audit=audit,archive=archive_verify())))

if __name__=='__main__':main()
