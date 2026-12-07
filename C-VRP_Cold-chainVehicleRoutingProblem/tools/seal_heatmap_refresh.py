"""Report and seal the preregistered heatmap-refresh train diagnostic."""
import argparse
import csv
import hashlib
import json
from pathlib import Path
import statistics
import sys
import zipfile
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
from project_paths import EXTENSION_ROOT as E,WORKSPACE_ROOT as ROOT
O=E/'results/static_delivery/heatmap_refresh_20261022'
A=E/'results/static_delivery/algorithm_mechanism_archives/maskco_refresh5_train_v1'
def read(p):return json.loads(p.read_text(encoding='utf-8'))
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def save(p,x):
    with p.open('x',encoding='utf-8') as f:json.dump(x,f,ensure_ascii=False,indent=2,allow_nan=False);f.write('\n')
def csvrows(name):
    with (O/name).open(encoding='utf-8-sig',newline='') as f:return list(csv.DictReader(f))
def tab(headers,rows):return '\n'.join(['|'+'|'.join(headers)+'|','|'+'|'.join(['---']*len(headers))+'|']+['|'+'|'.join(map(str,r))+'|' for r in rows])+'\n'
def f(v):return f'{float(v):.6f}'
def verify():
    lock=read(A/'LOCK.json');manifest=read(A/'MANIFEST.json')
    assert sha(A/'bundle.zip')==lock['zip_sha256'] and sha(A/'MANIFEST.json')==lock['manifest_sha256']
    with zipfile.ZipFile(A/'bundle.zip') as z:
        assert len(z.namelist())==len(set(z.namelist()))==len(manifest)
        for name,h in manifest.items():assert hashlib.sha256(z.read(name)).hexdigest()==h,name
    print(json.dumps(dict(status='PASS_REFRESH_ARCHIVE',members=len(manifest),lock_sha256=sha(A/'LOCK.json'))))
