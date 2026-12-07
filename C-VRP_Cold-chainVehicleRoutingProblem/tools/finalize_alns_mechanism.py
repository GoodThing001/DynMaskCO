"""Report and append-seal the completed train mechanism study; never search/train."""
import argparse
import csv
import datetime
import hashlib
import json
from pathlib import Path
import statistics
import subprocess
import sys
import zipfile
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
from project_paths import EXTENSION_ROOT as E,WORKSPACE_ROOT as ROOT

O=E/'results/static_delivery/alns_mechanism_20261021'
A=E/'results/static_delivery/algorithm_mechanism_archives/m1_train_alns'
LABELS={'original_alns':'原固定ALNS','trained_alns':'训练热图ALNS','shuffled_alns':'打乱热图ALNS','base_maskco':'v3基础MASKCO'}

def read(p):return json.loads(p.read_text(encoding='utf-8'))
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def dump(p,v):p.write_text(json.dumps(v,indent=2,ensure_ascii=False,allow_nan=False)+'\n',encoding='utf-8')
def mean(xs):return statistics.mean(xs)
def csvrows(n):return list(csv.DictReader((O/n).open(encoding='utf-8-sig',newline='')))
def table(headers,rows):
    return '\n'.join(['|'+'|'.join(headers)+'|','|'+'|'.join(['---']*len(headers))+'|']+['|'+'|'.join(map(str,r))+'|' for r in rows])+'\n'
def verify():
    lock=read(A/'LOCK.json')
    assert sha(A/'bundle.zip')==lock['zip_sha256']
    assert sha(A/'MANIFEST.json')==lock['manifest_sha256']
    manifest=read(A/'MANIFEST.json')
    with zipfile.ZipFile(A/'bundle.zip') as z:
        assert len(z.namelist())==len(set(z.namelist()))==len(manifest)
        for n,h in manifest.items():assert hashlib.sha256(z.read(n)).hexdigest()==h,n
    print(json.dumps(dict(status='PASS_ARCHIVE_SHA',members=len(manifest),lock_sha256=sha(A/'LOCK.json'))))

