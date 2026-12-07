"""Read the completed b02 artifacts and prepare paired conditional-mechanism tables."""
import csv
import datetime as dt
import json
import math
from pathlib import Path
import statistics

E=Path(__file__).resolve().parents[1]
OUT=E/'results/static_delivery/economic_destroy_region_20261025/b02'
CASES=('r101','r201','rc101','rc201')
ARMS=('U','SR','ER')

def read(p):return json.loads(Path(p).read_text(encoding='utf-8-sig'))
def mean(xs):return math.fsum(xs)/len(xs)
def write(name,obj):
    with (OUT/name).open('x',encoding='utf-8') as f:json.dump(obj,f,ensure_ascii=False,indent=2,allow_nan=False)
def csvout(name,rows):
    if not rows:return
    keys=list(dict.fromkeys(k for row in rows for k in row))
    with (OUT/name).open('x',encoding='utf-8-sig',newline='') as f:
        writer=csv.DictWriter(f,fieldnames=keys);writer.writeheader();writer.writerows(rows)
def iso(p):return dt.datetime.fromisoformat(Path(p).read_text().strip().replace('Z','+00:00'))

def report():
    plan=read(OUT/'execution.json');done=read(OUT/'outputs/completion.json')
    pull=read(OUT/'download_verification.json');identity=read(OUT/'postrun_identity.json')
    results={p.stem:read(p) for p in (OUT/'outputs/cells').glob('*.json')}
    expected=[c['id'] for c in plan['cells']]
    complete=(done['status']=='COMPLETE' and len(results)==48 and set(results)==set(expected)
        and int((OUT/'run.exit').read_text())==0 and pull['status']=='PASS_SHA' and identity['status']=='PASS')
    audit=read(OUT/'outputs/independent_verification.json') if (OUT/'outputs/independent_verification.json').exists() else None
    complete=bool(complete and audit and audit['status']=='PASS_REQUIRED_STATES')
    rows=[];anytime=[];phases=[]
    for cell in plan['cells']:
        r=results.get(cell['id'])
        row={k:cell[k] for k in ('id','case','seed','regime','arm')}
        row.update(status=r['status'] if r else 'NOT_STARTED',valid=bool(r and r.get('final') and not r.get('failure')))
        if r:
            score=r.get('final')
            if score:
                row.update(score)
                row['distance_cost_U']=score['equivalent_loss_cost_U']-score['quality_loss_value_U']-score['refrigeration_cost_U']
                row['improvement_U']=score['net_benefit_U']-r['initial']['net_benefit_U']
            row.update(completed_reconstructions=r['completed_reconstructions_in_budget'],
                accepted_improvements=len(r['history'])-1,attempted_reconstructions=len(r['attempts']),
                initialization_s=r['timing']['initialization_s'],core_elapsed_s=r['timing']['search_finished_s'],
                closing_audit_s=r['timing']['closing_audit_s'],total_measured_s=r['timing']['total_measured_s'],
                search_overrun_s=r['timing']['search_overrun_s'],task_loading_s=r['task_loading_s'],
                rejected_late=r['timing']['rejected_late_candidates'],route_requests=r['route_requests_in_cell'])
            count=r['counts'];row.update({k:count.get(k,0) for k in ('cache_hit','cache_miss','direct_model_requests',
                'online_independent_routes','online_independent_calls','forward_attempts','forward_completed',
                'removal_route_requests','removal_selections')})
            row['acceptance_rate']=(len(r['history'])-1)/r['completed_reconstructions_in_budget'] if r['completed_reconstructions_in_budget'] else None
            core_s=60. if r['regime']=='wall60' else r['timing']['search_finished_s']
            row['reconstructions_per_s']=r['completed_reconstructions_in_budget']/core_s
            row['improvement_U_per_s']=row['improvement_U']/core_s if score else None
            row['selection_s']=r['phase_seconds'].get('removal_selection_s',0.)
            for key,value in r['phase_seconds'].items():phases.append(dict(id=r['id'],arm=r['arm'],regime=r['regime'],phase=key,seconds=value,inclusive_nested=True))
            for t,item in r['anytime'].items():
                e=item.get('incumbent');s=e['score'] if e else None
                anytime.append(dict(id=r['id'],case=r['case'],seed=r['seed'],arm=r['arm'],regime=r['regime'],
                    endpoint_s=int(t),status=item['status'],net_benefit_U=s['net_benefit_U'] if s else None,
                    quality_loss_value_U=s['quality_loss_value_U'] if s else None,
                    distance_cost_U=s['equivalent_loss_cost_U']-s['quality_loss_value_U']-s['refrigeration_cost_U'] if s else None,
                    refrigeration_cost_U=s['refrigeration_cost_U'] if s else None,vehicles=s['used_vehicles'] if s else None,
                    audit_completion_s=e['elapsed_s'] if e else None))
        rows.append(row)
    csvout('units48.csv',rows);csvout('anytime_endpoints.csv',anytime);csvout('phase_costs.csv',phases)
    request_accounting=[dict(id=r['id'],charged=r['route_requests'],explained=r['cache_hit']+r['cache_miss']+r['direct_model_requests']+r['online_independent_routes']) for r in rows if 'route_requests' in r]
    if any(r['charged']!=r['explained'] for r in request_accounting):raise ValueError('route request accounting differs')
    paired=[];case_rows=[];macro=[];costs=[]
    gates=None;decision='NOT_COMPLETE'
    if complete:
        table={(r['case'],r['seed'],r['regime'],r['arm']):r for r in rows}
        for regime in ('fixed32','wall60'):
            for case in CASES:
                for seed in (1006,1007):
                    u,sr,er=[table[case,seed,regime,a] for a in ARMS]
                    pair=dict(case=case,seed=seed,regime=regime,U=u['net_benefit_U'],SR=sr['net_benefit_U'],ER=er['net_benefit_U'],
                        ER_minus_U=er['net_benefit_U']-u['net_benefit_U'],ER_minus_SR=er['net_benefit_U']-sr['net_benefit_U'])
                    for control,label in ((u,'U'),(sr,'SR')):
                        for key in ('quality_loss_value_U','distance_cost_U','refrigeration_cost_U','used_vehicles'):
                            pair['ER_minus_'+label+'_'+key]=er[key]-control[key]
                    paired.append(pair)
                selected=[r for r in paired if r['regime']==regime and r['case']==case]
                c=dict(case=case,regime=regime,ER_minus_U=mean([r['ER_minus_U'] for r in selected]),
                    ER_minus_SR=mean([r['ER_minus_SR'] for r in selected]))
                for arm in ARMS:
                    a=[table[case,seed,regime,arm] for seed in (1006,1007)]
                    for key in ('net_benefit_U','quality_loss_value_U','distance_cost_U','refrigeration_cost_U','used_vehicles',
                        'completed_reconstructions','accepted_improvements','selection_s','route_requests','reconstructions_per_s','improvement_U_per_s'):
                        c[arm+'_'+key]=mean([r[key] for r in a])
                case_rows.append(c)
            for geometry,cases in (('all',CASES),('R',CASES[:2]),('RC',CASES[2:])):
                group=[r for r in case_rows if r['regime']==regime and r['case'] in cases]
                m=dict(regime=regime,group=geometry,ER_minus_U=mean([r['ER_minus_U'] for r in group]),
                    ER_minus_SR=mean([r['ER_minus_SR'] for r in group]))
                macro.append(m)
            for arm in ARMS:
                group=[r for r in rows if r['regime']==regime and r['arm']==arm]
                costs.append(dict(regime=regime,arm=arm,cells=len(group),
                    mean_U=mean([r['net_benefit_U'] for r in group]),
                    mean_quality_loss_U=mean([r['quality_loss_value_U'] for r in group]),
                    mean_distance_cost_U=mean([r['distance_cost_U'] for r in group]),
                    mean_refrigeration_cost_U=mean([r['refrigeration_cost_U'] for r in group]),mean_vehicles=mean([r['used_vehicles'] for r in group]),
                    complete_reconstructions=sum(r['completed_reconstructions'] for r in group),
                    accepted_improvements=sum(r['accepted_improvements'] for r in group),
                    acceptance_rate=sum(r['accepted_improvements'] for r in group)/sum(r['completed_reconstructions'] for r in group),
                    mean_reconstructions_per_s=mean([r['reconstructions_per_s'] for r in group]),
                    mean_improvement_U_per_s=mean([r['improvement_U_per_s'] for r in group]),
                    selection_s=sum(r['selection_s'] for r in group),
                    neural_input_s=sum(results[r['id']]['phase_seconds'].get('neural_input_s',0) for r in group),
                    forward_sync_s=sum(results[r['id']]['phase_seconds'].get('forward_sync_logprob_s',0) for r in group),
                    repair_s=sum(results[r['id']]['phase_seconds'].get('repair_inclusive_s',0) for r in group),
                    audit_s=sum(results[r['id']]['phase_seconds'].get('online_independent_audit_s',0) for r in group),
                    selection_requests=sum(r['removal_route_requests'] for r in group),
                    forwards=sum(r['forward_attempts'] for r in group),
                    cache_hit=sum(r['cache_hit'] for r in group),cache_miss=sum(r['cache_miss'] for r in group),
                    direct_calls=sum(r['direct_model_requests'] for r in group),
                    online_independent_routes=sum(r['online_independent_routes'] for r in group),
                    route_requests=sum(r['route_requests'] for r in group),
                    initialization_s=sum(r['initialization_s'] for r in group),closing_s=sum(r['closing_audit_s'] for r in group),
                    overrun_s=sum(r['search_overrun_s'] for r in group)))
        fixed=next(r for r in macro if (r['regime'],r['group'])==('fixed32','all'))
        wall=next(r for r in macro if (r['regime'],r['group'])==('wall60','all'))
        rc=next(r for r in macro if (r['regime'],r['group'])==('wall60','RC'))
        positive=sum(r['ER_minus_U']>0 for r in case_rows if r['regime']=='wall60')
        gates=dict(complete_48_audited=True,fixed_ER_U=fixed['ER_minus_U']>=0,fixed_ER_SR=fixed['ER_minus_SR']>=0,
            wall_ER_U_over25=wall['ER_minus_U']>25,wall_positive3=positive>=3,wall_RC_positive=rc['ER_minus_U']>0,
            wall_ER_SR_over1=wall['ER_minus_SR']>1)
        decision='PROPOSE_FIXED_F0_R1_CONFIRMATION' if all(gates.values()) else 'STOP_ECONOMIC_DESTROY_RULE'
        remote=read(OUT/'outputs/RESULTS.json')
        if decision!=remote['decision'] or any(abs(next(r for r in macro if r['regime']==regime and r['group']=='all')[k]-remote['macro'][regime][k])>1e-7
            for regime in ('fixed32','wall60') for k in ('ER_minus_U','ER_minus_SR')):
            raise ValueError('local/report and original worker decision differ')
    decomposition_error=max((abs(r['ER_minus_'+control]+sum(r['ER_minus_'+control+'_'+k] for k in ('quality_loss_value_U','distance_cost_U','refrigeration_cost_U'))) for r in paired for control in ('U','SR')),default=None)
    if decomposition_error is not None and decomposition_error>1e-7:raise ValueError('paired business decomposition differs')
    csvout('paired16.csv',paired);csvout('per_case8.csv',case_rows);csvout('macro6.csv',macro);csvout('costs6.csv',costs)
    telemetry=[json.loads(line) for line in (OUT/'outputs/shared_resources.jsonl').read_text(encoding='utf-8').splitlines()]
    resource=read(OUT/'outputs/resource_admission.json');load=read(OUT/'outputs/load_and_warmup.json') if (OUT/'outputs/load_and_warmup.json').exists() else None
    observations={}
    for k in ('gpu_free_mib','shared_gpu_utilization_percent','main_process_sampled_rss_mib','available_ram_gib'):
        v=[r[k] for r in telemetry if r.get(k) is not None]
        observations[k]=dict(min=min(v),median=statistics.median(v),max=max(v)) if v else None
    resource_summary=dict(admission=resource,samples=len(telemetry),observed=observations,
        own_gpu_memory_peak=None,own_gpu_memory_peak_status='NOT_RECORDED',shared_board_energy='NOT_ATTRIBUTABLE_TO_THIS_TASK',
        telemetry_process_affinity_valid=all(all(p['affinity']==[plan['runtime']['cpu']] for p in s['own_process_tree']) for s in telemetry))
    b01=read(OUT.parent/'b01/datafree_tests.json');test=read(OUT/'test_11.json')
    started=iso(OUT/'started_utc.txt');finished=iso(OUT/'finished_utc.txt')
    cost_summary=dict(b01_separate=dict(status='NOT_COMPLETE',test_process_s=b01['seconds'],main_cells=0,forwards=0,route_requests=0),
        b02=dict(test_11_s=test['seconds'],inherited_tests_not_rerun=11,
            load_JIT_warmup_s=load['seconds'] if load else None,remote_job_wall_s=(finished-started).total_seconds(),
            worker_s=done.get('total_measured_s',done.get('elapsed_s')),independent_post_s=audit.get('elapsed_s') if audit else None,
            cell_total_measured_s=math.fsum(r['total_measured_s'] for r in rows if 'total_measured_s' in r),
            core_overrun_s=math.fsum(r['search_overrun_s'] for r in rows if 'search_overrun_s' in r),
            closing_audit_s=math.fsum(r['closing_audit_s'] for r in rows if 'closing_audit_s' in r),
            start_Beijing=started.astimezone(dt.timezone(dt.timedelta(hours=8))).isoformat(),
            finish_Beijing=finished.astimezone(dt.timezone(dt.timedelta(hours=8))).isoformat()),
        phases_are_inclusive=True,queue_s=0,quota=done.get('quota'))
    summary=dict(status='COMPLETE' if complete else 'NOT_COMPLETE',decision=decision,gates=gates,
        completed_cells=done.get('completed_cells'),saved_cell_files=len(results),expected_cells=48,macro=macro,per_case=case_rows,costs=costs,
        resource=resource_summary,time=cost_summary,audit=audit,download=pull,source_identity=identity,
        request_accounting=request_accounting,decomposition_max_error_U=decomposition_error,training_updates=0,validation_added=0,base_budget=[16,5,4,4],monitor='PAUSED',
        statistical_scope='fixed backbone, four historically seen training instances, two search repetitions; no formal test or generalization claim')
    write('analysis_summary.json',summary)
    def fmt(x):return f'{x:+.6f}'
    lines=['# 经济负担引导相关移除 b02', '',f"状态：**{summary['status']}**；一次性判定：**{decision}**。",'',
        '只改变移除集合。U保留原均匀choice；SR采用均匀锚点及最近9客户；ER采用50%均匀与50%当前经济负担混合锚点及相同相关集合。原f0_r0/seed2000/final1440、一次热图、remove10/top8/regret2/singleton、无fallback、严格改善及独立评价保持。', '',
        '## 配对结果','', '|制度|分组|ΔU：ER−U（U）|ΔU：ER−SR（U）|','|---|---|---:|---:|']
    lines += [f"|{r['regime']}|{r['group']}|{fmt(r['ER_minus_U'])}|{fmt(r['ER_minus_SR'])}|" for r in macro]
    lines += ['', '|实例|fixed32 ER−U|fixed32 ER−SR|wall60 ER−U|wall60 ER−SR|','|---|---:|---:|---:|---:|']
    for c in CASES:
        selected={r['regime']:r for r in case_rows if r['case']==c}
        if len(selected)==2:
            f,w=selected['fixed32'],selected['wall60']
            lines.append(f"|{c}|{fmt(f['ER_minus_U'])}|{fmt(f['ER_minus_SR'])}|{fmt(w['ER_minus_U'])}|{fmt(w['ER_minus_SR'])}|")
    lines += ['', '先平均每实例两个搜索种子，再对四实例等权；R/RC各为对应两实例等权。搜索重复不作为独立实例。完整逐单元数据见`units48.csv`，16组逐种子配对见`paired16.csv`，1/10/60秒端点见`anytime_endpoints.csv`。fixed32的时间端点未申请，保留NOT_REQUESTED。', '',
        '## 预定门槛','', '|门槛|通过|','|---|---|']
    if gates:lines += [f'|{k}|{v}|' for k,v in gates.items()]
    lines += ['', '## 业务成本与搜索工作量','', '|制度|臂|平均净效益U|品质损失U|距离费U|制冷费U|平均车辆|完整重建|改善接受|接受率|重建/秒|改善U/秒|',
        '|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|']
    for r in costs:
        lines.append(f"|{r['regime']}|{r['arm']}|{r['mean_U']:.6f}|{r['mean_quality_loss_U']:.6f}|{r['mean_distance_cost_U']:.6f}|{r['mean_refrigeration_cost_U']:.6f}|{r['mean_vehicles']:.3f}|{r['complete_reconstructions']}|{r['accepted_improvements']}|{r['acceptance_rate']:.4%}|{r['mean_reconstructions_per_s']:.3f}|{r['mean_improvement_U_per_s']:.4f}|")
    lines += ['', '接受率分母为预算内完整重建数，分子为除初解外的有效改善incumbent数。吞吐与改善量/秒包含在线初始化；wall60分母严格60秒，fixed32采用实际核心结束时间。改变移除集合会改变候选和评价工作量，fixed32不声称等候选数。', '',
        '## 调用及分阶段成本','', '|制度|臂|选择秒|前向同步秒|修复秒|在线独立审计秒|请求|cache hit|cache miss|初始化直接调用|前向|选择请求|',
        '|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|']
    for r in costs:
        lines.append(f"|{r['regime']}|{r['arm']}|{r['selection_s']:.6f}|{r['forward_sync_s']:.6f}|{r['repair_s']:.6f}|{r['audit_s']:.6f}|{r['route_requests']}|{r['cache_hit']}|{r['cache_miss']}|{r['direct_calls']}|{r['forwards']}|{r['selection_requests']}|")
    lines += ['', '分阶段计时为包含关系，不能逐列相加。选择日志、候选及有效incumbent原件分别位于`outputs/selections/`、`outputs/candidates/`和`outputs/cells/`；每轮重建完成与接受标记也保存在单元selection_records。固定次数ER保存100客户分布供核对，wall60只保存总负担及请求。阶段总表见`phase_costs.csv`。', '',
        '## 完整性与独立审计','',f"下载核验：{pull['status']}，{pull['files']}件输出；载荷执行身份：{identity['status']}，{identity['payload_files']}件。",
        f"独立审计：{audit['status'] if audit else 'MISSING'}，状态数{audit['required_states'] if audit else '缺失'}，路线复算{audit['independent_route_recomputations'] if audit else '缺失'}；金额/时间/品质字段最大绝对差{audit['max_absolute_error'] if audit else '缺失'}。",'',
        '必审集合为初解、全部计分incumbent、最终解与fixed32全部完整候选；覆盖、车辆、容量、时窗、等待、品质、回仓及金额使用既有独立评价器复算。wall60未接受候选保存但不冒称全部后审计；未重复执行全仓或全量路线重算。', '',
        '## 资源与实际时间','', f"CPU{plan['runtime']['cpu']}、线程1、共享GPU{plan['runtime']['gpu_index']}（{resource['gpu_name']}，{resource['gpu_uuid']}）；CPU型号{resource['cpu_model']}。单次准入通过={resource['passed']}。",
        f"本批作业北京时间{cost_summary['b02']['start_Beijing']}至{cost_summary['b02']['finish_Beijing']}；远端作业墙钟{cost_summary['b02']['remote_job_wall_s']:.3f}秒，工作器{cost_summary['b02']['worker_s']:.6f}秒。",
        f"加载/JIT/唯一预热{load['seconds'] if load else '缺失'}秒，独立后处理{audit['elapsed_s'] if audit else '缺失'}秒；核心越界总计{cost_summary['b02']['core_overrun_s']:.6f}秒，收尾审计{cost_summary['b02']['closing_audit_s']:.6f}秒。",'',
        f"本批test_11实测{test['seconds']:.6f}秒，1项通过；原11项只读继承。b01测试{b01['seconds']:.6f}秒及失败身份单列保留，未产生数值工作、不退款。部署/SSH时间原记录见transport_events.jsonl；零排队，零自动重试。",'',
        '共享GPU及RAM/RSS观测详见`analysis_summary.json`和`outputs/shared_resources.jsonl`，采样不是连续峰值；本工作器未记录自有GPU显存峰值，保留null。整卡负载和功率不能归为本任务能耗。依赖版本及后端见`outputs/load_and_warmup.json`。', '',
        '## 结论与边界','',
        ('全部预定条件通过；仅值得申请固定f0_r1的独立确认，本批结束，不自动执行。' if decision=='PROPOSE_FIXED_F0_R1_CONFIRMATION' else
         '至少一项原业务条件未通过，停止该ER配方；保留逐实例差异及负结果，不切换SR为事后主方法、不追加参数或种子。' if complete else
         '矩阵或审计不完整，收益判定NOT_COMPLETE；完整子集仅描述，缺失不填0。'),'',
        '仅支持一个固定骨干、四个历史可见fold0/train实例上的条件性机制观察。不是validation、未见几何泛化或正式检验。METHOD_FINAL、12份终点、16/5/4/4及全部旧STOP保持；六方法、108项和正式测试未启用，监控PAUSED，无提交推送。','',
        '## 已执行入口','', '```powershell',
        'python -B C-VRP_Cold-chainVehicleRoutingProblem/tools/economic_destroy_b02.py prepare',
        'python -B C-VRP_Cold-chainVehicleRoutingProblem/tools/economic_destroy_b02.py execute',
        'python -B C-VRP_Cold-chainVehicleRoutingProblem/tools/economic_destroy_b02.py pull',
        'python -B C-VRP_Cold-chainVehicleRoutingProblem/tools/economic_destroy_report.py', '```', '',
        'prepare/execute属于已用的一次性授权，不可再次运行。复查既有CSV、JSON和日志，无需重启搜索。']
    (OUT/'RESULTS.md').write_text('\n'.join(lines)+'\n',encoding='utf-8')
    print(json.dumps(dict(status=summary['status'],decision=decision,macro=macro,gates=gates),ensure_ascii=False))

if __name__=='__main__':report()
