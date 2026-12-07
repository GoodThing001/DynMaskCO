"""Report and append seal corrected-v2 qualification; never run solvers."""
import argparse
import csv
import datetime
import hashlib
import json
from pathlib import Path
import statistics
import sys
import zipfile
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
from project_paths import EXTENSION_ROOT as E,WORKSPACE_ROOT as ROOT
O=E/'results/static_delivery/gvns_qualification_v2_20261022'
A=E/'results/static_delivery/algorithm_mechanism_archives/gvns_train_qualification_v2'
D=E/'docs/static_delivery_research_20261021/GVNS训练资格纠错_v2.md'
def read(p):return json.loads(p.read_text(encoding='utf-8'))
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def dump(p,v):p.write_text(json.dumps(v,indent=2,ensure_ascii=False,allow_nan=False)+'\n',encoding='utf-8')
def mean(xs):return statistics.mean(xs)
def table(headers,rows):return '\n'.join(['|'+'|'.join(headers)+'|','|'+'|'.join(['---']*len(headers))+'|']+['|'+'|'.join(map(str,r))+'|' for r in rows])+'\n'
def csvrows(n):return list(csv.DictReader((O/n).open(encoding='utf-8-sig',newline='')))
def verify_archive():
    lock=read(A/'LOCK.json');manifest=read(A/'MANIFEST.json')
    assert sha(A/'bundle.zip')==lock['zip_sha256'] and sha(A/'MANIFEST.json')==lock['manifest_sha256']
    with zipfile.ZipFile(A/'bundle.zip') as z:
        assert len(z.namelist())==len(set(z.namelist()))==len(manifest)
        for n,h in manifest.items():assert hashlib.sha256(z.read(n)).hexdigest()==h,n
    return dict(status='PASS_GVNS_V2_ARCHIVE_SHA',members=len(manifest),lock_sha256=sha(A/'LOCK.json'))

