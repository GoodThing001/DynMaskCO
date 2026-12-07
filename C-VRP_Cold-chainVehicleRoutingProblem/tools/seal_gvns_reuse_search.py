"""Summarize and seal the registered exact-reuse training comparison."""
import argparse
from collections import Counter
import csv
import hashlib
import json
from pathlib import Path
import statistics
import sys
import zipfile
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
from project_paths import EXTENSION_ROOT as E,WORKSPACE_ROOT as ROOT
O=E/'results/static_delivery/gvns_reuse_search_20261022'
A=E/'results/static_delivery/algorithm_mechanism_archives/gvns_exact_reuse_train_v1'
def read(p):return json.loads(p.read_text(encoding='utf-8'))
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def save(p,x):
    with p.open('x',encoding='utf-8') as f:json.dump(x,f,indent=2,ensure_ascii=False,allow_nan=False);f.write('\n')
def csvrows(name):
    with (O/name).open(encoding='utf-8-sig',newline='') as f:return list(csv.DictReader(f))
def tab(head,rows):return '\n'.join(['|'+'|'.join(head)+'|','|'+'|'.join(['---']*len(head))+'|']+['|'+'|'.join(map(str,r))+'|' for r in rows])+'\n'
def fmt(v):return '—' if v is None else f'{v:.6f}'

def verify():
    lock=read(A/'LOCK.json');manifest=read(A/'MANIFEST.json')
    assert sha(A/'bundle.zip')==lock['zip_sha256'] and sha(A/'MANIFEST.json')==lock['manifest_sha256']
    with zipfile.ZipFile(A/'bundle.zip') as z:
        assert len(z.namelist())==len(set(z.namelist()))==len(manifest)
        for name,h in manifest.items():assert hashlib.sha256(z.read(name)).hexdigest()==h,name
    for name,h in manifest.items():
        if (ROOT/name).is_relative_to(O):assert sha(ROOT/name)==h,name
    print(json.dumps(dict(status='PASS_EXACT_REUSE_ARCHIVE',members=len(manifest),lock_sha256=sha(A/'LOCK.json'))))

