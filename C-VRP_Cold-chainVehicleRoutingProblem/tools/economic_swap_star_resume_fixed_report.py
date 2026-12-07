"""Reconcile the locked SWAP* final comparison and all three attempt identities."""
import csv
import datetime as dt
import json
import math
from pathlib import Path
from completion_lookahead_report import write_csv

ROOT=Path(__file__).resolve().parents[2];E=ROOT/'C-VRP_Cold-chainVehicleRoutingProblem'
OUT=E/'results/static_delivery/economic_swap_star_campaign_20261027/attempt03'
OLD=OUT.parent/'attempt01';SECOND=OUT.parent/'attempt02';RAW=OUT/'remote/outputs'
CASES=('r101','r201','rc101','rc201');ARMS=('B','G','D','Q','ALNS')
METRICS=('net_benefit_U','quality_loss_value_U','distance_km','refrigeration_cost_U','used_vehicles')
read=lambda p:json.loads(p.read_text(encoding='utf-8-sig'))
avg=lambda a:math.fsum(a)/len(a)


def save(path,value):path.write_text(json.dumps(value,ensure_ascii=False,indent=2,allow_nan=False),encoding='utf-8')


def main():
    plan=read(OUT/'execution.json');completion=read(RAW/'completion.json');q=completion['quota'];h=completion['historical_quota']
    ledger=completion['ledger'];old_summary=read(OLD/'summary.json');second=read(SECOND/'delivery_accounting.json')
    identity=read(OUT/'remote/postrun_identity.json');download=read(OUT/'download_verification.json');session=read(OUT/'final_session.json')
    assert identity['status']==download['status']=='PASS' and not session['tmux_present']
    source_old=read(OLD/'payload_manifest.json');source_new=read(OUT/'payload_manifest.json')
    frozen_names=[n for n in source_old if n.startswith(('C-VRP_','MASKCO_code/'))]
    assert all(source_old[n]==source_new[n] for n in frozen_names)
    index=read(OUT/'inherited_index.json');inherited={row['id']:read(OLD/'remote'/row['local_source']) for row in index}
    fresh={r['id']:r for r in [read(p) for p in RAW.glob('V1_final/cells/*.json')]}
    events=[json.loads(x) for x in (RAW/'progress.jsonl').read_text().splitlines()]
    started={e['id'] for e in events if e['phase']=='cell_begin'}
    original_plan=read(OLD/'execution.json');matrix=[];units=[];endpoints=[];panels={};paired=[];per_case=[]
    records={};new_costs=[]
    for panel,key in (('V1_development','V1'),('V2_development','V2'),('V1_final','final_V1')):
        group=[]
        for cell in original_plan['locked_matrices'][key]:
            cid=cell['id'];origin='attempt01' if cid in inherited else 'attempt03'
            r=inherited.get(cid,fresh.get(cid));valid=bool(r and not r.get('failure') and r.get('selected_incumbent_in_budget'))
            state='VALID_60S_ONLINE_AUDIT' if valid else 'FAILED_NO_VALID_SCORE' if cid in started else 'NOT_STARTED'
            runtime=original_plan['runtime'] if origin=='attempt01' else plan['runtime']
            source=(OLD/'remote/outputs'/panel/'cells'/(cid+'.json')) if origin=='attempt01' else (RAW/panel/'cells'/(cid+'.json'))
            matrix.append(dict(panel=panel,**cell,status=state,attempt_origin=origin if r else None,
                cpu=runtime['cpu'] if r else None,GPU=runtime['gpu_index'] if r else None,
                GPU_uuid=runtime['gpu_uuid'] if r else None,source=str(source) if r else None,
                net_benefit_U=r['final']['net_benefit_U'] if valid else None))
            if not valid:continue
            if r['timing']['budget_s']!=60 or any(e['elapsed_s']>60 for e in r['history']):raise ValueError('invalid incumbent time boundary')
            records[cid]=r;group.append(r);counts=r['counts'];seconds=r['phase_seconds']
            if cell['arm']=='ALNS':core=r['child_usage']['core_strict'];closing=r['child_usage']['post_closing_strict']
            else:
                core=r['quota']['logical_cells'][cid]-(h['logical_cells'].get(cid,0) if origin=='attempt03' else 0)
                closing=counts['route_requests']+counts['direct_model_requests']-core
            if closing<0:raise ValueError('negative closing count')
            costs=dict(id=cid,core_strict=core,post_closing_strict=closing,independent=counts['online_independent_routes'],
                forward_attempts=counts.get('forward_attempts',0))
            if origin=='attempt03':new_costs.append(costs)
            gains={}
            for before,after in zip(r['history'],r['history'][1:]):
                op=after.get('operator','ALNS' if cell['arm']=='ALNS' else 'unrecorded')
                gains[op]=gains.get(op,0)+after['score']['net_benefit_U']-before['score']['net_benefit_U']
            units.append(dict(panel=panel,**cell,attempt_origin=origin,cpu=runtime['cpu'],GPU=runtime['gpu_index'],GPU_uuid=runtime['gpu_uuid'],
                source=str(source),**r['final'],**counts,**{k:v for k,v in costs.items() if k not in ('id','forward_attempts')},
                MASKCO_forwards=costs['forward_attempts'],
                actual_iterations=r['iterations'],configured_iterations=cell['iterations'],
                B_throughput_per_s=counts.get('B_in_budget_rebuilds',0)/60 if cell['arm']!='ALNS' else None,
                accepted_B_gain_U=gains.get('B'),accepted_SWAP_gain_U=gains.get('SWAP_STAR',0) if cell['arm']!='ALNS' else None,
                solve_wall_s=r['elapsed_s'],closing_s=r['timing']['closing_audit_s'],phase_seconds=json.dumps(seconds),
                unaccepted_B_at_end=r.get('unaccepted_B_at_end'),queue_remaining_at_end=r.get('queue_remaining_at_end')))
            for t,endpoint in r['anytime'].items():
                incumbent=endpoint['incumbent']
                endpoints.append(dict(panel=panel,id=cid,case=cell['case'],seed=cell['seed'],arm=cell['arm'],attempt_origin=origin,
                    endpoint_s=int(t),status=endpoint['status'],**{k:incumbent['score'][k] if incumbent else None for k in METRICS}))
        report=(read(OLD/'remote/outputs'/panel/'summary.json') if panel!='V1_final' else
                read(RAW/panel/'summary.json') if (RAW/panel/'summary.json').exists() else None)
        if report is None:continue
        if len(group)!=60 or report['audit']['status']!='PASS_REQUIRED_STATES':raise ValueError('panel audit incomplete')
        for case in CASES:
            for arm in ARMS:
                block=[r for r in group if r['case']==case and r['arm']==arm]
                if len(block)!=3:raise ValueError('three search seeds missing')
                amounts={k:avg([r['final'][k] for r in block]) for k in METRICS}
                if any(abs(amounts[k]-report['per_case'][case][arm][k])>1e-7 for k in METRICS):raise ValueError('per-case amount differs')
                per_case.append(dict(panel=panel,case=case,arm=arm,**amounts))
            for seed in sorted({r['seed'] for r in group}):
                b={r['arm']:r for r in group if r['case']==case and r['seed']==seed};g=b['G']['final'];base=b['B']['final']
                row=dict(panel=panel,case=case,seed=seed,G_B=g['net_benefit_U']-base['net_benefit_U'],
                    G_D=g['net_benefit_U']-b['D']['final']['net_benefit_U'],G_Q=g['net_benefit_U']-b['Q']['final']['net_benefit_U'],
                    G_ALNS=g['net_benefit_U']-b['ALNS']['final']['net_benefit_U'],D_B=b['D']['final']['net_benefit_U']-base['net_benefit_U'],
                    Q_B=b['Q']['final']['net_benefit_U']-base['net_benefit_U'],quality_gain=base['quality_loss_value_U']-g['quality_loss_value_U'],
                    distance_gain=base['distance_km']-g['distance_km'],refrigeration_gain=base['refrigeration_cost_U']-g['refrigeration_cost_U'],
                    vehicles_G_minus_B=g['used_vehicles']-base['used_vehicles'])
                if abs(row['G_B']-row['quality_gain']-row['distance_gain']-row['refrigeration_gain'])>1e-7:raise ValueError('cost decomposition differs')
                for arm in ('G','D','Q'):
                    n=b[arm]['counts']['B_in_budget_rebuilds'];base_n=b['B']['counts']['B_in_budget_rebuilds']
                    row[arm+'_B_rebuild_difference']=n-base_n;row[arm+'_B_throughput_loss_fraction']=(base_n-n)/base_n if base_n else None
                paired.append(row)
        if any(abs(avg([r[k] for r in paired if r['panel']==panel])-v)>1e-7 for k,v in report['means'].items()):raise ValueError('macro differs')
        panels[panel]=report
    complete=completion['status']=='COMPLETE';final=panels.get('V1_final');status=completion['status']
    decision=completion.get('decision','NOT_COMPLETE')
    delta={k:q[k]-h[k] for k in ('core_strict','post_closing_strict','independent','total','forward_attempts')}
    pool_proof=None
    if complete:
        if len(units)!=180 or len(new_costs)!=5 or ledger['search_units_started']!=181:raise ValueError('completion matrix or launch count differs')
        if q['active_attempt_first_failure'] is not None:raise ValueError('current quota failed')
        warm=read(RAW/'warmup.json')['quota'];n=final['audit']['routes']
        rebuilt={k:warm[k]-h[k]+sum(r[k] for r in new_costs)+(n if k in ('post_closing_strict','independent') else 0)
                 for k in ('core_strict','post_closing_strict','independent','forward_attempts')}
        if any(rebuilt[k]!=delta[k] for k in rebuilt):raise ValueError('new request reconciliation differs')
        pool_proof=dict(status='PASS_EXACT_CUMULATIVE_POOLS',inherited=old_summary['pool_reconciliation'],
            warmup_delta={k:warm[k]-h[k] for k in rebuilt},new_cells=new_costs,final_post_routes=n,new_reconstructed=rebuilt)
        expected=('STOP_ECONOMIC_SWAP_STAR_TWO_VERSION_RULE' if not final['business_pass'] else
                  'STOP_MASKCO_SWAP_STAR_GUIDANCE_RULE' if not final['guidance_pass'] else 'PASS_ECONOMIC_MASKCO_SWAP_STAR_RULE')
        if decision!=expected:raise ValueError('declared final rule differs')
    unknown=[read(p) for p in RAW.rglob('*_unknown_usage.json')]
    if complete and unknown:raise ValueError('unknown child consumption')
    now=dt.datetime.now(dt.timezone.utc);begin=dt.datetime.fromisoformat(plan['budget_start_utc']);elapsed=(now-begin).total_seconds()
    spent=second['time_costs'];continuation_total=spent['continuation_e2e_s']+elapsed
    e2e=plan['historical_e2e_s']+elapsed;implementation_upper=spent['implementation_cumulative_upper_s']+elapsed
    post_upper=spent['post_cumulative_upper_s']+elapsed
    started=dt.datetime.fromisoformat((OUT/'remote/started_utc.txt').read_text().strip().replace('Z','+00:00'))
    ended=dt.datetime.fromisoformat((OUT/'remote/finished_utc.txt').read_text().strip().replace('Z','+00:00'))
    GPU_new_upper=(ended-started).total_seconds()+2;GPU_upper=plan['historical_GPU_s']+GPU_new_upper
    caps=[json.loads(x) for x in (RAW/'capacity.jsonl').read_text().splitlines()]
    resources=dict(new_sampled_peak_RSS_MiB=max(r['rss_bytes'] for r in caps)/2**20,
        output_bytes=sum(p.stat().st_size for p in RAW.rglob('*') if p.is_file()),runtime=plan['runtime'],
        original_success_runtime=original_plan['runtime'])
    limit=plan['limits'];checks=dict(continuation_total_60m=continuation_total<=3600,cumulative_active_8h=e2e<=28800,
        implementation_upper_2h=implementation_upper<=7200,post_upper_90m=post_upper<=5400,
        load_30m=14.005241462029517+spent['load_new_upper_s']+ledger['load_seconds']<=1800,
        wait_30m=.09916784917004406+spent['resource_wait_new_s']+ledger['resource_wait_seconds']<=1800,
        GPU_upper_5h=GPU_upper<=18000,forwards_320k=q['forward_attempts']<=320000,starts_181=ledger['search_units_started']<=181,
        logical_cells_30m=max(q['logical_cells'].values())<=30000000,
        sampled_RSS_4GiB=resources['new_sampled_peak_RSS_MiB']<=4096,
        outputs_cumulative_10GiB=resources['output_bytes']+old_summary['resources']['output_bytes']+read(SECOND/'summary.json')['resources']['new_output_bytes']<=10*2**30,
        source_binding_101=len(frozen_names)==101,owned_session_ended=not session['tmux_present'])
    checks.update({k:q[k]<=limit[k] for k in ('core_strict','post_closing_strict','independent','total')})
    if complete:checks.update(exact_pools=pool_proof is not None,final_audit=final['audit']['status']=='PASS_REQUIRED_STATES',exit_zero=session['run_exit']=='0')
    if not all(checks.values()):status='NOT_COMPLETE';decision='NOT_COMPLETE_DELIVERY_AUDIT'
    time_costs=dict(attempt03_e2e_s=elapsed,continuation_total_e2e_s=continuation_total,cumulative_active_e2e_s=e2e,
        implementation_cumulative_upper_s=implementation_upper,post_cumulative_upper_s=post_upper,
        load_new_s=ledger['load_seconds'],wait_new_s=ledger['resource_wait_seconds'],post_new_s=ledger['post_seconds'],
        GPU_new_recorded_s=ledger['GPU_allocated_seconds'],GPU_new_upper_s=GPU_new_upper,GPU_cumulative_upper_s=GPU_upper,
        phase_upper_basis='all attempt03 active end-to-end time is a conservative overlapping upper bound for implementation and post/report; not a measured phase split')
    summary=dict(status=status,decision=decision,selected='V1',pair_limit=8,valid=len(units),target=180,panels=panels,
        new_valid=len(new_costs),coverage={p:sum(r['panel']==p and r['status']=='VALID_60S_ONLINE_AUDIT' for r in matrix)
            for p in ('V1_development','V2_development','V1_final')},
        historical_quota=h,request_pools=q,new_delta=delta,pool_reconciliation=pool_proof,unknown_child_usage=unknown,
        completion=completion,time_costs=time_costs,resources=resources,checks=checks,identity=identity,download=download,
        numerical_source_files=len(frozen_names),history_attempt01_status='NOT_COMPLETE',history_attempt02_status='NOT_COMPLETE',
        prior_failure='V1_final_rc201_4802_G /37.234490187s/1111837 core requests',base_budget=[16,5,4,4],monitor='PAUSED')
    save(OUT/'summary.json',summary);write_csv(OUT/'matrix_status_180.csv',matrix);write_csv(OUT/'all_units.csv',units)
    write_csv(OUT/'per_case.csv',per_case);write_csv(OUT/'paired_results.csv',paired);write_csv(OUT/'anytime_1_10_60.csv',endpoints)
    prior_costs=list(csv.DictReader((OLD/'all_started_costs.csv').open(encoding='utf-8-sig')))
    write_csv(OUT/'all_started_costs_181.csv',[dict(r,attempt_origin='attempt01') for r in prior_costs]+[dict(r,attempt_origin='attempt03',status='COMPLETE') for r in new_costs])
    action_rows=[dict(panel=p,arm=a,**report['counts'][a],**report['phase_seconds'][a]) for p,report in panels.items() for a in ARMS]
    write_csv(OUT/'action_counts_and_times.csv',action_rows)
    save(OUT/'missing_matrix.json',dict(valid=len(units),target=180,missing=[r for r in matrix if r['status']!='VALID_60S_ONLINE_AUDIT']))
    save(OUT/'delivery_accounting.json',dict(status='PASS' if all(checks.values()) else 'NOT_COMPLETE',checks=checks,
        delivered_utc=now.isoformat(),time_costs=time_costs,history_quota=h,cumulative_quota=q,new_delta=delta,
        exact_pool_proof=pool_proof,session=session))
    save(OUT/'campaign_state.json',dict(status=status,decision=decision,selected='V1',pair_limit=8,inherited=175,new_valid=len(new_costs),
        search_starts_cumulative=ledger['search_units_started'],reported_once=True,delivery_ready=True,monitor='PAUSED',
        extra_repairs_after_launch=0,extra_retries=0))
    lines=['# 经济SWAP*预热定点修复及限定续接','',f'**{status} / {decision}**。有效槽位{len(units)}/180，V1、K=8保持原锁定。','',
        '|阶段|有效槽位|G−B/U|G−D/U|G−Q/U|G−ALNS/U|D−B/U|Q−B/U|','|---|---:|---:|---:|---:|---:|---:|---:|']
    for p in ('V1_development','V2_development','V1_final'):
        report=panels.get(p);values='|'.join(f'{report["means"][k]:.6f}' for k in ('G_B','G_D','G_Q','G_ALNS','D_B','Q_B')) if report else '|'.join(['缺失']*6)
        lines.append(f'|{p}|{summary["coverage"][p]}/60|{values}|')
    lines+=['','开发G−B固定选版依据为V1 +7.137340U、V2 +5.598439U；本次直接继承V1/K8，没有重新选版或调参。attempt01与attempt02继续保持NOT_COMPLETE，原失败轨迹、阶段成本和原件不改写。','',
        '## 最终五臂业务结果','', '|臂|净效益/U|品质损失/U|距离费用/U|制冷费用/U|车辆数|','|---|---:|---:|---:|---:|---:|']
    if final:
        for a in ARMS:lines.append('|'+a+'|'+'|'.join(f'{avg([final["per_case"][c][a][k] for c in CASES]):.6f}' for k in METRICS)+'|')
        lines+=['','冻结距离费率为1U/km。每实例先平均三个搜索种子，再四实例等权。','',
            '|实例|G−B/U|品质收益/U|距离收益/U|制冷收益/U|车辆G−B|G−D/U|G−Q/U|G−ALNS/U|','|---|---:|---:|---:|---:|---:|---:|---:|---:|']
        for c in CASES:
            block=[r for r in paired if r['panel']=='V1_final' and r['case']==c]
            lines.append('|'+c+'|'+'|'.join(f'{avg([r[k] for r in block]):.6f}' for k in
                ('G_B','quality_gain','distance_gain','refrigeration_gain','vehicles_G_minus_B','G_D','G_Q','G_ALNS'))+'|')
        d=final['differences']['G_B']
        lines+=['',f'业务门槛：G−B均值{final["means"]["G_B"]:+.6f}U（需≥25U），改善{sum(v>1e-7 for v in d.values())}/4（需≥3/4），最差{min(d.values()):+.6f}U（需≥−25U）。',
            f'热图门槛记录：G−D {final["means"]["G_D"]:+.6f}U、G−Q {final["means"]["G_Q"]:+.6f}U，均需≥5U。业务与热图规则分开判定，未改推D/Q。']
    else:lines+=['','最终矩阵/审计未完整，不计算四实例最终收益或门槛。失败与缺项见completion.json、failure.log和missing_matrix.json。']
    lines+=['','## 审计与请求','']
    for p,report in panels.items():
        a=report['audit'];lines.append(f'- {p}：{a["status"]}，{a["states"]}个状态、{a["routes"]}条路线，最大绝对差{a["max_absolute_error"]:.3g}。')
    lines+=['','两版开发审计直接继承；最终60项的有效incumbent及终点按原要求进行独立后处理。未把全部客户对称为独立审计对象。','',
        '```json',json.dumps(dict(historical={k:h[k] for k in delta},attempt03_delta=delta,cumulative={k:q[k] for k in delta},
            pool_reconciliation=pool_proof,historical_first_failure=q['first_failure'],active_attempt_first_failure=q['active_attempt_first_failure']),ensure_ascii=False,indent=2),'```','',
        '原失败G的1111837次在线严格请求已进入逻辑槽位累计，本次G只新增自己的实耗，旧失败不退款。all_started_costs_181.csv区分历史176次启动（含原失败）与本次5次；没有把历史失败当成完成槽位。缓存命中、miss、直接计算、独立复算与各阶段调用保存在原quota.operations和单元计数中。','',
        '## 联合动作、吞吐与端点','',
        'action_counts_and_times.csv按阶段/臂列出B预算内完整重建、未接受B、触发、排队支持集、容量排除、访问/不可行/完成客户对、位置请求、全解评价、联合接受、自由回插候选和接受，以及队列/排序/原B/联合动作/前向/评价/审计/输出耗时。计时存在嵌套，不能直接相加为墙钟。',
        'all_units.csv保留实际迭代、各池实耗、B吞吐、history按B与SWAP_STAR分解的收益和队列末态；paired_results.csv按同实例/种子列出吞吐损失与费用分解；anytime_1_10_60.csv保留已审计端点。自由回插改变位置的接受另计，不把全部联合改善归于该自由度。','',
        '## 跨attempt身份与成本','',
        f'175个成功槽位来自attempt01、CPU0/GPU1；本次{len(new_costs)}个成功槽位来自attempt03、CPU{plan["runtime"]["cpu"]}/GPU{plan["runtime"]["gpu_index"]}。每行保留GPU UUID、源记录路径和原计时。本次G从原初始化重跑完整60秒，未续接37.234秒失败轨迹。attempt02无搜索启动，但其656.715811秒活动时间、加载上界及GPU上界均扣账。未包装成一次连续运行。','',
        f'本次端到端{elapsed:.3f}秒；两次续接活动合计{continuation_total:.3f}秒，限3600秒；全部历史累计活动{e2e:.3f}秒，限28800秒。人工审批期间不运行作业的暂停单列，不排除实际作业时间。',
        f'本次加载/JIT {ledger["load_seconds"]:.6f}秒、资源等待{ledger["resource_wait_seconds"]:.6f}秒、最终后处理{ledger["post_seconds"]:.6f}秒；GPU驻留记录{ledger["GPU_allocated_seconds"]:.6f}秒，含进程启停舍入的本次保守上界{GPU_new_upper:.3f}秒、累计上界{GPU_upper:.3f}秒。',
        f'原阶段账不清零。本次全部活动时间分别作为实施和收尾/报告的保守上界：累计实施上界{implementation_upper:.3f}秒、收尾/回收/报告上界{post_upper:.3f}秒；这些重叠保护上界不相加为端到端。原attempt02缺失的加载实测仍按其9.546058秒上界保留。','',
        '## 原件与冻结','',
        f'{download["files"]}件输出下载SHA通过、{identity["files"]}件载荷身份一致，{len(frozen_names)}件数值与依赖源码保持原载荷。原12项测试、8次B接入与上次恢复接口检查均继承，本次只新增实际预热调用路径的无数据回归。',
        '实际入口为scripts/static_profit/economic_swap_star_resume_fixed.py；预热helper仅在调用期间切换core并在finally恢复原阶段。SWAP*、B、ALNS、评价器和接受规则未改。载荷payload.zip、命令job.sh、配置execution.json、锁定引用locked_selection.json和原件remote/全部保留。',
        '本批仍为四个历史可见fold0/train实例的开发证据；搜索种子不是独立实例，不作正式显著性、泛化或统一比较优胜声明。G−B与G−ALNS分别报告。METHOD_FINAL、12份1440步终点、基础16/5/4/4、旧STOP及冻结对比方法保持；正式101—110、outer-test、CPU资格和108项统一比较关闭，监控PAUSED，无提交推送。整体MASKCO独立净效益改进研究目标保持。']
    (OUT/'RESULTS.md').write_text('\n'.join(lines)+'\n',encoding='utf-8')
    (OUT/'README.md').write_text(f'# 经济SWAP*限定续接\n\n**{status} / {decision}**，有效{len(units)}/180，V1/K8保持。\n\n[报告](RESULTS.md) · [180槽位](matrix_status_180.csv) · [账本](delivery_accounting.json) · [汇总](summary.json)\n',encoding='utf-8')
    state_file=E/'项目当前状态.md';old=state_file.read_text(encoding='utf-8')
    main_result=(f'最终G−B {final["means"]["G_B"]:+.6f}U，G−ALNS {final["means"]["G_ALNS"]:+.6f}U；' if final else '最终效果未判定；')
    state_file.write_text(f'> **经济SWAP*预热定点修复attempt03：{status} / {decision}。** 继承175个成功槽位，新增{len(new_costs)}个有效槽位，总计{len(units)}/180；V1/K8保持，累计搜索启动{ledger["search_units_started"]}次。'+main_result+
        '两版开发审计继承，最终按完整矩阵执行原审计；原attempt01/02仍NOT_COMPLETE，失败与全部费用保留。数值语义、METHOD_FINAL、12终点、16/5/4/4、旧STOP保持；正式测试及统一比较关闭、监控PAUSED，无提交推送。整体MASKCO改进目标保持。[完整报告](results/static_delivery/economic_swap_star_campaign_20261027/attempt03/RESULTS.md)。\n\n'+old,encoding='utf-8')
    print(json.dumps(dict(status=status,decision=decision,valid=len(units),new_valid=len(new_costs),new_delta=delta,
        final_means=final['means'] if final else None,time_costs=time_costs,checks=checks),ensure_ascii=False))


if __name__=='__main__':main()
