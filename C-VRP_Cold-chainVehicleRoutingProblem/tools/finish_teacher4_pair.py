"""Append the one-shot paired teacher study and verify its immutable archive."""
import argparse
import csv
import hashlib
import json
from pathlib import Path
import statistics
import zipfile
from teacher4_pair_study import E,ROOT,O,PLAN,L,TRAIN,FOUR,read,save,sha,CASES
A=E/'results/static_delivery/algorithm_mechanism_archives/maskco_teacher4_pair_v1'

def rows(name):
    with (O/name).open(encoding='utf-8-sig') as f:return list(csv.DictReader(f))
def f(x):return f'{float(x):.6f}'
def table(h,r):return '\n'.join(['|'+'|'.join(h)+'|','|'+'|'.join(['---']*len(h))+'|']+['|'+'|'.join(map(str,x))+'|' for x in r])+'\n'

def verify():
    lock=read(A/'LOCK.json');m=read(A/'MANIFEST.json')
    assert sha(A/'bundle.zip')==lock['zip_sha256'] and sha(A/'MANIFEST.json')==lock['manifest_sha256']
    with zipfile.ZipFile(A/'bundle.zip') as z:
        assert len(z.namelist())==len(set(z.namelist()))==len(m)
        for n,h in m.items():assert hashlib.sha256(z.read(n)).hexdigest()==h,n
    print(json.dumps(dict(status='PASS_TEACHER4_PAIR_ARCHIVE',members=len(m),lock_sha256=sha(A/'LOCK.json'))))

