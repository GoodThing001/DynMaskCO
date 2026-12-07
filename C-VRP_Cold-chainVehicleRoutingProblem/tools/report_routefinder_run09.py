"""GPU1 RF paired decision with no validation or automatic continuation."""
import copy
import datetime as dt
import json
from pathlib import Path
import statistics as st
import shlex
from report_comparison_run08 import paired_data

ROOT=Path(__file__).resolve().parents[2]
BASE=ROOT/'CC_Compare/results/ten_methods_20261021'
RUN=BASE/'run09_rf_gpu1_paired'


def read(p):return json.loads(p.read_text(encoding='utf-8-sig'))
def dump(p,d):p.write_text(json.dumps(d,ensure_ascii=False,indent=2,allow_nan=False)+'\n',encoding='utf-8')
def fmt(v):return '未完成' if v is None else f'{v:.6f}' if isinstance(v,float) else str(v)


def proposed_matrix(released):
    matrix=read(BASE/'run08_rf_paired_diagnostic/proposed_development_matrix.json')
    ledger=read(ROOT/'CC_Compare/configs/validation_budget_global_v2.json')
    matrix['based_on']='run08 proposed matrix; refreshed ledger snapshot only, no reservations'
    matrix['ledger_snapshot_time']=ledger.get('updated_at')
    matrix['ledger_modified']=False
    if released:
        matrix['methods'].append('RouteFinder')
        for seed in matrix['seeds']:
            row=copy.deepcopy(next(x for x in matrix['configurations'] if x['method']=='POMO' and x['seed']==seed))
            row.update(method='RouteFinder',checkpoint_rule='future accepted B cursor11400 only; not yet trained')
            matrix['configurations'].append(row)
    matrix['counts']=[]
    for method in matrix['methods']:
        b=ledger['buckets'].get(method+'|0',dict(legacy_floor=0,legacy={},reservations={}))
        used=max(b['legacy_floor'],len(b['legacy']))+len(set(b['reservations'])-set(b['legacy']))
        matrix['counts'].append(dict(method=method,current_used=used,cap=12,proposed_maximum_new_configurations=3,
            conservative_used_after=used+3,within_cap=used+3<=12))
    matrix['solve_units']=len(matrix['methods'])*12
    matrix['online_cpu_seconds']=matrix['solve_units']*60
    matrix['resource_plan']['sequential_online_s']=matrix['online_cpu_seconds']
    matrix['resource_plan']['proposed_sequential_batch_limit_s']=9000 if released else 7200
    dump(RUN/'proposed_development_matrix.json',matrix)
    return matrix


