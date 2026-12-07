"""Summarize the independent vectorized-v2 panel without model or route execution."""
import csv
import datetime
import hashlib
import json
from pathlib import Path
import sys
import zipfile

E = Path(__file__).resolve().parents[1]
ROOT = E.parent
OUT = E/'results/static_delivery/action_utility_calibration_20261024/t3_vectorized_v2_01'
sys.path.insert(0,str(E/'scripts/static_profit'))
from action_calibration_search import CASES, ARMS, matrix, summary


def read(p):
    return json.loads(p.read_text(encoding='utf-8'))


def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


def write_json(path, data):
    with path.open('x',encoding='utf-8') as f:
        json.dump(data,f,ensure_ascii=False,indent=2,allow_nan=False)


def table(path, rows):
    if not rows:
        return
    with path.open('x',encoding='utf-8-sig',newline='') as f:
        writer=csv.DictWriter(f,fieldnames=list(rows[0]))
        writer.writeheader();writer.writerows(rows)


def mean(values):
    values=list(values)
    return sum(values)/len(values) if values else None


def update_entries(text):
    for path in (E/'项目当前状态.md', E/'scripts/static_profit/README.md', E/'docs/文档索引与版本状态.md'):
        path.write_text(text+'\n\n'+path.read_text(encoding='utf-8'),encoding='utf-8')