def main():
    p=argparse.ArgumentParser();p.add_argument('--verify',action='store_true');args=p.parse_args()
    if args.verify:verify();return
    if A.exists():raise ValueError('paired teacher archive already exists')
    audit=read(O/'audit.json');plan=read(PLAN);complete=audit.get('completion')
    done=audit['status']=='COMPLETE_INDEPENDENTLY_AUDITED_TEACHER4_PAIR'
    status=audit['direction'] if done else 'INCOMPLETE_STOP_NO_RETRY'
    text=['# MASKCO四教师配对训练v1\n']
    if done:
        lead='四标签替换通过预登记训练集门槛，保留训练机制候选。' if status!='STOP' else '四标签替换未通过预登记训练集门槛，停止该四标签替换方案。'
        text += [lead+'\n',f'60秒配对平均ΔU＝{audit["mean_delta_U"]:+.6f} U（候选减对照）；{sum(v>0 for v in audit["case_mean_delta_U"].values())}/4实例均值为正。真实净效益决定结果，CE和召回不用于选优。\n']
    else:text += ['本轮主运行未完成，保留所有原始输出与退出码，未自动重试。缺失单元不填0，不据部分结果判定候选有效。\n',json.dumps(audit,ensure_ascii=False,indent=2)+'\n']
    text += ['## 固定因素与访问\n',
        '两臂均为完整骨干maskco_base/maskco_256，seed1000从头初始化、1440步、mask20、均匀客户行交叉熵、AdamW学习率1e-4/weight_decay1e-4/global_norm_clip1，default训练精度、highest推理精度，只保存最终1440步检查点。两个初始参数身份相同，控制与候选共用实际样本索引和遮蔽流，没有额外优化器验证更新。\n',
        '228条教师记录直接按对象字段比较，仅索引2/74/140/188改变，任务/条件身份不变，其余224条完全相同。替换来源固定为m1原ALNS seed1000的严格60秒路线，标签平均净效益改善306.768181 U；原1440步中的曝光次数6/7/6/7。未按多个方法、种子或新搜索重选标签。没有新增逐行哈希。\n',
        '训练阶段明确允许fold0的38个train实例及228条六条件教师，operations仅train。两臂训练完毕后退出该范围，释放完整训练批次/任务，再启用仅r101/r201/rc101/rc201的initialize/warmup/infer/search权限。新检查点的38例同折训练来源只授予元数据核对，不扩大后续原实例读取范围。其他角色实例未读取。\n',
        '共同诊断来自上轮已封存的64份输入与旧升级教师标签，包含四例×8组×嵌套mask20/mask10；两份检查点直接使用同一组不可变输入和标签，共128次前向。候选不另换教师输入或标签。网络输入只含features/adjacency/timestep。\n']
    if done:
        text.append('## 门槛与净效益\n')
        text.append(table(['门槛','实际','通过'],[
            ['完整性与独立核验',audit['status'],True],['60秒平均ΔU>1 U',f(audit['mean_delta_U']),audit['gates']['mean_greater_than_1']],
            ['至少3/4实例均值为正',str(sum(v>0 for v in audit['case_mean_delta_U'].values()))+'/4',audit['gates']['positive_cases_at_least_3']]]))
        diff=rows('paired_differences.csv')
        text.append(table(['实例','种子1000 ΔU','种子1001 ΔU','实例均值 ΔU'],
            [[case]+[f(next(r['net_benefit_U'] for r in diff if r['case']==case and int(r['seed'])==seed)) for seed in (1000,1001)]+[f(audit['case_mean_delta_U'][case])] for case in CASES]))
        cols=('net_benefit_U','equivalent_loss_cost_U','quality_loss_value_U','distance_cost_U','refrigeration_cost_U','used_vehicles')
        text.append(table(['模型','净效益U','等价损失U','品质损失U','距离费U','制冷费U','车辆数'],[[r['arm']]+[f(r[k]) for k in cols] for r in audit['summary']]))
        text += ['逐实例/种子的完整成本与车辆数见per_cell.csv，候选减对照的分量差与等价损失百分比见paired_differences.csv；百分比以对照等价损失为分母。1/10/60秒已审计incumbent见anytime.csv。U与L之差为同实例固定名义总价值，品质损失是价值损失，不解释为实物损耗。\n',
                 '## 共同输入诊断\n']
        text.append(table(['模型','mask','类别','平均CE','总损失贡献','召回@2 %','召回@8 %'],
            [[r['arm'],r['mask'],r['group'],f(r['mean_ce']),f(r['loss_contribution']),f(100*r['recall_at2']),f(100*r['recall_at8'])] for r in audit['signal']]))
        text += ['诊断以同一旧教师邻接为标签，因此是对固定监督目标的可比度量。候选训练标签已经改变，旧标签CE变化不能直接解释为真实目标好坏，也不用于检查点选择。详细128项总损失与前向耗时见diagnostic_forwards.csv，各类行贡献见diagnostic_groups.csv。\n',
                 '## 时间与工作量\n']
        text.append(table(['模型','训练步数','训练总实测s','额外优化器更新'],[[r['arm'],r['steps'],f(r['elapsed_s']),r['extra_optimizer_updates']] for r in complete['training']]))
        paired=read(L/'outputs/pair/paired_data.json');loading=read(L/'outputs/pair/loading.json')
        text.append(f'两臂数据预处理及训练数据预热{paired["preprocessing_and_training_data_warmup_s"]:.6f}秒，实际配对批次比较{paired["batch_comparison"]}。数据准备单列并计入5400秒总保护；每臂模型初始化、训练/JIT与最终检查点保存实测均≤1800秒。模型重新加载/JIT与搜索预热单列loading.json；128次共同诊断之外，搜索预热实际前向2次。两臂在同一进程按control/candidate顺序训练，后臂可复用编译/自动调优缓存；训练总耗时仅作资源记录，不据此比较训练效率。\n')
        diag=rows('diagnostic_forwards.csv')
        text.append(table(['模型','检查点加载s','首次诊断前向含JIT s','64次诊断前向合计s'],
            [[arm,f(loading['models'][arm]['load_s']),f(loading['models'][arm]['first_diagnostic_forward_includes_JIT_s']),
              f(sum(float(r['forward_s']) for r in diag if r['arm']==arm))] for arm in ('control','candidate')]))
        text.append(f'额外搜索预热共{loading["search_warmup_s"]:.6f}秒（2次前向，使用允许的r101）。两臂诊断的总客户CE按mask20/mask10分别列于diagnostic_forwards.csv；它们共享完全相同的原标签，未比较不同教师下的CE。\n')
        text.append(table(['模型','完整重建数','前向数','接受数','候选精确位置数','路线请求','缓存miss','特征s','前向同步/传输s','初始化s','总实测s','越界s','收尾审计s'],
            [[r['arm']]+[f(r[k]) for k in ('iterations','forward_calls','accepted','exact_positions','route_requests','cache_misses','feature_s','forward_s','initialization_s','total_s','overrun_s','closing_s')] for r in audit['summary']]))
        text += ['搜索使用既有基础控制路径initial_only，没有热图刷新；remove10/top8/vectorized精确遗憾修复、无全位置回退、只接受完成独立审计的严格改善。每次求解从新任务和独立路线缓存开始，共同在线初解与配对移除随机流已核对；AB/BA各4对。实例加载、初解、特征、传输、修复、候选重排和接受前审计均计入严格60秒，GPU开始前同步。收尾审计和越界耗时单列，任何迟到候选不进入端点。\n']
        started=read(L/'started.json');res=read(L/'outputs/pair/resources.json')
        hardware=read(L/'hardware.json')
        solve_total=sum(float(r['total_s']) for r in rows('per_cell.csv'))
        text.append(f'全程同一逻辑CPU{started["core"]}（{hardware["cpu_model"]}）与物理5090卡{started["gpu"]}，UUID {started["gpu_uuid"]}，线程1，串行独立tmux。启动前进程身份已核对，gnome-remote-desktop-daemon为系统远程桌面服务，未计作研究任务；其他GPU上的研究任务未干扰。16次求解本体含收尾合计{solve_total:.6f}秒；搜索阶段实测{complete["search_wall_s"]:.6f}秒，其余{complete["search_wall_s"]-solve_total:.6f}秒为逐单元JSON/NPZ保存与检查点收尾核对等阶段开销，未混入60秒incumbent。总worker实测{complete["total_worker_s"]:.6f}秒；采样进程树峰值RSS {res["observed_peak_tree_rss_bytes"]/2**20:.3f}MiB，自身GPU峰值{res["observed_peak_own_gpu_MiB"]}MiB。驱动与软件版本见hardware.json和completion.json。\n')
        text += ['## 核验与身份\n',
            f'6项新增显式数据无关测试通过，真实数据/训练调用0。实际payload逐件SHA与真实worker导入预检通过。{audit["events_audited"]}条有效incumbent、{audit["candidate_traces"]}条候选轨迹已复核，{audit["unique_route_sets"]}个不同完整路线集合独立重算覆盖、容量、连续等待、时窗、品质、回仓和各金额；独立金额容差1e-7、原记录比对1e-6。128份logits对共同标签的行CE与召回离线重算通过。\n',
            'checkpoint_identity在completion.json中记录两份最终1440步元数据及weights/optimizer的SHA；新权重和优化器保留远端独立目录，已在保存、推理加载和结束时核验。其余JSON、NPZ与日志已下载并逐件校验，远端权重保留清单见download.json。没有重复执行全历史、72冻结项或全部上游的全量审查。\n']
    text += ['## 局限与结论范围\n',
        '只有单一初始化seed1000、四份标签、四个已见训练实例和两个开发搜索种子。1440/228＝6.315789次等效遍历，四条标签仅曝光6/7/6/7次；结果只检验这一局部标签替换，不将负结果推广为整体教师升级无效。CE和邻接召回不是业务目标或插入位置召回，未见几何泛化和统计显著性均未建立。系统桌面常驻服务及共享服务器时段会产生计时噪声，AB/BA降低顺序影响。\n',
        ('通过后仅保留训练机制候选，不自动进入验证。\n' if done and status!='STOP' else '本方案停止，不追加标签、种子、长度、损失改动或重试。\n'),
        '基础验证预算仍12/12，新增validation0；validation、outer-test、正式101—110种子关闭。热图刷新/WM/m1保持STOP，GVNS保留工程候选且不追加迭代。完成后停止，周期监控未恢复，未提交或推送。\n',
        '复查命令：`python -B C-VRP_Cold-chainVehicleRoutingProblem/tools/verify_teacher4_pair.py --verify`；封存检查：`python -B C-VRP_Cold-chainVehicleRoutingProblem/tools/finish_teacher4_pair.py --verify`。\n']
    report='\n'.join(text);(O/'RESULTS.md').write_text(report,encoding='utf-8')
    doc=E/'docs/static_delivery_research_20261021/MASKCO四教师配对训练_v1.md';doc.write_text(report,encoding='utf-8')
    save(O/'readiness.json',dict(status=status,gates=audit.get('gates'),mean_delta_U=audit.get('mean_delta_U'),new_validation=0,parent_used=12,
        validation_open=False,formal_test_open=False,next_execution_authorized=False,WM='STOP',m1='STOP',refresh5='STOP',GVNS='ENGINEERING_CANDIDATE_NO_PERFORMANCE_ITERATION',monitor='PAUSED'))
    state=O/'execution_state.json';(O/'execution_state_at_start.json').write_bytes(state.read_bytes())
    terminal={**read(state),'status':'COMPLETED_'+status,'exit_code':int((L/'run.exit').read_text()),'result':'results/static_delivery/teacher4_pair_20261022/RESULTS.md'}
    state.write_text(json.dumps(terminal,indent=2,ensure_ascii=False)+'\n',encoding='utf-8')
    entries=[E/'项目当前状态.md',E/'docs/文档索引与版本状态.md',E/'scripts/static_profit/README.md',E/'results/static_delivery/algorithm_dev_20261021/development_ledger.json']
    before=O/'entry_before_completion';before.mkdir()
    for i,p in enumerate(entries):(before/f'{i}_{p.name}').write_bytes(p.read_bytes())
    banner='> MASKCO四教师配对训练v1完成状态：'+status+('；60秒平均ΔU '+f(audit['mean_delta_U']) if done else '；结果未完整')+'。结果：results/static_delivery/teacher4_pair_20261022/RESULTS.md。基础验证12/12、验证与正式测试关闭，完成后停止；监控暂停。\n\n'
    for p in entries[:3]:p.write_text(banner+p.read_text(encoding='utf-8'),encoding='utf-8')
    ledger=read(entries[3]);ledger['maskco_teacher4_pair_v1']=dict(status=status,result='results/static_delivery/teacher4_pair_20261022/RESULTS.md',
        new_validation=0,parent='maskco_base',parent_used=12,planned_optimizer_updates=2880,planned_search_cells=16,next_execution_authorized=False)
    entries[3].write_text(json.dumps(ledger,indent=2,ensure_ascii=False)+'\n',encoding='utf-8')
    paths=[p for p in O.rglob('*') if p.is_file()]+entries+[doc,PLAN,PLAN.with_suffix('.sha256'),TRAIN,FOUR,Path(__file__),
        E/'tools/teacher4_pair_study.py',E/'tools/verify_teacher4_pair.py',E/'scripts/tests/test_teacher4_pair.py']
    paths += [E/'scripts/static_profit'/n for n in plan['source_sha256']]
    A.mkdir(parents=True,exist_ok=False);manifest={p.relative_to(ROOT).as_posix():sha(p) for p in sorted(set(paths))};save(A/'MANIFEST.json',manifest)
    with zipfile.ZipFile(A/'bundle.zip','x',zipfile.ZIP_DEFLATED) as z:
        for n in manifest:z.write(ROOT/n,n)
    save(A/'LOCK.json',dict(protocol=plan['protocol'],status=status,members=len(manifest),manifest_sha256=sha(A/'MANIFEST.json'),zip_sha256=sha(A/'bundle.zip')))
    verify()
if __name__=='__main__':main()