def main():
    summary=read(RUN/'summary.json');paired=paired_data(summary)
    full=all(summary['branches'][b].get('records',{}).get('complete.json',{}).get('cursor')==5244 for b in ['A','B'])
    outcome='放行' if full and paired['release'] else '未通过' if full else '资源/运行未完成'
    timings=[];effective_identities={};versions=read(RUN/'source_versions.json');orders={}
    external=read(RUN/'external_timings.json') if (RUN/'external_timings.json').exists() else {}
    terminal=read(RUN/'terminal_sessions.json')
    preregistration=read(RUN/'preregistration.json')
    adaptation_phase_s=(dt.datetime.fromisoformat(terminal['adaptation_accepted_utc'])-dt.datetime.fromisoformat(preregistration['origin_utc'])).total_seconds()
    for b in ['A','B']:
        history=RUN/'remote/outputs'/b/'training.jsonl'
        rows=[json.loads(line) for line in history.read_text(encoding='utf-8').splitlines()] if history.exists() else []
        orders[b]=[(r['update'],r['case']['case'],json.dumps(r['case']['condition'],sort_keys=True)) for r in rows]
        records=summary['branches'][b].get('records',{});account=records.get('resource_accounting.json',{})
        identity=records.get('identity.json')
        if identity:
            effective=dict(identity,inherited_CPU_metadata={k:identity.get(k) for k in ['cpu_gradient_only','torch','python','dependencies','actual_dependencies']},
                backend='cuda',cpu_gradient_only=False,torch=versions['versions']['torch'],python=versions['python'],
                actual_dependencies=versions['versions'],source_versions=versions['source_versions'],
                CPU_to_CUDA_warm_start_both=True,CPU_GPU_bitwise_equivalence_claimed=False)
            effective_identities[b]=effective
        ds=[r['diagnostic']['cuda_accounting'] for r in rows]
        timing=dict(branch=b,cursor=account.get('cursor',4685),new_updates=len(rows),elapsed_s=account.get('elapsed_s'),
            process_wall_s=external.get(b,{}).get('elapsed_s'),
            mean_synchronized_update_s=st.fmean(d['synchronized_update_s'] for d in ds) if ds else None,
            median_synchronized_update_s=st.median(d['synchronized_update_s'] for d in ds) if ds else None,
            mean_route_cpu_s=st.fmean(d['route_cpu_s'] for d in ds) if ds else None,
            mean_strict_evaluate_cpu_s=st.fmean(d['strict_evaluate_cpu_s'] for d in ds) if ds else None,
            mean_optimizer_step_s=st.fmean(d['optimizer_step_s'] for d in ds) if ds else None,
            peak_allocated_bytes=max((d['peak_allocated_bytes'] for d in ds),default=None),
            actual_cuda_updates=all(d['all_trainable_parameters_cuda'] and d['all_present_gradients_cuda'] and d['adam_moments_cuda'] for d in ds) if ds else None,
            restore_passed=records.get('next_update_resume.json',{}).get('passed'),
            epoch22=records.get('epoch22_review.json'),epoch23=records.get('epoch23_review.json'))
        timings.append(timing)
    adaptation=summary.get('cuda_adaptation',read(RUN/'remote/adaptation_r2/acceptance.json'))
    adaptation_row=read(RUN/'remote/adaptation_r2/real_cuda_update.json')
    mapping=read(RUN/'gpu_device_mapping.json')
    if full:
        if orders['A']!=orders['B'] or [x[0] for x in orders['A']]!=list(range(4686,5245)):
            raise ValueError('New paired task sequence differs from the registered559 updates')
        paired['same_case_condition_order']=True
    dump(RUN/'effective_training_identities.json',effective_identities)
    loads=[]
    for line in (RUN/'gpu_load.jsonl').read_text(encoding='utf-8').splitlines():
        sample=json.loads(line);parts=[x.strip() for x in sample['gpu'].strip().split(',')]
        if len(parts)==5:loads.append(dict(used_MiB=int(parts[2].split()[0]),free_MiB=int(parts[3].split()[0]),utilization=int(parts[4].split()[0])))
    load_stats=dict(samples=len(loads),minimum_free_MiB=min((x['free_MiB'] for x in loads),default=None),
        mean_shared_utilization=st.fmean(x['utilization'] for x in loads) if loads else None,
        maximum_shared_utilization=max((x['utilization'] for x in loads),default=None))
    paired['cost_decomposition_max_abs_residual_U']=max((abs(x['profit_U']+x['quality_loss_U']+x['distance_cost_U']+x['cooling_U']) for x in paired['differences']),default=None)
    if paired['cost_decomposition_max_abs_residual_U'] is not None and paired['cost_decomposition_max_abs_residual_U']>1e-7:raise ValueError('Paired business decomposition differs')
    panel_routes={}
    for b in ['A','B']:
        for when in ['before','after']:
            p=RUN/'remote/outputs'/b/('panel_'+when+'.json')
            if p.exists():
                panel_routes[b,when]={(r['item']['case'],json.dumps(r['item']['condition'],sort_keys=True),r['seed'],i):
                    tuple(sorted(tuple(route) for route in solution)) for r in read(p)['records'] for i,solution in enumerate(r['routes'])}
    paired['route_changes']=[]
    for name,left,right in [('Bstart_minus_Astart',('B','before'),('A','before')),('Aend_minus_Astart',('A','after'),('A','before')),('Bend_minus_Bstart',('B','after'),('B','before')),('Bend_minus_Aend',('B','after'),('A','after'))]:
        if left in panel_routes and right in panel_routes:
            a,b=panel_routes[left],panel_routes[right]
            if a.keys()!=b.keys():raise ValueError('Matched train panel route keys differ')
            paired['route_changes'].append(dict(comparison=name,changed=sum(a[k]!=b[k] for k in a),total=len(a),vehicle_order_ignored=True,directed_customer_order_preserved=True))
    paired.update(outcome=outcome,complete_both=full)
    dump(RUN/'paired_results.json',paired)
    method_doc=read(ROOT/'CC_Compare/configs/methods.json')
    rf=next(m for m in method_doc['methods'] if m['method']=='RouteFinder')
    previous=copy.deepcopy(rf)
    if rf.get('current_evidence')!='CC_Compare/results/ten_methods_20261021/run09_rf_gpu1_paired/RESULTS.md':
        rf.setdefault('history',[]).append(dict(study='snapshot_before_run09_gpu_result',record=previous))
    branches=[]
    for b in ['A','B']:
        v=summary['branches'][b]
        cp=next((x for x in v.get('checkpoints',[]) if Path(x['path']).name=='epoch23.pt'),None)
        cp=cp or max(v.get('checkpoints',[]),key=lambda x:x['cursor'],default=None)
        branches.append(dict(branch=b,recipe='encoding_unit_rms' if b=='A' else 'encoding_unit_rms_plus_legal_logit_rms',
            backend='cuda',physical_gpu_index=1,CPU_to_CUDA_warm_start=True,CPU_parent_updates=4685,
            gpu_recipe_updates=v['new_updates'],checkpoint=cp))
    chosen=next((b for b in branches if b['branch']=='B' and b['checkpoint']),None)
    chosen=chosen or next((b for b in branches if b['checkpoint']),None)
    rf.update(status='gpu_paired_diagnostic_released_next_phase_not_started' if outcome=='放行' else 'gpu_paired_diagnostic_gate_failed' if outcome=='未通过' else 'gpu_paired_diagnostic_NOT_COMPLETE',
        current_evidence='CC_Compare/results/ten_methods_20261021/run09_rf_gpu1_paired/RESULTS.md',
        current_result='CC_Compare/results/ten_methods_20261021/run09_rf_gpu1_paired/RESULTS.md',
        current_branches=branches,development_baseline_usable=False,formal_comparison_qualified=False,
        training_status='GPU warm-start paired train diagnostic; no qualified epoch50 or new validation',
        runtime_implementation='C-VRP_Cold-chainVehicleRoutingProblem/tools/routefinder_cuda_run09.py',
        parent_recipe_updates=4685,validation_cases=0,validation_seed=None,validation_backend=None,
        train_diagnostic_backend='cuda:0 on physical GPU1',
        effective_training_identity='CC_Compare/results/ten_methods_20261021/run09_rf_gpu1_paired/effective_training_identities.json')
    if chosen:
        cp=chosen['checkpoint'];rf.update(trained_checkpoint=str((RUN/'remote/outputs'/chosen['branch']/Path(cp['path']).name).relative_to(ROOT)).replace('\\','/'),
            trained_checkpoint_sha256=cp['sha256'],actual_cursor=cp['cursor'],training_updates=chosen['gpu_recipe_updates'],
            training_epochs=None,training_epochs_this_recipe=chosen['gpu_recipe_updates']/228)
    method_doc['latest_development_study']=rf['current_evidence'];method_doc['RouteFinder_next_stage_released']=outcome=='放行'
    method_doc['execution_instruction']='CC_Compare/results/ten_methods_20261021/run09_rf_gpu1_paired/AUTHORIZATION.md'
    dump(ROOT/'CC_Compare/configs/methods.json',method_doc)
    matrix=proposed_matrix(outcome=='放行')
    dump(RUN/'method_status.json',dict(methods=[{k:m.get(k) for k in ['method','status','development_baseline_usable','trained_checkpoint','training_updates','training_status','current_result','formal_comparison_qualified']} for m in method_doc['methods']],formal_test_enabled=False))
    data=dict(summary=summary,paired=paired,timings=timings,adaptation=adaptation,mapping=mapping,
        outcome=outcome,new_validation=0,formal_test_enabled=False,source='source/routefinder_cuda_run09_r2.py',effective_training_identities=effective_identities,shared_gpu_load=load_stats,matrix=matrix,adaptation_phase_wall_s=adaptation_phase_s)
    dump(RUN/'delivery_data.json',data)
    lines=['# GPU1 RouteFinder A/B配对诊断','',f'结论：**{outcome}**。'+('支持RF进入下一阶段，后续长训与开发验证尚未启动。' if outcome=='放行' else '以现有六项合格开发基准收口，不追加原样长训。' if outcome=='未通过' else '配对证据未完整，不放行长训；未完成不作为算法收益负结果。'),'',
        '两支均由同一CPU检查点cursor4685迁移到GPU warm-start，保留模型、Adam超参数与原11400任务顺序。两支CUDA种子1000，四起点、强制首动作排除、六条件和业务目标不变。A保留encoding_unit_rms；B仅增加合法输出logits中心化及除以中心化RMS加1e-8。GPU内部恢复要求精确，CPU/GPU不作位级一致声明。','',
        '## 设备与CUDA实证','',
        f'服务器172.18.138.236，物理GPU1：RTX5090，UUID `{mapping["physical_gpu1_uuid"]}`；CUDA_VISIBLE_DEVICES=1，程序内cuda:0。共享CPU5单线程、共享GPU，不要求独占，不停止其他作业。实际CUDA环境独立venv，只读复用Torch2.9.1+cu130及RF依赖。原CPU环境未修改。',
        '',f'真实原100客户任务：{adaptation["original100_client_task"]}。同步完整更新{adaptation["cuda_accounting"]["synchronized_update_s"]:.6f}秒，Adam step {adaptation["cuda_accounting"]["optimizer_step_s"]:.6f}秒；优势绝对均值{adaptation_row["diagnostic"]["advantage_abs_mean"]:.6f}，裁剪前策略梯度{adaptation_row["diagnostic"]["policy_grad_norm_before_clipping_and_weight_decay"]:.6f}，参数、已有梯度、Adam矩均确认在CUDA。探测后模型/Adam/CPU及CUDA RNG恢复通过，1次探测更新丢弃，不计正式cursor。',
        f'本任务{adaptation["mask_bits_matched"]}个GPU掩码位与原CPU严格掩码一致；复用原float64 GPU批量掩码，未重复历史全量掩码审计。实际选中前缀及完整方案仍由原严格评价器检查。实测Torch allocator峰值{adaptation["allocated_bytes"]/2**20:.2f} MiB、reserved {adaptation["reserved_bytes"]/2**20:.2f} MiB；正式准入按两倍实测reserved加512 MiB且至少1 GiB登记。','',
        f'适配上限20分钟，自预登记起至CUDA验收文件实际完成{adaptation_phase_s:.3f}秒；其中真实更新与恢复验收内部计时{adaptation["elapsed_s"]:.3f}秒，其余包含准备、导入和接口修复。A/B各最多7200秒，总截止2026-10-23T11:54:34Z，等待计入总上限。共享负载时序见gpu_load.jsonl。原run08资源不足未启动的记录保持不变。','',
        f'共享负载采样{load_stats["samples"]}次，约每30秒记录；最小空闲显存{load_stats["minimum_free_MiB"]} MiB，GPU总利用率快照均值{fmt(load_stats["mean_shared_utilization"])}%、最大{load_stats["maximum_shared_utilization"]}%。这些是整卡共享负载，不能归为本RF任务独占利用率。','',
        '## 实际训练与恢复','',
        '|分支|实际cursor|GPU正式新增|进程总秒数|同步更新均值秒|CPU route均值秒|严格整解评价均值秒|Adam step均值秒|恢复|','|---|---:|---:|---:|---:|---:|---:|---:|---|']
    for t in timings:lines.append('|'+ '|'.join(fmt(t[k]) for k in ['branch','cursor','new_updates','process_wall_s','mean_synchronized_update_s','mean_route_cpu_s','mean_strict_evaluate_cpu_s','mean_optimizer_step_s','restore_passed'])+'|')
    lines+=['','进程总时间按启动UTC至退出记录文件时间，包含导入、恢复、面板、训练与保存；内部训练循环elapsed另存delivery_data.json。CPU route计时包括缓存命中和prefix/dynamics调用；严格整解评价可能包含route调用，两者不能相加为独立CPU占比。同步总时间包含GPU执行、host调度与等待，不能把其剩余项全部称为GPU kernel时间。同步更新时间采用CUDA完成后读时，不把异步提交当完成。',
        'CPU严格评价与route计时均远小于同步更新总时间；主要剩余开销位于四起点逐动作rollout、网络反向和host/device交互区间。本轮没有单独测CUDA kernel事件，不能据整卡共享利用率或上述差额认定GPU算力已饱和。','',
        '父timeout.pt SHA：`087c33e9af7f177721f48dbe5539a633d0b80e0ceeb84ff94a32cae38b57aebf`。检查点模型/Adam按CPU可移植副本落盘，训练实际设备由CUDA实证确认。','']
    for b in ['A','B']:
        cp=next((x for x in summary['branches'][b].get('checkpoints',[]) if Path(x['path']).name=='epoch23.pt'),None)
        if cp:
            path=(RUN/'remote/outputs'/b/'epoch23.pt').as_posix()
            lines.append(f'- {b}：[{b}/epoch23.pt](<{path}>)，实际cursor {cp["cursor"]}，SHA `{cp["sha256"]}`。')
        else:lines.append(f'- {b}：未形成目标epoch23检查点，已有部分检查点见summary.json，不替代目标检查点。')
    lines+=['','## 第22/23轮六条件门槛','',
        '|分支|轮次|动力学|品质|任务数|非零策略梯度|零优势比例|encoder活跃|decoder活跃|','|---|---:|---|---:|---:|---:|---:|---:|---:|']
    for r in summary['condition_rows']:
        if r['epoch'] in [22,23]:lines.append('|'+ '|'.join(map(str,[r['branch'],r['epoch'],r['condition']['profile'],r['condition']['minimum_quality'],r['tasks'],r['active'],r['zero_advantage_fraction'],r['native_active']['encoder_or_gnn'],r['native_active']['decoder']]))+'|')
    lines+=['','原每条件38任务、非零梯度至少2批、零优势不超过90%、存在的原生参数组活跃及真实下一步恢复门槛保持。补完第21轮部分任务不代替完整轮次。','',
        '## 固定train面板','',
        'r101/r201/rc101/rc201，各六条件；73001/73002/73003，每次四起点。先在每case-condition内平均三个种子，再24项等权；面板前后恢复模型、模式、CPU与CUDA RNG。模型解与共同初解分别记录，不采用初解回退替换模型收益。','',
        '|分支|时点|净效益 U|品质折损 U|距离费用 U|制冷费用 U|车辆|模型减初解 U|有效多选择熵|返仓概率|','|---|---|---:|---:|---:|---:|---:|---:|---:|---:|']
    for r in paired['averages']:
        if r['scope']=='all24':lines.append('|'+ '|'.join(fmt(r[k]) for k in ['branch','when','profit_U','quality_loss_U','distance_cost_U','cooling_U','vehicles','model_minus_initial_U','effective_multichoice_entropy','legal_depot_probability'])+'|')
    lines+=['','|差额|净效益 U|品质折损 U|距离费用 U|制冷费用 U|','|---|---:|---:|---:|---:|']
    for r in paired['differences']:
        if r['scope']=='all24':lines.append('|'+ '|'.join(fmt(r[k]) for k in ['comparison','profit_U','quality_loss_U','distance_cost_U','cooling_U'])+'|')
    lines+=['','逐24项、六条件及main80汇总见paired_results.json、delivery_data.json与Excel v8，逐种子四起点原始路线保留于remote/outputs。放行门槛：'+json.dumps(paired['gates'],ensure_ascii=False),
        '同case-condition、种子和起点匹配的有向方案变化（忽略车辆排列、保留客户访问方向）：'+json.dumps(paired['route_changes'],ensure_ascii=False),'',
        f'本轮新增完整方案由原独立严格评价器重放{summary["new_route_replays"]}份，全部通过后才形成此汇总。重放次数不是独立实例数。无新增validation，正式测试关闭。','',
        '## 命令、版本与失败记录','',
        '实际命令和共享资源分别在remote/A_started.json、remote/B_started.json。实际执行扩展源码保留source/routefinder_cuda_run09_r2.py与source/paired_routefinder_run08.py，GPU掩码复用comparison_methods_gpu_v3原版本。RouteFinder作者版本为ai4co/routefinder commit cc3ab078650e8db62c0562a60f421defe38d5ae3，作者源码只读。',
        '相对作者实现，保留原生RouteFinder网络，但使用本项目冷链business残差特征、冻结完整硬掩码与净效益策略梯度环境；A继承既有编码RMS，B只额外归一化合法输出。训练为原38实例六条件四起点，不是作者原数据分布和完整训练流程。CUDA迁移使用Torch2.9.1、关闭TF32、确定性math SDPA，两支一致。','',
        '原始identity和检查点保留CPU父身份字段；其中cpu_gradient_only及旧torch/dependencies是继承的旧元数据，不代表本轮执行设备。effective_training_identities.json单列这些继承字段并记录实际CUDA设备/依赖，实际执行由同步更新与CUDA参数/梯度/Adam矩实证确认。未改写原始检查点或失败记录。','',
        '第一适配入口在真实训练前因任务实例route计时接口退出，保留adaptation.log及退出码；在同一20分钟额度内修复，adaptation_r2完成真实CUDA更新和恢复。UUID两种显示格式已按相同UUID核对，未改变设备。正式A/B各单次启动，未自动重启。','',
        '## 后续边界','',
        '当前可用开发基准为ALNS、VNS、AttentionModel、POMO、DeepACO、CaR六项；RF尚未形成合格开发验证基准，CaDA当前分支训练验收未通过且停止追加。OR-Tools/PyVRP仍为距离代理控制，不进入主净效益排名。十项formal_comparison_qualified均保持false。','',
        ('若另行授权后续训练，从B的cursor5244接至11400，剩余6156更新；新GPU配方累计将为6715更新，CPU父配方仍为4685更新，不能称新配方训练50轮。最终检查点与一次四例单CPU核60秒开发验证须另行登记，本轮未启动。' if outcome=='放行' else '当前六项开发基准保留；RF本轮不追加长训或验证。CaDA停止追加，不处理MASKCO/repeat。'),
        '',f'统一开发重复求解仅为拟议矩阵：{len(matrix["methods"])}方法、c205—c208、main_Product1、品质80%、名义货值、搜索种子1000/1001/1002，共{matrix["solve_units"]}单元，每例同硬件单CPU核60秒，在线预算{matrix["online_cpu_seconds"]}秒。现行冻结验证种子为1000，1001/1002仍须另行授权；搜索重复不等于独立训练重复。proposed_development_matrix.json已只读核对当前总账，未预约、未执行；每方法保守最多新增3个真实配置，原额度不重置。',
        '', 'Excel v8保留v7与历史页，新增GPU配对、固定面板、六条件及CUDA开销页，实际预览见visual_review.json。训练诊断不构成泛化、收敛或正式比较结论。']
    if full:
        lookup={(x['branch'],x['when']):x for x in paired['averages'] if x['scope']=='all24'}
        b0,b1=lookup['B','before'],lookup['B','after']
        d=next(x for x in paired['differences'] if x['scope']=='all24' and x['comparison']=='Bend_minus_Bstart')
        explanation=f'B后续训练中，平均车辆由{b0["vehicles"]:.2f}降至{b1["vehicles"]:.2f}、合法返仓概率由{b0["legal_depot_probability"]:.6f}降至{b1["legal_depot_probability"]:.6f}；有效多选择熵由{b0["effective_multichoice_entropy"]:.6f}升至{b1["effective_multichoice_entropy"]:.6f}。对应品质折损增加{d["quality_loss_U"]:.2f} U，距离费用变化{d["distance_cost_U"]:.2f} U、制冷费用变化{d["cooling_U"]:.2f} U，合计净效益变化{d["profit_U"]:.2f} U。输出归一化保持了学习梯度和方案差异，但本面板中减少返仓、合并路线带来的成本节省不足以补偿品质损失，不能据梯度活跃或熵提高判定收益改善。'
        pos=lines.index('## 命令、版本与失败记录')
        lines[pos:pos]=['## 配对结果解释','',explanation,'']
    commands=['实际启动记录（已完成的单次运行）：','','```bash']
    for b in ['A','B']:
        started=summary['branches'][b].get('started')
        if started:commands.append('CUDA_VISIBLE_DEVICES=1 OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 taskset -c 5 '+shlex.join(started['command']))
    commands+=['```','']
    pos=lines.index('## 命令、版本与失败记录')+2
    lines[pos:pos]=commands
    (RUN/'RESULTS.md').write_text('\n'.join(lines)+'\n',encoding='utf-8')


if __name__=='__main__':main()