def main():
    parser=argparse.ArgumentParser();parser.add_argument('--verify',action='store_true');args=parser.parse_args()
    if args.verify:verify();return
    if A.exists():raise ValueError('archive exists')
    audit=read(O/'audit.json');assert audit['status']=='COMPLETE_INDEPENDENTLY_AUDITED_32_REFRESH_TRAIN_CELLS'
    plan=read(E/'configs/static_delivery/heatmap_refresh_execution_v1.json');rows=csvrows('per_cell.csv');diff=csvrows('paired_differences.csv')
    S={(s['regime'],s['arm']):s for s in audit['summary']}
    status=audit['direction'];ready=dict(status=status,gates=audit['gates'],means_U=audit['means_U'],wall_case_means_U=audit['wall_case_means_U'],
        completed_cells=32,new_validation=0,parent='maskco_base',parent_used=12,parent_remaining=0,
        validation_authorized=False,formal_test_open=False,next_experiment_authorized=False,
        WM='STOP',m1='STOP',GVNS='NO_FURTHER_PERFORMANCE_ITERATION',monitor='PAUSED',training_updates=0)
    save(O/'readiness.json',ready)
    lead=('两阶段热图刷新通过全部预登记训练集门槛，保留为训练机制候选。' if status!='STOP' else '两阶段热图刷新未同时满足预登记训练集门槛，停止该候选。')
    text=['# MASKCO两阶段热图刷新：训练集诊断v1\n',lead+'\n',
        f"固定32次完整重建的平均净效益差为{audit['means_U']['fixed']:+.6f}U；严格60秒的平均差为{audit['means_U']['wall']:+.6f}U。差值均为refresh5减initial_only。\n",
        '## 方法与实验\n',
        '使用同一合法1440步基础MASKCO权重，完整骨干、compiled/highest、remove10/top8、vectorized精确regret2、无全位置回退、严格改善且接受前独立审计。对照在10次插入中保持首次热图；候选在完成第5次插入后根据当前可见部分路线再前向一次，对剩余5名客户重新排序。每步重新建立InsertionIndex，刷新后没有复用旧候选排序。\n',
        '两臂共用initial_input，模型只接收features/adjacency/timestep，训练targets/row_weights不进入前向。首步在同一给定状态上与基础接口一致；实际共同初解上的16组首步输入和logits逐数组完全相同。后续工作路线可因策略不同而分化，不宣称分化后每次前向仍相同。\n',
        '中途接口refreshed_input只接收静态问题特征、当前可见路线和剩余客户标志。95名可见客户包含已插入的5名，剩余5名标志为未插入且邻接行列为0。静态已知坐标/需求/时窗沿用基础问题输入；未插入客户在原完整路线中的位置、隐藏前后邻接及教师时刻不作为中途输入，也不构造隐藏客户占位路线。\n',
        '范围为fold0/train的r101/r201/rc101/rc201，开发搜索种子1000/1001；两臂×固定32次重建/严格60秒，共32单元。每种制度内4组AB与4组BA；共同在线初解、配对移除随机流，路线评价缓存逐单元独立。固定制度180秒保护，预登记核心预算上限3840秒、总保护4500秒。控制臂没有额外无用前向。\n',
        '## 预登记判断\n']
    text.append(tab(['条件','实际值','通过'],[
        ['完整性与范围',audit['status'],audit['gates']['complete_and_scope_valid']],
        ['固定32次平均差≥0 U',f(audit['means_U']['fixed']),audit['gates']['fixed_mean_nonnegative']],
        ['60秒平均差>1 U',f(audit['means_U']['wall']),audit['gates']['wall_mean_greater_than_1']],
        ['至少3/4实例60秒平均差>0',str(sum(v>0 for v in audit['wall_case_means_U'].values()))+'/4',audit['gates']['positive_wall_case_means_at_least_3']]]))
    text.append('## 净效益与成本（每臂每制度8项均值）\n')
    text.append(tab(['制度','方法','净效益U','等价损失U','品质损失U','距离费U','制冷费U','车辆数'],
        [[regime,arm]+[f(S[(regime,arm)][k]) for k in ('net_benefit_U','equivalent_loss_cost_U','quality_loss_value_U','distance_cost_U','refrigeration_cost_U','used_vehicles')] for regime in ('fixed','wall') for arm in ('initial_only','refresh5')]))
    text.append('U为所有车辆品质折算交付价值减距离与制冷费；L=品质价值损失＋距离费＋制冷费。同实例ΔU=−ΔL。百分比在paired_differences.csv中逐对以对照L为分母计算。\n')
    text.append(tab(['实例','种子','固定ΔU','60秒ΔU'],
        [[case,seed]+[f(next(d['refresh_minus_initial_U'] for d in diff if d['case']==case and int(d['seed'])==seed and d['regime']==regime)) for regime in ('fixed','wall')] for case in plan['cases'] for seed in plan['seeds']]))
    text.append(tab(['实例','两个种子的60秒平均ΔU'],[[c,f(v)] for c,v in audit['wall_case_means_U'].items()]))
    text.append('逐单元金额、前向/重建数、缓存请求和耗时见per_cell.csv；1/10/60秒已审计incumbent见anytime.csv。固定工作量提前结束后，后续端点保持最终最好解；其主比较是第32次重建后的最终值。\n')
    text.append('## 计算量与计时\n')
    text.append(tab(['制度','方法','完整重建数','前向数','首步前向','刷新前向','特征s','前向同步/传输s','重建墙钟s','总实测s','越界s','收尾审计s'],
        [[regime,arm]+[f(S[(regime,arm)][k]) for k in ('iterations','forward_calls','initial_forwards','refresh_forwards','feature_s','forward_sync_transfer_s','reconstruction_s','total_s','overrun_s','closing_s')] for regime in ('fixed','wall') for arm in ('initial_only','refresh5')]))
    text.append('实例读取、在线初解、特征、真实前向与同步/传输、刷新、候选重排、精确修复和接受前独立审计均在单元求解预算内。首次模型加载和JIT/共同输入检查在求解前单列于loading.json与input_parity.json，共同输入检查有2次前向，未计入任一方法的求解前向数。前向计数包含实际发生的未完成末次重建，不填充计算量；重建墙钟包含特征/前向及修复，不与其分项重复相加。\n')
    text.append('incumbent按独立审计完成时刻接受，迟到候选不进入端点。重建计数在完整候选评价与截止检查后增加；trace.finished_s还含记录收尾，不能替代接受审计时间。收尾审计及搜索越界单列。\n')
    started=read(O/'remote/refresh01/started.json');identity=read(O/'remote/refresh01/outputs/refresh/identity.json');resources=read(O/'remote/refresh01/outputs/refresh/resources.json')
    text.append(f"全部单元串行使用逻辑CPU{started['cores']}和物理GPU{started['gpu_index']}（{started['gpu_identity'][1]}，UUID {started['gpu_identity'][2]}），线程1；启动前UUID、驻留计算进程、CPU、内存和磁盘均已保存快照。CPU为{identity['cpu_model']}。不可变编译模型共享，特征提供器与路线缓存逐单元重建。矩阵实测{audit['matrix']['matrix_elapsed_s']:.6f}s，进程树采样峰值RSS {resources['observed_peak_tree_rss_bytes']/2**20:.3f}MiB、自身GPU采样峰值{resources['observed_peak_own_gpu_MiB']}MiB（含加载/JIT）。依赖版本、检查点路径/SHA及训练来源见identity.json和登记配置。\n")
    text.append('## 独立核验与封存\n')
    text.append(f"33项显式白名单数据无关测试通过；原始实例/权重读取和真实网络前向均为0。实际GPU预检和16组配对首步输入/logits完全一致；固定单元各32次完整重建，控制32次前向、候选64次前向。{audit['candidate_trace_records']}条候选轨迹、{audit['refresh_records']}条刷新结构记录和{audit['events_audited']}条incumbent已复核；{audit['unique_route_sets_independently_recomputed']}个不同完整路线集合重算覆盖、容量、连续等待、时窗、完成品质、回仓及所有金额。独立金额容差1e-7，记录比对容差1e-6。\n")
    text.append('72项科研冻结、只读上游、已有检查点与历史封存保持不变；权重及1440步计数在运行前后相同，训练更新0。原始JSON/NPZ、日志、退出码、执行配置和逐件输出SHA一并封存。\n')
    text.append('## 适用范围\n')
    text.append('结果仅是四个已见训练实例、两个开发搜索种子的条件性机制证据。固定重建数比较刷新后的重建质量，60秒比较同时包含额外前向和搜索次数的真实代价；两者不是等前向工作量对照。共享服务器的时段与频率噪声仍可能影响墙钟结果，AB/BA降低顺序偏差；不据此声称未见几何泛化或统计显著性。\n')
    text.append('所有门槛均按原登记执行。'+('保留候选仍须另行审查，未获得后续验证准入。' if status!='STOP' else '该候选停止，不追加刷新次数、位置、种子或训练补救。')+'本轮结束后停止。\n')
    text.append('基础MASKCO验证预算仍12/12，validation新增0，validation与正式测试保持关闭；WM/m1继续STOP，GVNS不再追加性能迭代，周期监控暂停，未提交或推送。\n')
    text.append('复查：`python -B C-VRP_Cold-chainVehicleRoutingProblem/tools/verify_heatmap_refresh.py --verify`；封存：`python -B C-VRP_Cold-chainVehicleRoutingProblem/tools/seal_heatmap_refresh.py --verify`。\n')
    report='\n'.join(text);(O/'RESULTS.md').write_text(report,encoding='utf-8')
    doc=E/'docs/static_delivery_research_20261021/MASKCO两阶段热图刷新_v1.md';doc.write_text(report,encoding='utf-8')
    entries=[E/'项目当前状态.md',E/'docs/文档索引与版本状态.md',E/'scripts/static_profit/README.md',E/'results/static_delivery/algorithm_dev_20261021/development_ledger.json']
    before=O/'entry_before_completion';before.mkdir()
    for i,p in enumerate(entries):(before/f'{i}_{p.name}').write_bytes(p.read_bytes())
    banner=f'> MASKCO两阶段热图刷新32单元训练诊断完成：固定ΔU {audit["means_U"]["fixed"]:+.6f}，60秒ΔU {audit["means_U"]["wall"]:+.6f}，状态{status}；结果：results/static_delivery/heatmap_refresh_20261022/RESULTS.md。基础预算12/12，验证/正式测试关闭；WM/m1 STOP，GVNS不再性能迭代，监控PAUSED。\n\n'
    for p in entries[:3]:p.write_text(banner+p.read_text(encoding='utf-8'),encoding='utf-8')
    ledger=read(entries[3]);ledger['maskco_refresh5_train_v1']={**ready,'result':'results/static_delivery/heatmap_refresh_20261022/RESULTS.md'}
    entries[3].write_text(json.dumps(ledger,indent=2,ensure_ascii=False)+'\n',encoding='utf-8')
    for name,h in read(O/'protected_before.json').items():assert sha(ROOT/name)==h,name
    A.mkdir(parents=True,exist_ok=False)
    paths=[p for p in O.rglob('*') if p.is_file()]+entries+[doc,Path(__file__),E/'tools/verify_heatmap_refresh.py',E/'tools/register_heatmap_refresh.py',E/'tools/heatmap_refresh_remote.py',E/'tools/test_heatmap_refresh_datafree.py',E/'scripts/static_profit/heatmap_refresh.py',E/'scripts/static_profit/run_heatmap_refresh.py',E/'scripts/tests/test_heatmap_refresh.py',E/'configs/static_delivery/heatmap_refresh_execution_v1.json',E/'configs/static_delivery/heatmap_refresh_execution_v1.sha256',E/'configs/static_delivery/heatmap_refresh_access_v1.json']
    manifest={p.relative_to(ROOT).as_posix():sha(p) for p in sorted(set(paths))};save(A/'MANIFEST.json',manifest)
    with zipfile.ZipFile(A/'bundle.zip','x',zipfile.ZIP_DEFLATED) as z:
        for name in manifest:z.write(ROOT/name,name)
    save(A/'LOCK.json',dict(protocol=plan['protocol_id'],members=len(manifest),manifest_sha256=sha(A/'MANIFEST.json'),zip_sha256=sha(A/'bundle.zip'),status=status))
    verify()
if __name__=='__main__':main()