def main():
    p=argparse.ArgumentParser();p.add_argument('--verify',action='store_true');a=p.parse_args()
    if a.verify:print(json.dumps(verify_archive()));return
    if A.exists():raise ValueError('archive exists; --verify only')
    audit=read(O/'audit.json');assert audit['status']=='COMPLETE_INDEPENDENTLY_AUDITED_TRAIN_QUALIFICATION' and audit['cells']==24 and audit['mechanism_qualified']
    plan=read(E/'configs/static_delivery/gvns_qualification_execution_v2.json')
    for n,h in read(O/'protected_before.json').items():assert sha(ROOT/n)==h,n
    for n,h in plan['native_sha256'].items():assert sha(E/'scripts/static_profit'/n)==h,n
    evidence=read(O/'remote_evidence_receipt.json')
    for row in evidence.values():assert sha(E/row['path'])==row['sha256']
    for platform in ('local','remote'):
        q=read(O/f'payload_preflight_{platform}_p2.json');assert all(v==0 for v in q['protected_import_phase'].values())
    rows=csvrows('per_cell.csv');diff=csvrows('paired_differences.csv');anytime=csvrows('anytime.csv')
    S={r['method']:r for r in audit['summary']};started=read(O/'remote/gvns02p2/started.json')
    means={m:mean(float(r['GVNS_minus_reference_U']) for r in diff if r['comparator']==m) for m in ('vns','alns')}
    text=['# GVNS训练资格纠错v2：完整结果\n',
        '**机制资格通过；观察性能见下表；尚未建立正式强基线资格，validation仍关闭。** 此结论分别对应实现/截止核验、训练例观测和后续验证资格，不能混称方法更强。\n',
        '用户显式授权本纠错矩阵一次。v1仍为3次实例加载前失败、21项未启动、0有效结果，其零自动重试规则及封存原字节保持不变；v2没有复用或退款。WM与m1仍STOP。\n',
        '## 修复、数据无关测试与实际payload\n',
        '实际worker为run_gvns_qualification_v2.py，明确导入gvns_framework_v2.GVNS；该类继承已测试的DeadlineCheckedGVNS，只修复统一截止与真实计数。原四邻域、规范化、随机shake语法、best-improvement VND、严格改善与重启、k_max4、16次RVNS初始化、64次重试、100000外层安全上限均未改。旧vns_search/alns_search及第三方源码保持原身份。\n',
        '完整扫描按scan_completed_s≤60确认；接受按独立审计完成时间≤60确认；局部最优声明有单独完成时刻及四个完整扫描时间，均须在预算内。末尾不改善/不可行评价即使迟到仍记录实际评价计数，但不补造扫描完成或局部最优。收尾记账完成时间与扫描/接受完成时间分开。\n',
        '60项显式数据无关测试通过，真实实例/初始化/搜索调用0。初版边界测试假时钟受浮点舍入影响失败1项，原72项运行日志及测试源保留；修正假时钟并去除重复测试导入后60项通过，没有改算法以迎合测试。\n',
        '实际ZIP共223文件，完整只读MASKCO源码目录及固定ALNS依赖均包含。全新本地解压目录和远端实际解压目录逐件SHA、validate_layout、实际worker/矩阵入口及三方法依赖导入均通过；导入阶段文件/函数探针记录原实例读取、ProfitTask构造、初解及搜索调用全为0，未导入JAX后端。清单SHA所需原始字节读取只属于完整性检查，不解析实例，不当成新角色求解。\n',
        '首版payload的远端纯导入预检捕获Python3.10不支持co_qualname的探针兼容问题，主实验尚未启动；保留首版ZIP、原预检成功/失败记录及原目录。只修正探针，另建p2实际ZIP与本地/远端解压目录重新预检，算法源SHA及登记矩阵不变。p2双端预检通过后才启动唯一一次v2矩阵。\n',
        '## 60秒净效益与成本\n',
        '四个fold0/train原实例r101/r201/rc101/rc201，搜索种子1000/1001，三方法共24项均独立进程/缓存；各方法在线近邻初解在规范路线集合意义上相同。没有教师或权重输入，无训练更新。\n']
    text.append(table(['方法','净效益U','品质价值损失U','距离费U','制冷费U','车辆数','迭代/外层提议'],
        [[m]+[f"{S[m][k]:.6f}" for k in ('net_benefit_U','quality_loss_value_U','distance_km','refrigeration_cost_U','used_vehicles','iterations')] for m in plan['methods']]))
    text.append(table(['对照','GVNS−对照U','配对等价损失成本降低%'],
        [[m,f'{means[m]:+.6f}',f"{mean(float(r['loss_cost_reduction_pct']) for r in diff if r['comparator']==m):+.6f}"] for m in ('vns','alns')]))
    text.append('百分比以各配对的参照等价损失成本L为分母，再取均值；L=品质损失＋距离费＋制冷费，同实例ΔU=−ΔL，不用净效益分母。\n')
    text.append(table(['实例','种子','GVNS−原VNS U','GVNS−原ALNS U'],
        [[case,seed]+[f"{next(float(r['GVNS_minus_reference_U']) for r in diff if r['case']==case and int(r['seed'])==seed and r['comparator']==m):+.6f}" for m in ('vns','alns')]
         for case in plan['cases'] for seed in plan['seeds']]))
    text.append('全部逐实例/种子净效益、成本、车辆、候选/缓存/计时见per_cell.csv；配对差值含负结果见paired_differences.csv。搜索种子不是独立训练重复，不做跨未见几何泛化或显著性宣称。\n')
    text.append('## 实际下降过程与工作量\n')
    gv=[r for r in rows if r['method']=='gvns']
    keys=('full_scan_relocate','full_scan_swap','full_scan_two_opt','full_scan_two_opt_star','truncated_scans','local_optima','vnd_accepts','shake_failures')
    text.append(table(['实例','种子','完整N1','完整N2','完整N3','完整N4','截断扫描','完整VND局部声明','VND改善接受','shake失败'],
        [[r['case'],r['seed']]+[r[k] for k in keys] for r in gv]))
    text.append('完整N1—N4计数是邻域扫描次数；完整VND局部声明要求当前状态连续四邻域完整无改善。完整扫描不等于已获联合局部最优；截止截断不计局部最优。逐扫描源状态、最好邻居、完成时刻、语法/唯一移动及实际评价数见vnd_scans.csv，原始JSON保存四状态及所有审计提交。\n')
    if all(float(r['full_scan_swap'])==float(r['full_scan_two_opt'])==float(r['full_scan_two_opt_star'])==0 for r in gv):
        total_n1=sum(int(r['full_scan_relocate']) for r in gv)
        text.append(f'本轮实际轨迹的重要限制：八次GVNS全部完成16次RVNS初始化后，只进入第一个外层提议；合计{total_n1}次完整N1扫描及8次N1截断，没有进入N2—N4下降，没有完整结束一次VND，也没有外层改善接受。N2—N4实现由源码/数据无关测试覆盖，本轮不宣称其真实实例完整下降已得到实证。最好解改善来自已审计的初始化扰动及N1扫描中间发现，不能说完成了全套GVNS下降。\n')
    text.append(table(['方法','实际完整解评价调用','route请求','缓存miss','GVNS候选请求','接受计数（定义不同）','最好解更新'],
        [[m,f"{S[m]['solution_evaluations']:.3f}",f"{S[m]['route_requests']:.3f}",f"{S[m]['cache_misses']:.3f}",f"{S[m]['candidate_requests']:.3f}" if S[m]['candidate_requests'] is not None else '未采集该口径',f"{S[m]['accepted']:.3f}",f"{S[m]['best_updates']:.3f}"] for m in plan['methods']]))
    text.append('GVNS接受数为RVNS＋VND＋外层独立审计后改善接受，shake中间步骤另计；原VNS/ALNS栏只计预算内独立审计最好解更新，不冒充ALNS全部工作解接受次数。保留原方法控制流，因此ALNS完整工作接受总数未采集；不把这几个接受栏当同口径排名。完整解评价调用含初始化/审计/收尾；GVNS候选请求与这些总调用分列。route缓存miss不覆盖近邻初始化器内部直接model.route调用，不宣称等工作量。\n')
    text.append(table(['方法','1秒U','10秒U','60秒U'],
        [[m]+[(lambda xs:f'{mean(xs):.6f} / n={len(xs)}' if xs else '无有效结果')([float(r['net_benefit_U']) for r in anytime if r['method']==m and int(r['seconds'])==t and r['valid']=='True']) for t in (1,10,60)] for m in plan['methods']]))
    text.append('## 资源、时长和核验\n')
    started_local=datetime.datetime.fromisoformat(started['created_utc']).astimezone(datetime.timezone(datetime.timedelta(hours=8))).isoformat()
    text.append(f"启动于{started_local}（北京时间），CPU逻辑核{started['cores']}，每进程单核/线程1，无GPU；八块顺序执行，同一实例种子下三方法并发，方法到核心按预登记轮换。资源准入快照保留，未停止其他任务；共享服务器并发噪声仍存在。主矩阵实测{audit['matrix']['matrix_elapsed_s']:.6f}s，900秒总保护/90秒单元保护，所有24进程及主进程退出0。实际payload预检/等待均不混入60秒求解预算。\n")
    text.append(table(['方法','求解总实测s','初始化s','越界s','收尾s','实例加载s（预算外）','采样RSS峰值MiB'],
        [[m]+[f"{S[m][k]:.6f}" for k in ('total_s','initialization_s','overrun_s','closing_s','problem_loading_s','peak_RSS_MiB')] for m in plan['methods']]))
    text.append('导入/实例加载单列；初始化、shake、VND/经典算子、缓存、接受前独立审计计入60秒。单元原始JSON另含实际依赖版本、CPU型号、加载、端到端包装时间及采样记录。总实测含越界原子操作与收尾审计，迟到状态不会提高1/10/60秒成绩；峰值是采样下界。\n')
    text.append(f"独立审计{audit['incumbents_audited']}个incumbent、{audit['accepted_transitions_audited']}个GVNS审计提交及{audit['independently_audited_route_sets']}份路线集合；对{audit['complete_scan_metadata_enumerations']}次完整扫描独立枚举元数据核对覆盖数量，并核对VND重启、所报最好邻居与局部声明。最终/历史/接受/所报扫描最好解的覆盖、容量、时窗、品质、回仓、金额重算通过；最终逐车时刻和品质金额在independent_routes.json。不把源码/测试及计数审计声称为数学全局最优证明。72科研冻结、{audit['readonly_sources_unchanged']}只读源码、全部旧封存原字节未变。\n")
    text.append('## 三种资格分别结论\n')
    text.append(f"机制资格：本轮实现/范围/截止/独立金额与硬约束核验通过。观察到的性能：GVNS相对原VNS平均{means['vns']:+.6f}U，相对原ALNS平均{means['alns']:+.6f}U，逐对正负均保留。强基线资格：仍未建立正式广泛性能证据；四个已见训练实例、两个搜索种子和一个主情景不能替代允许validation的预先登记比较。\n")
    negative_counts={m:sum(float(r['GVNS_minus_reference_U'])<0 for r in diff if r['comparator']==m) for m in ('vns','alns')}
    text.append(f"相对原VNS的8对中{negative_counts['vns']}对为负，相对原ALNS的8对中{negative_counts['alns']}对为负。当前观察不支持把本候选替换原VNS或贴上更强基线标签，不根据这些结果追加参数、实例或搜索长度。机制合格的范围是代码/受控边界及已访问轨迹的一致性，不能冒充所有邻域均在真实实例完成VND的证据。\n")
    text.append('后续可以讨论预登记基线验证的机制准入，但本次未授权执行。GVNS继续归vns谱系：第0折4/12、剩8，新增validation0；不得借新名称重置。正式测试前仍需锁定实现/固定参数与候选清单、明确历史几何可见性和允许结论、完成预先授权的验证与强基线资格判定。本轮不追加参数/实例/种子，不改MASKCO配方、不训练、不恢复监控、不提交或推送。\n')
    text.append('```powershell\npython -B C-VRP_Cold-chainVehicleRoutingProblem/tools/verify_gvns_qualification_v2.py\npython -B C-VRP_Cold-chainVehicleRoutingProblem/tools/seal_gvns_v2.py --verify\npython -B C-VRP_Cold-chainVehicleRoutingProblem/tools/audit_and_seal_publication_protocol_v1.py\n```\n以上仅独立审计/字节核验，不启动新的求解矩阵。\n')
    (O/'RESULTS.md').write_text('\n'.join(text),encoding='utf-8');D.write_text('\n'.join(text),encoding='utf-8')
    ready=dict(status='MECHANISM_QUALIFIED_TRAIN_OBSERVATIONS_ONLY',mechanism_qualified=True,observed_mean_differences_U=means,
        strong_baseline_qualified=False,future_validation_mechanism_candidate=True,validation_authorized=False,new_validation=0,
        vns_parent_used=4,vns_remaining=8,v1_unchanged=True,v1_failures_retained=3,v1_unstarted_retained=21,WM='STOP',m1='STOP',monitor='PAUSED',formal_test_open=False)
    ready.update(mechanism_qualification_scope='source/data-free cutoff and observed audited trajectories, not completion of all neighborhoods on real instances',
        negative_pairs_vs_vns=negative_counts['vns'],negative_pairs_vs_alns=negative_counts['alns'],
        full_vnd_completions=sum(int(r['local_optima']) for r in gv),real_full_scans_other_neighborhoods=sum(int(r[k]) for r in gv for k in ('full_scan_swap','full_scan_two_opt','full_scan_two_opt_star')))
    dump(O/'readiness.json',ready)
    ledger=E/'results/static_delivery/algorithm_dev_20261021/development_ledger.json';before=O/'development_ledger_before_completion.json'
    if before.exists():raise ValueError('completion already recorded')
    before.write_bytes(ledger.read_bytes());l=read(ledger);l['gvns_train_qualification_v2']=dict(**ready,previous_ledger_sha256=sha(before),result=(O/'RESULTS.md').relative_to(E).as_posix());dump(ledger,l)
    banner='> GVNS显式纠错v2已完成24单元并独立核验，机制资格通过；训练性能与强基线资格分别披露。结果：results/static_delivery/gvns_qualification_v2_20261022/RESULTS.md。v1原失败封存保留，新增validation0，vns父谱系仍4/12；WM/m1仍STOP，正式测试与周期监控关闭。以下历史记录保留。\n\n'
    entries=[E/'项目当前状态.md',E/'docs/文档索引与版本状态.md',E/'scripts/static_profit/README.md']
    for entry in entries:
        old=entry.read_bytes();p=O/('entry_before_completion_'+entry.name)
        if p.exists():raise ValueError('entry snapshot exists')
        p.write_bytes(old);entry.write_text(banner+old.decode('utf-8'),encoding='utf-8')
    names=['register_gvns_v2.py','test_gvns_v2_datafree.py','preflight_gvns_v2_payload.py','gvns_v2_remote.py','gvns_v2_remote_p2.py','gvns_qualification_matrix_v2.py','verify_gvns_qualification_v2.py','seal_gvns_v2.py']
    files=[p for p in O.rglob('*') if p.is_file()]+[E/'tools'/n for n in names]+list((E/'scripts/static_profit').glob('*.py'))
    files+=[E/'scripts/tests'/n for n in ('test_static_profit_scope.py','test_gvns_framework.py','test_gvns_v2.py')]
    files+=[E/'configs/static_delivery'/n for n in ('gvns_qualification_execution_v2.json','gvns_qualification_execution_v2.sha256','gvns_qualification_access_v2.json')]
    files+=[D,ledger]+entries;files=sorted(set(files));manifest={p.relative_to(ROOT).as_posix():sha(p) for p in files}
    for path in files:assert not path.is_symlink()
    A.mkdir(parents=True,exist_ok=False);dump(A/'MANIFEST.json',manifest)
    with zipfile.ZipFile(A/'bundle.zip','x',zipfile.ZIP_DEFLATED,compresslevel=6) as z:
        for path in files:z.write(path,path.relative_to(ROOT).as_posix())
    dump(A/'LOCK.json',dict(identity='GVNS_CORRECTION_V2_TRAIN_QUALIFICATION',members=len(manifest),manifest_sha256=sha(A/'MANIFEST.json'),zip_sha256=sha(A/'bundle.zip'),
        created_utc=datetime.datetime.now(datetime.timezone.utc).isoformat(),mechanism_qualified=True,strong_baseline_qualified=False,validation_open=False,v1_preserved=True))
    print(json.dumps(verify_archive()))
if __name__=='__main__':main()