def report():
    receipt=read(OUT/'download_verification.json')
    pins=read(OUT/'postrun_identity.json')
    completion=read(OUT/'outputs/completion.json')
    plan=read(OUT/'execution.json')
    files=read(OUT/'output_manifest.json')
    if any(sha(OUT/name)!=digest for name,digest in files.items()):
        raise ValueError('downloaded output differs from original manifest')
    saved_results=[read(p) for p in (OUT/'outputs/cells').glob('*.json')]
    results=[r for r in saved_results if r.get('final') is not None and not r.get('failure')
             and r.get('selected_incumbent_in_budget')]
    results.sort(key=lambda r:next(i for i,c in enumerate(matrix()) if c['id']==r['id']))
    audit_path=OUT/'outputs/independent_verification.json'
    audit=read(audit_path) if audit_path.exists() else None
    partial_path=OUT/'postprocessing_partial_audit/verification.json'
    partial=read(partial_path) if partial_path.exists() else None
    resources=read(OUT/'outputs/resource_admission.json') if (OUT/'outputs/resource_admission.json').exists() else None
    complete=(receipt['status']=='PASS_SHA' and receipt['exit']==0 and pins['status']=='PASS'
        and completion['status']=='COMPLETE' and len(results)==64 and audit is not None
        and audit['status']=='PASS_REQUIRED_STATES' and resources is not None and resources['passed'])
    computed=summary(results,bool(audit and audit['status']=='PASS_REQUIRED_STATES'),bool(resources and resources['passed']))
    if complete:
        if computed!=read(OUT/'outputs/RESULTS.json'):
            raise ValueError('local and original summary differ')
    else:
        computed.update(status='NOT_COMPLETE',decision='NOT_COMPLETE')
    cost=read(E/'configs/static_delivery/publication_model_v1.json')['money']['distance_U_per_km']
    units=[]
    for r in results:
        final=r['final'] or {}
        row={k:r[k] for k in ('id','case','seed','regime','arm','status')}
        row.update(U=final.get('net_benefit_U'),quality_loss_U=final.get('quality_loss_value_U'),
            distance_U=cost*final['distance_km'] if 'distance_km' in final else None,
            refrigeration_U=final.get('refrigeration_cost_U'),vehicles=final.get('used_vehicles'),
            equivalent_loss_U=final.get('equivalent_loss_cost_U'),
            initial_U=r['initial']['net_benefit_U'] if r['initial'] else None,
            completed=r['completed_reconstructions_in_budget'],
            returned=r['counts'].get('complete_reconstructions_returned',0),
            forwards=r['counts'].get('forward_attempts',0),
            accepted=max(0,len(r['history'])-1),
            acceptance_rate=max(0,len(r['history'])-1)/max(1,r['counts'].get('complete_reconstructions_returned',0)),
            route_requests=r['route_requests_in_cell'],
            cache_hit=r['counts'].get('cache_hit',0),cache_miss=r['counts'].get('cache_miss',0),
            ranked_positions=r['operator_counts'].get('ranked_positions',0),
            exact_positions=r['operator_counts'].get('exact_positions',0),
            online_independent_routes=r['counts'].get('online_independent_routes',0),
            initialization_s=r['timing']['initialization_s'],
            task_loading_s=r['task_loading_s'],core_measured_s=r['timing']['search_finished_s'],
            closing_audit_s=r['timing']['closing_audit_s'],overrun_s=r['timing']['search_overrun_s'],
            total_s=r['timing']['total_measured_s'],
            ranking_s=r['phase_seconds'].get('feature_summary_score_sort_s',0),
            features_s=r['phase_seconds'].get('neural_input_s',0),
            forward_sync_logprob_s=r['phase_seconds'].get('forward_sync_logprob_s',0),
            repair_inclusive_s=r['phase_seconds'].get('repair_inclusive_s',0),
            independent_audit_s=r['phase_seconds'].get('online_independent_audit_s',0),
            online_output_s=r['phase_seconds'].get('online_output_s',0),
            reconstructions_per_s=r['completed_reconstructions_in_budget']/r['timing']['search_finished_s'])
        row['improvement_per_s']=(row['U']-row['initial_U'])/row['core_measured_s'] if row['U'] is not None and row['initial_U'] is not None else None
        for endpoint in (1,10,60):
            event=r['anytime'][str(endpoint)]['incumbent']
            row[f'U_{endpoint}s']=event['score']['net_benefit_U'] if event else None
        units.append(row)
    table(OUT/'per_unit.csv',units)
    paired=[]
    keyed={(r['regime'],r['case'],r['seed'],r['arm']):r for r in units}
    for regime in ('fixed32','wall60'):
        for case in CASES:
            for seed in (1002,1003):
                for control in ('B','N','A'):
                    candidate=keyed.get((regime,case,seed,'C'));base=keyed.get((regime,case,seed,control))
                    row=dict(regime=regime,case=case,seed=seed,comparison='C-'+control,complete=bool(candidate and base))
                    for key in ('U','quality_loss_U','distance_U','refrigeration_U','vehicles','completed','ranking_s'):
                        row['delta_'+key]=candidate[key]-base[key] if candidate and base else None
                    row['equivalent_loss_relative_change']=(candidate['equivalent_loss_U']-base['equivalent_loss_U'])/base['equivalent_loss_U'] if candidate and base and base['equivalent_loss_U']>0 else None
                    paired.append(row)
    table(OUT/'paired_differences.csv',paired)
    complete_ids={r['id'] for r in results}
    trace_ids={p.stem for p in (OUT/'outputs/candidates').glob('*.jsonl')}
    status_rows=[]
    for cell in matrix():
        status_rows.append(dict(id=cell['id'],case=cell['case'],seed=cell['seed'],regime=cell['regime'],arm=cell['arm'],
            status='COMPLETE' if cell['id'] in complete_ids else 'FAILED_NO_TERMINAL_RESULT' if cell['id'] in trace_ids else 'NOT_STARTED'))
    table(OUT/'matrix_status.csv',status_rows)
    per_case=[]
    for regime in ('fixed32','wall60'):
        for case in CASES:
            row=dict(regime=regime,case=case)
            arm_rows={a:[r for r in units if (r['regime'],r['case'],r['arm'])==(regime,case,a)] for a in ARMS}
            for arm in ARMS:
                row[arm+'_n']=len(arm_rows[arm])
                row[arm+'_U']=mean(r['U'] for r in arm_rows[arm]) if len(arm_rows[arm])==2 else None
                for name in ('quality_loss_U','distance_U','refrigeration_U','vehicles','completed','ranking_s'):
                    row[arm+'_'+name]=mean(r[name] for r in arm_rows[arm]) if len(arm_rows[arm])==2 else None
            for arm in ('B','N','A'):
                row['C_minus_'+arm+'_U']=row['C_U']-row[arm+'_U'] if row['C_U'] is not None and row[arm+'_U'] is not None else None
            per_case.append(row)
    table(OUT/'per_case.csv',per_case)
    observations=[]
    load=OUT/'outputs/shared_resources.jsonl'
    if load.exists():
        observations=[json.loads(line) for line in load.read_text().splitlines()]
    resource_summary=dict(samples=len(observations),cpu=plan['runtime']['cpu'],gpu_index=plan['runtime']['gpu_index'],
        gpu_uuid=plan['runtime']['gpu_uuid'], admission=resources,
        own_sampled_peak_rss_mib=max((r['main_process_sampled_rss_mib'] for r in observations),default=None),
        own_gpu_peak_mib=None,
        shared_gpu_utilization_min=min((r['shared_gpu_utilization_percent'] for r in observations),default=None),
        shared_gpu_utilization_mean=mean(r['shared_gpu_utilization_percent'] for r in observations),
        shared_gpu_utilization_max=max((r['shared_gpu_utilization_percent'] for r in observations),default=None),
        shared_free_vram_min_mib=min((r['gpu_free_mib'] for r in observations),default=None),
        all_observed_owned_process_affinity_correct=all(p['affinity']==[plan['runtime']['cpu']]
            for r in observations for p in r['own_process_tree']),
        energy_measured=False,source='outputs/shared_resources.jsonl; device utilization is shared')
    load_path=OUT/'outputs/load_and_warmup.json'
    loaded=read(load_path) if load_path.exists() else None
    measured=dict(job_total_s=completion.get('total_measured_s'),loading_JIT_one_warmup=loaded,
        sum_cell_total_s=sum(r['total_s'] for r in units),sum_cell_core_s=sum(r['core_measured_s'] for r in units),
        sum_closing_audit_s=sum(r['closing_audit_s'] for r in units),
        sum_overrun_s=sum(r['overrun_s'] for r in units),independent_post_s=audit.get('elapsed_s') if audit else None,
        deployment_separate='transport_events.jsonl',
        warmup_forwards=loaded['warmup_forwards'] if loaded else None,
        forward_attempts=completion.get('forward_attempts'),search_forwards=completion.get('search_forwards'),
        online_route_requests=completion.get('online_route_requests'),all_route_requests=completion.get('all_route_requests'))
    if measured['search_forwards'] is None and loaded and completion.get('forward_attempts') is not None:
        measured['search_forwards']=completion['forward_attempts']-loaded['warmup_forwards']
    measured['partial_postprocess']=partial
    old_root=E/'results/static_delivery/action_utility_calibration_20261024/t3_01'
    old_completion=read(old_root/'outputs/completion.json')
    old_audit=read(old_root/'postprocessing_partial_audit/verification.json')
    measured['historical_t3_01']=dict(status='NOT_COMPLETE',completed_cells=7,
        failed=1,not_started=56,main_s=old_completion['total_measured_s'],
        partial_post_s=old_audit['elapsed_s'],forwards=old_completion['forward_attempts'],
        route_requests_including_post=old_audit['total_route_requests_including_failed_main_and_post'],
        results_merged=False,refund=False)
    start_path,end_path=OUT/'started_utc.txt',OUT/'finished_utc.txt'
    if start_path.exists() and end_path.exists():
        began=datetime.datetime.fromisoformat(start_path.read_text().strip().replace('Z','+00:00'))
        ended=datetime.datetime.fromisoformat(end_path.read_text().strip().replace('Z','+00:00'))
        measured['outer_process_wall_s']=(ended-began).total_seconds()
    quota_check=dict(status='PASS',cell_limit=3000000,online_limit=90000000,total_limit=92000000,
        post_limit=1600000,all_saved_cells_reconciled=True)
    for r in saved_results:
        q=r['quota'];counts=r['counts']
        if counts.get('route_requests',0)+counts.get('direct_model_requests',0)+counts.get('online_independent_routes',0)!=r['route_requests_in_cell']:
            raise ValueError('cell request categories fail conservation')
        if q['cell_core_requests']>2999800 or q['cell_closing_requests']>200 or q['cell_requests']>3000000:
            raise ValueError('cell pool exceeds approved limits')
    q=completion.get('quota')
    if q:
        if q['online_requests']!=q['core_requests']+q['closing_requests'] or q['total_requests']!=q['online_requests']+q['post_requests']:
            raise ValueError('global request categories fail conservation')
        if q['core_requests']>89987200 or q['closing_requests']>12800 or q['online_requests']>90000000 or q['total_requests']>92000000 or q['post_requests']>1600000:
            raise ValueError('global pools exceed approved limits')
        quota_check['final']=q
        if complete and q['post_requests']!=2*audit['independent_route_recomputations']:
            raise ValueError('post comparison/independent request total mismatch')
    write_json(OUT/'report_summary.json',dict(**computed,main_complete=complete,
        completion=completion,audit=audit,partial_audit=partial,resources=resource_summary,cost=measured,
        quota_conservation=quota_check,observed_old_partial_results=True,old_results_merged=False,
        checkpoint=plan['checkpoint'],parameters_sha256=plan['parameters_sha256'],
        budget_unchanged=[16,5,4,4],new_validation=0,formal_tests=False,monitor='PAUSED'))
    lines=['# 动作收益校准NumPy修订版v2：64项训练集机制验证','',
        f"状态：**{computed['decision']}**。实际结果{len(results)}/64项；主退出码{receipt['exit']}。",'',
        '固定f0_r0、seed2000、1440步终点；C/N/A只读继承t2_02的十二份留一实例参数及标准化统计。B为基础热图排序，C为真实标签校准，N为打乱标签校准，A为去H校准。无重新拟合、网络训练或权重选择。C/N/A使用批量特征，加载时准备参数数组，精确检查和搜索策略保持。','',
        '## 净效益与一次性判定','',
        '|制度|实例|B U|C U|N U|A U|C−B U|C−N U|C−A U|',
        '|---|---|---:|---:|---:|---:|---:|---:|---:|']
    fmt=lambda v:'缺失' if v is None else f'{v:.6f}'
    for r in per_case:
        lines.append('|'+ '|'.join([r['regime'],r['case']]+[fmt(r[k]) for k in ('B_U','C_U','N_U','A_U','C_minus_B_U','C_minus_N_U','C_minus_A_U')])+'|')
    if not complete:
        lines+=['','完整矩阵主要指标与继续／停止门槛均为NOT_COMPLETE；不以七个完成单元或单个搜索种子代替四实例等权比较。', '',
            f"失败或缺失原因：{completion.get('first_failure') or completion.get('error')}。已完成{len(results)}项，其余启动／缺失身份见matrix_status.csv。缺失不填0。",'',
            '核心结束前的history、计数、截止资格及首次失败原因保存于outputs/diagnostics；收尾不得恢复搜索或补造有效终点。', '',
            '|已完成单元|净效益U|完整重建数|接受改善数|','|---|---:|---:|---:|']
        lines += [f"|{r['id']}|{r['U']:.6f}|{r['completed']}|{r['accepted']}|" for r in units]
        fixed=[r for r in units if r['regime']=='fixed32']
        if len(fixed)==4:
            values={r['arm']:r['U'] for r in fixed}
            lines+=['',f"仅r101／seed1002的fixed32描述：C−B={values['C']-values['B']:.6f}U，C−N={values['C']-values['N']:.6f}U，C−A={values['C']-values['A']:.6f}U。这不是预登记四实例／两种子均值，不能作准入证据。"]
    if complete:
        lines+=['','先平均实例内两个搜索种子，再等权平均四实例。', '',
            '|制度|C−B U|C−N U|C−A U|','|---|---:|---:|---:|']
        for regime in ('fixed32','wall60'):
            v=computed['aggregate'][regime]
            lines.append('|'+regime+'|'+'|'.join(f"{v['C']-v[a]:.6f}" for a in ('B','N','A'))+'|')
        lines+=['',f"wall60改善实例：{computed['improved_cases']}/4；C/B完整重建数均值之比：{computed['throughput_C_B']:.6f}；C/B特征摘要＋评分排序单元平均耗时之比：{computed['ranking_C_B']:.6f}。",'',
            '|预登记门槛|满足|','|---|---|']
        lines += [f'|{name}|{passed}|' for name,passed in computed['gates'].items()]
        failed_gates=[name for name,passed in computed['gates'].items() if not passed]
        lines += ['', '未满足的原门槛：'+('、'.join(failed_gates) if failed_gates else '无')+'。']
        if failed_gates:
            lines += ['', '按原一次性规则停止本五维校准配方，不追加种子、参数、特征或训练补救。平均收益增加不替代实例稳定性、吞吐和排序开销门槛；该停止不等于MASKCO整体优化项目收口。']
    lines+=['','## 成本、计数与独立核验','',
        f"主作业墙钟：{completion.get('total_measured_s')}秒；已保存完整单元实测合计：{measured['sum_cell_total_s']:.3f}秒；完整单元收尾独立审计：{measured['sum_closing_audit_s']:.3f}秒；完整单元核心越界合计：{measured['sum_overrun_s']:.3f}秒。",'',
        f"实际前向尝试：{completion.get('forward_attempts')}，含唯一一次预热；搜索前向：{measured['search_forwards']}；在线路线请求：{completion.get('online_route_requests')}。原主进程记录全部路线请求：{completion.get('all_route_requests')}。",'',
        f"独立后处理：{audit['status'] if audit else '缺失'}；完整状态{audit['required_states'] if audit else '缺失'}，路线复算{audit['independent_route_recomputations'] if audit else '缺失'}。",'',
        f"下载{receipt['files']}件输出逐件SHA通过；执行载荷身份{pins['status']}，共{pins['payload_files']}件。",'',
        '每个单元有独立路线缓存。原搜索循环、移除随机流、singleton、遗憾计算、精确评价、平分和严格改善接受保持；位置评分在独立子类中替换。所有完整候选在线落盘；计分incumbent须在预算内完成独立审计及在线输出。规定的T4集合为全部初解、有效incumbent、最终解和fixed32完整候选，其余wall60未接受候选保留在线记录。', '',
        f"在线／收尾／后处理额度分类守恒：{quota_check['status']}；最终分类见机器汇总quota_conservation。旧t3_01仍为NOT_COMPLETE：主执行{old_completion['total_measured_s']:.3f}秒、部分后处理{old_audit['elapsed_s']:.3f}秒、前向{old_completion['forward_attempts']}次、路线请求{old_audit['total_route_requests_including_failed_main_and_post']}次。该历史成本不退款，成绩不混入新比较。",'',
        '收益、品质损失、距离费、制冷费、车辆数及1/10/60秒端点见[逐单元表](per_unit.csv)；两搜索种子的实例内平均及成本差见[逐实例表](per_case.csv)；逐种子对照的金额、车辆和成本差见[配对差额](paired_differences.csv)。调用、缓存、接受次数及各项耗时同表。repair包含排序，评价包含路线调用，分项存在包含关系，不能直接相加当独占时间。','',
        '## 资源与推断范围','',
        f"CPU{plan['runtime']['cpu']}、线程1，共享GPU{plan['runtime']['gpu_index']}，UUID `{plan['runtime']['gpu_uuid']}`。资源样本{len(observations)}条；已观测自有作业树单CPU亲和性：{resource_summary['all_observed_owned_process_affinity_correct']}。峰值RSS为采样值，任务独占显存峰值未测量；整卡共享利用率不能解释为本任务利用率或能耗。完整资源、依赖版本和加载/JIT见[机器可读汇总](report_summary.json)。",'',
        '四个实例均为历史可见fold0/train原实例；每个目标实例的校准器只用其余三实例拟合，但神经基础检查点及开发过程已见训练几何。t3_01的七项及失败部分结果已经观察；本批按批准的原配方、门槛、种子和顺序完整新执行，未混入旧成绩。结果是固定检查点、固定留一映射下的条件性机制观察。搜索种子不是独立实例。未访问validation或正式测试，不能由此宣称未见实例泛化、独立改进优越性或相对ALNS/DeepACO优势。','',
        '本轮结束，不自动启动比较或追加试验。METHOD_FINAL、十二份神经终点、预算16/5/4/4及既有STOP不变；监控PAUSED，CPU资格、108项及正式测试保持关闭。','',
        '## 复查入口','',
        '已执行：`python -B C-VRP_Cold-chainVehicleRoutingProblem/tools/action_calibration_v2_study.py execute`。',
        '已执行：`python -B C-VRP_Cold-chainVehicleRoutingProblem/tools/action_calibration_v2_study.py pull`。',
        '原顺序和上限：`execution.json`；访问范围：`scope.json`；载荷身份：`payload_manifest.json`；原日志：`run.log`；原结果：`outputs/cells/`；轨迹：`outputs/candidates/`；独立详细复算：`outputs/independent_routes.jsonl`。']
    if partial:
        lines+=['','## 已保存原件的独立后处理','',
            f"状态`{partial['status']}`：{partial['archived_required_states']}个去重完整状态、{partial['independent_route_recomputations']}次独立路线复算通过，最大绝对差{partial['max_absolute_error']:.12g}；独立核验耗时{partial['elapsed_s']:.6f}秒。",'',
            f"该后处理在本地Windows的CPU3／线程1完成，无GPU、前向、搜索或新候选。额外请求{partial['post_requests']}，连同失败主作业共{partial['total_route_requests_including_failed_main_and_post']}次，沿用原32000000上限。",'',
            '覆盖七个完整单元的初解、有效incumbent和终点、全部已保存fixed32完整候选，以及失败单元已归档的独立审计offer。后者只核对硬约束与金额，不恢复缺失的截止资格。后处理不将主作业改为成功，也不补齐缺失矩阵。', '',
            '详细逐路线时间、连续等待、品质、回仓和金额见`postprocessing_partial_audit/independent_routes.jsonl`，身份及范围见`verification.json`。']
    (OUT/'RESULTS.md').write_text('\n'.join(lines)+'\n',encoding='utf-8')
    state_path=OUT/'current_run_state.json'
    state=read(state_path) if state_path.exists() else {}
    state.update(status=computed['status'],decision=computed['decision'],completed_cells=len(results),
        reported_once=True,monitor='PAUSED',automatic_retry=False,followup_started=False,
        independent_audit=audit['status'] if audit else None,
        updated_utc=datetime.datetime.now(datetime.timezone.utc).isoformat())
    state_path.write_text(json.dumps(state,ensure_ascii=False,indent=2),encoding='utf-8')
    originals=[p for p in OUT.rglob('*') if p.is_file() and p.name not in ('archive.zip','archive_manifest.json','archive_identity.json')]
    manifest={p.relative_to(OUT).as_posix():sha(p) for p in originals}
    write_json(OUT/'archive_manifest.json',manifest)
    with zipfile.ZipFile(OUT/'archive.zip','x',zipfile.ZIP_DEFLATED) as archive:
        for name in manifest:archive.write(OUT/name,name)
        archive.write(OUT/'archive_manifest.json','archive_manifest.json')
    with zipfile.ZipFile(OUT/'archive.zip') as archive:
        if any(hashlib.sha256(archive.read(name)).hexdigest()!=digest for name,digest in manifest.items()):
            raise ValueError('archive member SHA mismatch')
    write_json(OUT/'archive_identity.json',dict(status='PASS_MEMBER_SHA',members=len(manifest),
        sha256=sha(OUT/'archive.zip'),UTC=datetime.datetime.now(datetime.timezone.utc).isoformat()))
    update_entries('> **动作收益校准NumPy修订版v2已结束：'+computed['decision']+'。** 实际'+str(len(results))+
        '/64项，原日志、逐单元成本、调用和独立核验见[完整报告]('+str(OUT/'RESULTS.md').replace('\\','/')+
        ')。本轮停止，不自动追加。METHOD_FINAL、12份终点、预算16/5/4/4和既有STOP不变；新validation为0，监控PAUSED，正式测试、CPU资格、108项关闭。下方执行中状态为历史记录。')
    print(json.dumps(dict(status=computed['status'],decision=computed['decision'],cells=len(results),
        result=str(OUT/'RESULTS.md'),archive_members=len(manifest)),ensure_ascii=False))


if __name__=='__main__':
    report()