def main():
    p=argparse.ArgumentParser();p.add_argument('--verify',action='store_true');args=p.parse_args()
    if args.verify:verify();return
    if A.exists():raise RuntimeError('archive exists; use --verify; never overwrite')
    audit=read(O/'audit.json');assert audit['status']=='COMPLETE_AUDITED_TRAIN_ONLY_MECHANISM'
    assert audit['gate']['complete_and_valid'] and audit['observed_runs']==64 and audit['probe_pairs']==64
    assert not audit['gate']['mechanism_performance_gate'] and not audit['gate']['scope_clean']
    assert not audit['gate']['admit_next_validation_proposal']
    scoped=read(O/'train_scoped_tests.json');assert scoped['tests']==9 and not scoped['failures'] and not scoped['errors']
    evidence=read(O/'remote_evidence_receipt.json');assert len(evidence['jobs'])==5
    for job in evidence['jobs'].values():
        for row in job['files'].values():assert sha(E/row['local'])==row['sha256']
    plan=read(E/'configs/static_delivery/alns_mechanism_prereg_v2.json')
    for n,h in plan['native_sources'].items():assert sha(E/'scripts/static_profit'/n)==h,n
    freeze=subprocess.run([sys.executable,'-B',str(E/'tools/audit_and_seal_publication_protocol_v1.py')],capture_output=True,text=True)
    dump(O/'freeze_recheck.json',dict(exit_code=freeze.returncode,stdout=freeze.stdout,stderr=freeze.stderr))
    assert freeze.returncode==0
    runs=csvrows('per_run.csv');diff=csvrows('paired_differences.csv');probes=csvrows('same_state_probes.csv');anytime=csvrows('anytime.csv')
    S={(r['regime'],r['arm']):r for r in audit['summary']}
    text=['# MASKCO引导ALNS修复：训练集机制诊断完整结果\n',
      '**决定：停止当前候选，不进入下一轮验证，不自动追加搜索。** 排序贡献可辨认，但完整60秒搜索未超过基础MASKCO，预登记性能门槛未通过；此外，附带旧功能测试存在范围偏离，scope_clean=false。\n',
      '本轮没有训练网络。只用既有fold0、1440步、mask20基础检查点，推理compiled/highest/vectorized，remove10/top8、无全位置回退。四臂主比较仅r101/r201/rc101/rc201原实例、fold0 train、种子1000/1001、主品质情景；32迭代及60秒共64单元，不是validation或泛化证据。名单/规则在运行前锁定，接口纠错和后处理恢复另行登记，均保留原件。\n',
      '## 主要净效益结果\n',
      '下表为4实例×2搜索种子的配对均值，所有最终解覆盖、容量、时窗、品质、回仓和金额独立复算通过。每种制度每臂n=8。\n']
    text.append(table(['方法','固定32步净效益U','60秒净效益U','60秒迭代数','60秒总实测s'],[[LABELS[a],f"{S['fixed',a]['net_benefit_U']:.6f}",f"{S['wall',a]['net_benefit_U']:.6f}",f"{S['wall',a]['iterations']:.2f}",f"{S['wall',a]['total_s']:.6f}"] for a in LABELS]))
    dr=[]
    for regime in ('fixed','wall'):
        for comp in ('original_alns','shuffled_alns','base_maskco'):
            ds=[r for r in diff if r['regime']==regime and r['comparator']==comp]
            dr.append([regime,LABELS[comp],f"{mean(float(r['delta_U']) for r in ds):+.6f}",f"{mean(float(r['relative_loss_reduction_pct']) for r in ds):+.6f}%"])
    text+=['训练热图ALNS减各对照；相对变化以每个配对的等价损失成本为分母后取均值，不能用净效益百分比替代。L=品质价值损失＋距离费＋制冷费，且同实例中Δ净效益=−ΔL。\n',table(['制度','对照','Δ净效益U','相对损失成本降低'],dr)]
    text.append('60秒逐实例差值（先对两个搜索种子平均）：\n')
    text.append(table(['实例','相对原ALNS ΔU','相对打乱 ΔU','相对基础MASKCO ΔU'],[[case]+[f"{mean(float(r['delta_U']) for r in diff if r['case']==case and r['regime']=='wall' and r['comparator']==c):+.6f}" for c in ('original_alns','shuffled_alns','base_maskco')] for case in plan['cases']]))
    text.append('## 同状态排序贡献与工作量\n')
    text.append(f"固定训练热图轨迹前8步×4例×2种子，64对同状态探针：训练减打乱平均 **{audit['gate']['same_state_probe_mean_U']:+.6f} U**。各例均值见下表。两臂每次都完整前向、同一残余路线/移除集/候选配额、相同精确遗憾修复和审计；不把探针解反馈搜索。\n")
    text.append(table(['实例','同状态训练减打乱U'],[[c,f'{v:+.6f}'] for c,v in audit['gate']['same_state_case_means'].items()]))
    text.append(table(['方法','32步插入位置请求','单客户检查','独立路线缓存miss','总实测s'],[[LABELS[a],f"{S['fixed',a]['exact_positions']:.2f}",f"{S['fixed',a]['singleton_checks']:.2f}",f"{S['fixed',a]['oracle_cache_misses']:.2f}",f"{S['fixed',a]['total_s']:.6f}"] for a in LABELS]))
    text.append('训练/打乱/基础固定32步均为14080个精确插入位置请求＋1760个单客户检查；训练与打乱逐步匹配440＋55。原ALNS保留greedy/遗憾2全扫描，固定迭代不等候选工作量。计数为实际送入严格路线oracle的请求（含不可行项及缓存命中）；缓存miss另列，并不声称等独特候选、等FLOPs或等时间。墙钟截止时未完成迭代的已耗候选也计入总计数。\n')
    text.append('## 目标分解、接受与anytime\n')
    text.append(table(['60秒方法','品质损失U','距离费U（本模型1U/km）','制冷费U','总L U','车辆数'],[[LABELS[a]]+[f"{S['wall',a][k]:.6f}" for k in ('quality_loss_value_U','distance_km','refrigeration_cost_U','equivalent_loss_cost_U','used_vehicles')] for a in LABELS]))
    text.append(table(['60秒方法','接受总数','改善接受','等目标接受','劣化接受','位置请求','缓存miss'],[[LABELS[a]]+[f"{S['wall',a][k]:.3f}" for k in ('accepted','accepted_improving','accepted_equal_objective','accepted_worse','exact_positions','oracle_cache_misses')] for a in LABELS]))
    text.append('接受总数包含大量等目标/自环，不能当成有效改善次数；ALNS工作解可接受劣化，最好完整可行解独立保存。基础版只保留严格改善。\n')
    text.append(table(['方法','1秒U','10秒U','60秒U'],[[LABELS[a]]+[f"{mean(float(r['net_benefit_U']) for r in anytime if r['arm']==a and int(r['seconds'])==t and r['valid']=='True'):.6f}" for t in (1,10,60)] for a in LABELS]))
    text.append('所有1/10/60秒记录均有效；时间戳以独立审计完成为准。完整逐实例、种子、目标分解与实际候选数见per_run.csv；配对差值见paired_differences.csv；逐路线发车/回仓/服务时刻与品质及金额见independent_routes.json；全部历史incumbent在各原始JSON中。\n')
    text.append('## 资源与计时\n')
    text.append('经典每次单逻辑CPU，神经单逻辑CPU＋单张RTX5090（物理GPU1，进程内cuda:0），Xeon Platinum8455C。不同任务固定到不同逻辑核；服务器共享，其他任务存在，未中断它们，不能把这些秒数当独占硬件确定常数。JAX/jaxlib0.6.2、Flax0.10.4、Optax0.2.4、NumPy2.2.6，线程上限1，GPU同步后开始求解。每单元新ProfitTask/独立缓存，共同确定性在线初解；训练集r101预热，不使用教师时刻。\n')
    resource_rows=[]
    for g,j in audit['jobs'].items():
        q=j['resources'];l=j['loading'] or {};ident=j['identity']
        resource_rows.append([g,j['exit_code'],f"{q['elapsed_s']:.6f}",f"{q['observed_peak_tree_rss_bytes']/2**20:.2f}",q['observed_peak_own_gpu_MiB'],f"{l.get('checkpoint_loading_s',ident.get('loading_s',0)):.6f}",f"{l.get('train_only_jit_s',ident.get('warmup_s',0)):.6f}"])
    text.append(table(['任务','退出码','作业内总实测s','采样峰值RSS MiB','自有显存MiB','加载s','预热/JIT s'],resource_rows))
    text.append('作业内实测含失败、兼容性检查、监控与输出等；各任务时间不可当作同时开始的总完成延迟。JAX导入等不全包含在checkpoint加载栏，已包含作业内实测。峰值来自采样，只是观测下界，RSS树求和可能重复共享页。没有新增训练，新增训练时间/步数均0；合法检查点三件SHA见预登记及loading.json。\n')
    time_rows=[]
    for a in LABELS:
        rs=[r for r in runs if r['regime']=='wall' and r['arm']==a]
        time_rows.append([LABELS[a],f"{S['wall',a]['initialization_s']:.6f}",f"{S['wall',a]['overrun_s']:.6f}",f"{max(float(r['overrun_s']) for r in rs):.6f}",f"{S['wall',a]['closing_s']:.6f}"])
    text.append(table(['方法','平均初始化s','平均越界s','最大越界s','平均收尾审计s'],time_rows))
    text.append('初始化、特征构造/传输、前向、精确修复、接受前独立审计均在60秒预算内；加载/JIT单列。不将越界原子操作或收尾结果加回60秒incumbent。总实测是60秒预算＋实际越界＋收尾（另有微小记账开销），不是把约60.071秒候选当严格60秒解。功能计时/接收门禁已有测试；逐事件时间及GPU同步标记已独立核查。\n')
    text.append('## 失败、范围偏离与结论限度\n')
    text.append('最初16个引导/打乱单元因残余路线未满足旧特征函数完整覆盖接口而零迭代失败，另列保存，不将回退初解计为性能。纠错v2只复用合法控制、补尚无有效候选的40单元；没有增加调参。m2_r/m2_rc在有效主实验完成后的探针JSON list/tuple后处理失败，保留退出1。独立probes2只重放预登记前缀，退出0，不重跑主实验。故“64有效单元0求解失败”不等于“整个工程0失败”。全部80次主单元尝试中16次接口失败（20%）；64个有资格纳入的单元全部可行（100%）、无求解失败，不能抹掉前16次。3/5作业非零退出，2个后处理错误完成报告恢复，原进程身份不改。\n')
    text.append('旧通用功能测试还重算c105（fold0 test）和c205（fold0 validation）近邻初解，各2次。没有在它们运行候选、调参、训练或正式种子，但确实超出本轮仅train访问边界；全程scope_clean=false，详情与原27项测试日志保留。后续白名单9项train范围测试通过。本轮主四臂仍只有既定R/RC训练例，不能以角色标签声称全程从未访问其他数据。\n')
    text.append('候选与基础MASKCO有真实工程差异：固定ALNS自适应移除/SA工作解探索＋热图遗憾修复；没有预先认定论文创新。候选同时把原ALNS greedy槽改成遗憾2，且RNG改成配对计数流，因此候选−原ALNS不是纯热图效应，也不是v3原ALNS随机轨迹的逐位重现。训练−打乱及同状态探针支持已有检查点的排序信息，但打乱矩阵可能较劣，尚不能替代无热图遗憾2-only/等候选非学习排序消融；没有隔离证明SA或自适应探索独立增益。\n')
    text.append('预登记完整门槛见audit.json：同状态排序、固定工作量训练减打乱均通过；60秒相对原ALNS均值为正且3/4实例为正，相对打乱4/4为正；相对基础MASKCO均值为负，性能门槛失败，另有范围洁净性失败。当前候选停止，必要消融只列研究缺项，本轮不执行。四例仅覆盖既往已见R/RC几何，2个搜索种子不是2次独立训练，不作显著性/泛化或优势宣称。\n')
    text.append('## 下一阶段与复查\n')
    text.append('后续验证/推断与强VNS来源清单见docs/static_delivery_research_20261021/后续验证与强VNS核验草案_v1.md，尚未启用。必须先解决方法谱系预算归属（不能改名重置；归基础时fold0已12/12）、旧几何可见性及功能测试范围偏离、必要消融与强VNS的VND/扰动来源对应。原VNS身份保留。正式101—110和outer-test关闭，周期监控保持暂停，未提交/推送。\n')
    correction=read(O/'v3_percentage_correction.json')
    text.append('v3百分比已仅追加更正：以每实例等价损失成本计算后按几何宏平均，基础版相对ALNS为−0.267485%，相对原生VNS为＋0.759205%；原净效益U差值不变。原v3封存字节保持不变，不能把原净效益分母百分比继续当冻结性能指标。更正数据：v3_percentage_correction.json。\n')
    text.append('```powershell\npython -B C-VRP_Cold-chainVehicleRoutingProblem/tools/verify_alns_mechanism.py\npython -B C-VRP_Cold-chainVehicleRoutingProblem/tools/finalize_alns_mechanism.py --verify\npython -B C-VRP_Cold-chainVehicleRoutingProblem/tools/audit_and_seal_publication_protocol_v1.py\n```\n')
    text.append('上述命令仅重算审计/核验，不启动训练或搜索；审计输出可复算，封存ZIP只读追加。训练范围测试白名单及9项结果在train_scoped_tests.log/json；避免再次运行含跨折实例的旧通用发现。\n')
    (O/'RESULTS.md').write_text('\n'.join(text),encoding='utf-8')
    ready=dict(decision=audit['gate']['decision'],mechanism_performance_gate=False,scope_clean=False,
        next_validation_authorized=False,candidate_stopped=True,new_training_steps=0,new_validation_configurations=0,
        base_fold0_budget='12/12 unchanged',formal_test_open=False,periodic_monitor='PAUSED unchanged',
        verified=dict(primary_cells=64,same_state_probe_pairs=64,best_incumbents=1989,train_scoped_tests=9,
            frozen_files=72,readonly_python_files=audit['readonly_sources_verified']),
        missing=['Complete candidate benefit vs base MASKCO at strict60s failed.',
            'Resolve recorded incidental functional-test out-of-role access before any admission.',
            'No-heatmap regret2 ALNS and equal-shortlist nonlearned ranking ablations not authorized/run.',
            'Strong VNS source/code VND/shaking identity and adaptation remain unqualified.',
            'Method/parent-budget assignment, previously visible geometry inference contract and new protocol approval not resolved.'],
        result='results/static_delivery/alns_mechanism_20261021/RESULTS.md')
    dump(O/'readiness.json',ready)
    ledger=E/'results/static_delivery/algorithm_dev_20261021/development_ledger.json'
    before=O/'development_ledger_before_mechanism_completion.json'
    assert not before.exists();before.write_bytes(ledger.read_bytes())
    l=read(ledger);l['latest_complete_before_mechanism']=l['latest_complete']
    l['latest_complete']='m1 train ALNS mechanism:64 primary +64 same-state pairs; STOP candidate; v3 remains latest complete crossfold development baseline.'
    l['train_alns_mechanism']=dict(**ready,previous_ledger_sha256=sha(before),archive=A.relative_to(E).as_posix(),
        authoritative_validation_registry='results/static_delivery/algorithm_crossfold_20261021/validation_configuration_registry_v4.json',
        authoritative_validation_registry_sha256=plan['budget_sha256'])
    dump(ledger,l)
    banner='> 最新已完成：MASKCO引导ALNS训练集机制诊断，64有效主单元＋64对同状态探针独立核验。热图排序有贡献，但60秒低于基础MASKCO17.35 U，预登记门槛未通过，停止当前候选；附带旧测试存在范围偏离。结果：results/static_delivery/alns_mechanism_20261021/RESULTS.md。新增训练/验证配置均0，正式测试关闭，监控仍暂停。v3仍为最新完整跨折开发基线；以下执行中条目保留历史身份。\n\n'
    entries=[E/'项目当前状态.md',E/'docs/文档索引与版本状态.md',E/'scripts/static_profit/README.md']
    for entry in entries:
        original=entry.read_bytes();snapshot=O/('entry_before_completion_'+entry.name);assert not snapshot.exists();snapshot.write_bytes(original)
        entry.write_text(banner+original.decode('utf-8'),encoding='utf-8')
    # An append-only evidence archive. Existing v0-v3 are only rehashed by auditor.
    files=[p for p in O.rglob('*') if p.is_file()]
    files += [E/'configs/static_delivery'/n for n in ('alns_mechanism_prereg_v1.json','alns_mechanism_prereg_v1.sha256','alns_mechanism_prereg_v2.json','alns_mechanism_prereg_v2.sha256')]
    files += [E/'docs/static_delivery_research_20261021'/n for n in ('MASKCO引导ALNS训练机制_v1.md','后续验证与强VNS核验草案_v1.md')]
    files += list((E/'scripts/static_profit').glob('*.py'))
    files += [E/'scripts/tests/test_alns_mechanism.py',E/'scripts/tests/test_static_profit_timing.py',E/'scripts/tests/test_static_profit_repair.py',E/'tools/verify_alns_mechanism.py',Path(__file__),E/'tools/audit_alns_remote_evidence.py',E/'tools/replay_alns_mechanism_probes.py',E/'tools/alns_mechanism_remote.py',E/'tools/register_alns_interface_correction.py',ledger]+entries
    for p in files:
        assert p.is_file() and not p.is_symlink()
    files=sorted(set(files));manifest={p.relative_to(ROOT).as_posix():sha(p) for p in files}
    A.mkdir(parents=True,exist_ok=False);dump(A/'MANIFEST.json',manifest)
    with zipfile.ZipFile(A/'bundle.zip','x',zipfile.ZIP_DEFLATED,compresslevel=6) as z:
        for p in files:z.write(p,p.relative_to(ROOT).as_posix())
    dump(A/'LOCK.json',dict(study='m1_train_alns_mechanism_NOT_VALIDATION',created_utc=datetime.datetime.now(datetime.timezone.utc).isoformat(),
        members=len(manifest),manifest_sha256=sha(A/'MANIFEST.json'),zip_sha256=sha(A/'bundle.zip'),
        preserved_v0_v3=True,checkpoint_included=False,checkpoint_identity=plan['checkpoint'],decision=ready['decision']))
    verify()

if __name__=='__main__':main()