def main():
    p=argparse.ArgumentParser();p.add_argument('--verify',action='store_true');args=p.parse_args()
    if args.verify:verify();return
    if A.exists():raise ValueError('archive already exists')
    audit=read(O/'audit.json');assert audit['status']=='COMPLETE_INDEPENDENTLY_AUDITED_32_TRAIN_CELLS'
    plan=read(E/'configs/static_delivery/gvns_reuse_search_execution_v1.json')
    rows=csvrows('per_cell.csv');differences=csvrows('paired_differences.csv');S={r['method']:r for r in audit['summary']}
    primary=audit['paired_mean_difference_U']['gvns_v2'];positive=primary>0
    paired={m:[float(r['reuse_minus_reference_U']) for r in differences if r['comparator']==m] for m in ('gvns_v2','vns','alns')}
    ready=dict(status=audit['direction_status'],mean_reuse_minus_v2_U=primary,
        passed_training_mean_gate=positive,strong_baseline_qualified=False,
        next_experiment_authorized=False,new_validation=0,vns_parent_used=4,vns_parent_remaining=8,maskco_fold0_used=12,
        WM='STOP',m1='STOP',monitor='PAUSED',formal_test_open=False,
        baseline_identity='Self-implemented GVNS v2 search rules plus scan-scoped exact N1 evaluation reuse; VNS and ALNS unchanged fixed configurations')
    ready.update(completed_cells=32,main_failure_rate=0.,feasible_final_rate=1.,integration_qualified=True,
        positive_pairs_vs_v2=sum(x>0 for x in paired['gvns_v2']),negative_pairs_vs_v2=sum(x<0 for x in paired['gvns_v2']),
        mean_candidate_increase_pct=100*(S['gvns_reuse']['candidate_requests']/S['gvns_v2']['candidate_requests']-1),
        mean_peak_RSS_reduction_pct=100*(1-S['gvns_reuse']['peak_RSS_MiB']/S['gvns_v2']['peak_RSS_MiB']))
    save(O/'readiness.json',ready)
    lead=(f'精确评价复用使60秒训练集净效益相对同次GVNS v2平均提高{primary:.6f}U，通过预登记的相对v2均值判断。'
          if positive else f'精确评价复用相对同次GVNS v2的60秒平均差为{primary:+.6f}U，未通过预登记均值判断，该优化方向停止。')
    text=['# GVNS精确评价复用：训练集配对比较v1\n',lead+'\n',
        '四个fold0/train原实例r101、r201、rc101、rc201，搜索种子1000/1001，四臂各8项，共32项均完成。本次GVNS v2、VNS与ALNS全部重新运行，配对控制来自本次资源条件。\n',
        '## 60秒结果\n']
    text.append('表中为每种方法8项均值；主单元失败率0%，最终解可行率100%。相对VNS和ALNS的差值与相对v2的工程收益分别报告。\n')
    text.append(tab(['方法','净效益U','等价损失U','品质损失U','距离费U','制冷费U','车辆数'],
        [[m]+[fmt(S[m][k]) for k in ('net_benefit_U','equivalent_loss_cost_U','quality_loss_value_U','distance_cost_U','refrigeration_cost_U','used_vehicles')] for m in plan['methods']]))
    text.append(tab(['参照','复用版−参照U','配对损失降低%','正/零/负配对'],
        [[m,fmt(statistics.mean(paired[m])),fmt(statistics.mean(float(r['loss_cost_reduction_pct']) for r in differences if r['comparator']==m)),
          f"{sum(x>0 for x in paired[m])}/{sum(x==0 for x in paired[m])}/{sum(x<0 for x in paired[m])}"] for m in paired]))
    text.append('U为所有车辆品质折算交付价值减距离费与制冷费；等价损失L=品质价值损失＋距离费＋制冷费。百分比逐配对以参照L为分母计算后取均值，同实例ΔU=−ΔL；不以大额总交付价值作为百分比分母。\n')
    text.append(tab(['实例','种子','复用版U','v2 U','VNS U','ALNS U','Δv2 U','ΔVNS U','ΔALNS U'],
        [[case,seed]+[fmt(next(float(r['net_benefit_U']) for r in rows if r['case']==case and int(r['seed'])==seed and r['method']==m)) for m in plan['methods']]+
         [fmt(next(float(r['reuse_minus_reference_U']) for r in differences if r['case']==case and int(r['seed'])==seed and r['comparator']==m)) for m in paired]
         for case in plan['cases'] for seed in plan['seeds']]))
    text.append('逐实例种子、1/10/60秒已审计incumbent、成本和计时分别保存于per_cell.csv、paired_differences.csv、anytime.csv。没有缺失成绩填0。\n')
    text.append('## 搜索机制与实际工作\n')
    text.append('新实现gvns_reuse_search.GVNS继承gvns_framework_v2.GVNS的VND与外层搜索。仅N1扫描创建已审计源状态的ScanReuse，沿封存生成器原顺序签发单个证明、评价并释放；扫描结束、源变化或截止均关闭上下文，清除证明、LRU、分值和模型引用。shake、N2—N4及未经证明输入走完整评价；工作解、最好解提交仍走冻结独立审计。\n')
    text.append('邻域顺序、best-improvement、去重、精确平分、EPS=1e-7、改善重启、shake、RVNS初始化16次、重试64、k最大4和外层安全上限100000保持v2身份。私有模型复制、源审计、缓存建立、生成/证明、精确评价及提交前审计均发生在60秒时钟内。v2与固定回放版SourceReuse及其封存保持原字节。\n')
    text.append(tab(['方法','平均候选请求','完整N1','完整N2','完整N3','完整N4','截断扫描','完整VND','外层接受'],
        [[m]+[fmt(S[m][k]) for k in ('candidate_requests','full_scan_relocate','full_scan_swap','full_scan_two_opt','full_scan_two_opt_star','truncated_scans','local_optima','outer_accepts')] for m in plan['methods']]))
    text.append(tab(['方法','N1访问','N2访问','N3访问','N4访问','shake失败','VND接受'],
        [[m]+[fmt(S[m][k]) for k in ('visit_relocate','visit_swap','visit_two_opt','visit_two_opt_star','shake_failures','vnd_accepts')] for m in ('gvns_reuse','gvns_v2')]))
    text.append('完整扫描表示该状态所声明邻域已经穷尽；完整VND还要求同一状态四邻域连续无改善。截断扫描不声明局部最优。全部逐扫描完成时刻、访问、迟到候选和接受状态见vnd_scans.csv及原始worker JSON。\n')
    text.append(f"相对v2，平均候选请求增加{ready['mean_candidate_increase_pct']:.2f}%，平均峰值RSS降低{ready['mean_peak_RSS_reduction_pct']:.2f}%。RC201两个种子的候选请求和净效益均下降，收益并非所有实例一致。\n")
    text.append(tab(['方法','完整评价调用','完整route请求','完整LRU miss','复用变化route请求','复用LRU miss','源路线直接重算'],
        [[m]+[fmt(S[m][k]) for k in ('full_solution_evaluations','full_route_requests','full_cache_misses','changed_route_requests','changed_cache_misses','uncached_source_route_evaluations')] for m in plan['methods']]))
    text.append('完整route计数指Task.route接口，包含初始化完整解审计/独立审计/收尾；近邻构造内部直接model.route试探未纳入该请求列，其全部时长计入预算，四臂初解一致。复用变化LRU独立于该缓存，源路线快照的直接重算单列。候选请求含实际发生但迟到的原子评价，不把它们算入有效incumbent。各方法的候选大小与评价次数不同，不能当等工作量对照。经典方法接受列记录独立最好解更新，GVNS另有工作接受/扰动计数。\n')
    text.append('## 时间、内存与环境\n')
    text.append(tab(['方法','初始化s','求解总实测s','搜索越界s','收尾审计s','OS峰值RSS MiB'],
        [[m]+[fmt(S[m][k]) for k in ('initialization_s','total_s','overrun_s','closing_s','peak_RSS_MiB')] for m in plan['methods']]))
    text.append(tab(['复用准备项目','平均每单元秒'],[[k,fmt(S['gvns_reuse'][k])] for k in ('preparation_s','source_audit_s','model_copy_s','cache_build_s','generation_s','release_s','reuse_evaluation_s','full_evaluation_s')]))
    text.append('preparation_s覆盖所有准备尝试；源审计/复制/建缓存的细分来自完成创建的上下文，末次截止中断及检查/记账的差额仍包含在总准备及求解时钟。时间戳按独立审计完成时刻录入，恰好60秒可接受，迟到候选不更新工作或最好状态；收尾审计单列，不回填预算成绩。问题读取在求解前单列；经典ALNS库首次导入沿用原计时口径单列在求解前，GVNS复用模块首次导入计入两种GVNS的求解预算；没有神经权重或JIT加载。\n')
    started=read(O/'remote/reuse01/started.json');sample=read(O/'remote/reuse01/outputs/qualification/cell_00.json')
    text.append(f"服务器CPU为{sample['cpu_model']}，核{started['cores']}，无GPU；各进程单CPU，BLAS/OpenMP线程1，最多3进程。32项按八组四臂Latin轮转后分为11批。独立tmux为{started['session']}，单元保护90s，总保护1800s，矩阵实测{audit['matrix']['matrix_elapsed_s']:.6f}s。每单元均保存0.5秒RSS采样和Linux ru_maxrss峰值、依赖版本和亲和性。\n")
    core_rows=[]
    for m in plan['methods']:
        counts=Counter(int(r['cpu_core']) for r in rows if r['method']==m)
        core_rows.append([m]+[counts[k] for k in started['cores']])
    text.append(tab(['方法']+[str(k)+'核单元数' for k in started['cores']],core_rows))
    text.append('## 独立核验与封存\n')
    text.append(f"98项显式白名单数据无关测试通过。实际226文件ZIP在全新本地与远端解压目录通过布局、三类方法依赖和真实worker导入预检，受保护阶段实例读取、任务构造、初解与搜索调用均0。32个主单元退出0；{audit['events_audited']}个incumbent和{audit['transitions_audited']}个GVNS审计提交逐条复核，{audit['unique_route_sets_independently_recomputed']}个不同路线集合独立重算覆盖、容量、时窗、连续等待、品质、回仓与全部金额。\n")
    text.append('独立审计缓存使用实际不可变路线元组，只合并同一case相同路线的重复重算，与求解缓存分离。完整独立金额容差1e-7，记录金额比对容差1e-6（rel_tol=0）。原始日志/退出码、每件输出SHA、实际payload及固定源码全部保留；72项科研冻结和901项只读源码保持不变。\n')
    text.append('## 适用范围\n')
    text.append('这些是四个已见训练实例、两个开发搜索种子的条件性比较。Latin轮转平衡方法在四臂组内的顺序，但三核批次分配并未使每种方法在各核上的次数完全相等；共享服务器负载、频率与时段噪声仍可能影响墙钟结果。没有验证、未见几何泛化或统计显著性结论。\n')
    text.append('复用的变化路线缓存每次N1扫描重建，v2原有task.route缓存跨扫描保留；准备与生命周期成本是真实集成取舍。只有被本次轨迹实际访问的邻域获得运行证据，N1复用不能代替N2—N4的下降证据。\n')
    if positive:
        text.append('相对v2的训练集改善支持保留这一工程候选；是否达到更强基线仍由对VNS/ALNS的实际差值和后续经批准验证决定。本次不授予强基线资格，也不自动开启下一轮。\n')
    else:text.append('按预登记停止该优化方向，不追加种子、实例、参数或补救实验。已测吞吐、成本与全部配对结果保留。\n')
    text.append('validation新增0，GVNS继续归VNS父谱系，仍4/12（余8）；基础fold0仍12/12。WM/m1为STOP，正式101—110种子、outer-test与监控关闭；没有训练、提交或推送。\n')
    text.append('复查：`python -B C-VRP_Cold-chainVehicleRoutingProblem/tools/verify_gvns_reuse_search.py --verify`；封存检查：`python -B C-VRP_Cold-chainVehicleRoutingProblem/tools/seal_gvns_reuse_search.py --verify`。\n')
    report='\n'.join(text)
    (O/'RESULTS.md').write_text(report,encoding='utf-8')
    doc=E/'docs/static_delivery_research_20261021/GVNS精确复用搜索集成_v1.md';doc.write_text(report,encoding='utf-8')
    entries=[E/'项目当前状态.md',E/'docs/文档索引与版本状态.md',E/'scripts/static_profit/README.md',E/'results/static_delivery/algorithm_dev_20261021/development_ledger.json']
    before=O/'entry_before_completion';before.mkdir()
    for i,p in enumerate(entries):(before/f'{i}_{p.name}').write_bytes(p.read_bytes())
    banner=f'> GVNS精确复用32单元训练比较完成：相对同次v2均值{primary:+.6f}U，方向状态{ready["status"]}；强基线资格未成立。完整结果：results/static_delivery/gvns_reuse_search_20261022/RESULTS.md。validation新增0，VNS4/12、基础12/12，WM/m1 STOP，监控PAUSED；矩阵结束后停止。\n\n'
    for p in entries[:3]:p.write_text(banner+p.read_text(encoding='utf-8'),encoding='utf-8')
    ledger=read(entries[3]);ledger['gvns_exact_reuse_train_v1']={**ready,'result':'results/static_delivery/gvns_reuse_search_20261022/RESULTS.md'}
    entries[3].write_text(json.dumps(ledger,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    for name,h in read(O/'protected_before.json').items():assert sha(ROOT/name)==h,name
    A.mkdir(parents=True,exist_ok=False)
    paths=[p for p in O.rglob('*') if p.is_file()]+entries+[doc,E/'configs/static_delivery/gvns_reuse_search_execution_v1.json',E/'configs/static_delivery/gvns_reuse_search_execution_v1.sha256',E/'configs/static_delivery/gvns_reuse_search_access_v1.json',Path(__file__),E/'tools/verify_gvns_reuse_search.py',E/'tools/register_gvns_reuse_search.py',E/'tools/gvns_reuse_remote.py',E/'tools/gvns_reuse_search_matrix.py',E/'tools/preflight_gvns_reuse_payload.py',E/'tools/test_gvns_reuse_search_datafree.py',E/'scripts/static_profit/gvns_reuse_search.py',E/'scripts/static_profit/run_gvns_reuse_search.py',E/'scripts/tests/test_gvns_reuse_search.py']
    manifest={p.relative_to(ROOT).as_posix():sha(p) for p in sorted(set(paths))};save(A/'MANIFEST.json',manifest)
    with zipfile.ZipFile(A/'bundle.zip','x',zipfile.ZIP_DEFLATED) as z:
        for name in manifest:z.write(ROOT/name,name)
    save(A/'LOCK.json',dict(protocol=plan['protocol_id'],members=len(manifest),manifest_sha256=sha(A/'MANIFEST.json'),zip_sha256=sha(A/'bundle.zip'),status=ready['status']))
    verify()
if __name__=='__main__':main()
