"""Read-only phaseB artifact reconciliation and preregistered descriptive report."""
from collections import Counter, defaultdict
import csv
import datetime as dt
import json
import math
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from project_paths import EXTENSION_ROOT, WORKSPACE_ROOT

O = EXTENSION_ROOT / 'results/static_delivery/economic_shortlist_phaseB_20261024/b01'
PREP = WORKSPACE_ROOT / 'research/paper_preparation_20261023/economic_shortlist_phaseB_prepared_20261024'
CASES = ('r101','r201','rc101','rc201')
ARMS = ('H','D','E')


def read(path):
    return json.loads(path.read_text(encoding='utf-8'))


def save(path, value):
    with path.open('x', encoding='utf-8') as f:
        json.dump(value, f, ensure_ascii=False, indent=2, allow_nan=False)


def mean(values):
    return math.fsum(values)/len(values) if values else None


def write_csv(name, rows):
    if not rows:
        return
    with (O/name).open('x', encoding='utf-8-sig', newline='') as f:
        writer = csv.DictWriter(f, fieldnames=list(dict.fromkeys(k for r in rows for k in r)))
        writer.writeheader()
        for row in rows:
            writer.writerow({k: json.dumps(v) if isinstance(v,(list,dict)) else v for k,v in row.items()})


def main():
    plan = read(O/'execution.json')
    original = read(PREP/'EXECUTION_DRAFT.json')
    assert plan['cells'] == original['cells'] and plan['checkpoint'] == original['checkpoint']
    assert plan['continuation_criteria'] == original['continuation_criteria']
    assert plan['main_budget_unchanged'] == [16,5,4,4]
    verification = read(O/'download_verification.json')
    exit_code = verification['exit_code']
    expected = {c['unit_id']: c for c in plan['cells']}
    results = {}
    references = 0
    trajectory_candidates = 0
    for path in (O/'outputs/cells').glob('*.json'):
        result = read(path)
        unit = result['unit_id']
        assert unit in expected and unit not in results and result['cell'] == expected[unit]
        assert result['counts'].get('forward_attempts',0) == result['attempts']
        assert result['complete_reconstructions'] <= result['attempts']
        counts=result['counts']
        assert counts.get('total_route_requests',0) == counts.get('route_requests',0)+counts.get('direct_model_route_requests',0)
        if result['cell']['regime']=='fixed32' and result['status']=='COMPLETE':
            assert result['complete_reconstructions']==32
            assert all(e['status']=='NOT_REQUESTED' and e['incumbent'] is None for e in result['anytime'].values())
        for event in result['incumbents']:
            assert event['elapsed_s']<=result['cell']['seconds'] and event['score']['independently_audited']
            references+=1
        accepted=0
        candidate_count=0
        with path.with_suffix('.jsonl').open(encoding='utf-8') as stream:
            for line in stream:
                record=json.loads(line)
                if record['kind']=='candidate':
                    candidate_count+=1
                    if record['accepted']:
                        accepted+=1
                        assert record['acceptance_audit']['completed_s']<=result['cell']['seconds']
                        assert record['incumbent_admission_s']<=result['cell']['seconds']
        assert candidate_count==result['complete_reconstructions']
        assert accepted==result['improvements']
        trajectory_candidates+=candidate_count
        results[unit]=result

    missing=[unit for unit in expected if unit not in results]
    incomplete=[unit for unit,r in results.items() if r['status']!='COMPLETE']
    audit_path=O/'outputs/independent_verification.json'
    audit=read(audit_path) if audit_path.exists() else None
    admission_path=O/'outputs/resource_admission.json'
    admission=read(admission_path) if admission_path.exists() else None
    telemetry=[]
    resource_path=O/'outputs/shared_resources.jsonl'
    if resource_path.exists():
        with resource_path.open(encoding='utf-8') as stream:
            telemetry=[json.loads(line) for line in stream if line.strip()]
    cpu=plan['runtime']['logical_cpu'];uuid=plan['runtime']['gpu_uuid']
    resource_ok=bool(admission and telemetry and admission['gpu_uuid']==uuid and
                     admission['gpu_free_mib']>=5120 and admission['available_ram_gib']>=4 and admission['free_disk_gib']>=5)
    resource_deviations=[]
    for snapshot in [admission] + telemetry:
        if snapshot is None:
            continue
        if snapshot['gpu_uuid']!=uuid or any(p['affinity']!=[cpu] for p in snapshot['own_process_tree']):
            resource_deviations.append(snapshot)
    wrapper_path=O/'owned_tree_runtime_snapshot.json'
    wrapper=read(wrapper_path) if wrapper_path.exists() else None
    wrapper_ok=bool(wrapper and wrapper['processes'] and all(p['affinity']==[cpu] for p in wrapper['processes']))
    resource_ok=resource_ok and not resource_deviations and wrapper_ok
    complete=(exit_code==0 and not missing and not incomplete and len(results)==48 and
              audit is not None and audit['status']=='PASS_ALL_RETAINED_COMPLETE_STATES')
    worker_summary=read(O/'outputs/RESULTS.json') if (O/'outputs/RESULTS.json').exists() else None
    identity=read(O/'outputs/identity.json') if (O/'outputs/identity.json').exists() else None
    if identity:
        assert identity['checkpoint']==plan['checkpoint'] and identity['steps']==1440 and identity['optimizer_updates']==0
        assert identity['warmup_forwards']==1 and identity['inference_precision']=='highest'

    unit_rows=[]
    for cell in plan['cells']:
        result=results.get(cell['unit_id'])
        row={k:cell[k] for k in ('unit_id','case','search_seed','regime','arm','block','order')}
        if result is None:
            row.update(status='MISSING',final_U=None)
        else:
            row.update(status=result['status'],final_U=result['final']['net_benefit_U'],
                       **result['cost_decomposition'],attempts=result['attempts'],complete_reconstructions=result['complete_reconstructions'],
                       accepted_improvements=result['improvements'],acceptance_fraction=result['improvements']/result['complete_reconstructions'] if result['complete_reconstructions'] else None,
                       **result['counts'],**result['seconds'],**result['timing'])
            for endpoint in ('1','10','60'):
                e=result['anytime'][endpoint]
                row[f'U_{endpoint}s']=e['incumbent']['score']['net_benefit_U'] if e['incumbent'] else None
                row[f'status_{endpoint}s']=e['status']
        unit_rows.append(row)
    write_csv('per_unit.csv',unit_rows)
    method_rows=[]
    metrics=('final_U','quality_loss_value_U','distance_cost_U','refrigeration_cost_U','equivalent_loss_cost_U',
             'used_vehicles','minimum_quality','attempts','complete_reconstructions','accepted_improvements','acceptance_fraction',
             'forward_attempts','route_requests','direct_model_route_requests','total_route_requests','route_cache_hits','route_cache_misses',
             'top8_position_requests','singleton_requests','initialization_completed_s','total_measured_s','search_finished_s',
             'closing_audit_s','overrun_s','features_inclusive_nested_s','forward_transfer_sync_nested_s',
             'capacity_index_nested_s','E_baseline_summary_nested_s','score_sort_nested_s','route_call_envelope_nested_s','repair_inclusive_nested_s',
             'accept_audit_nested_s','reconstruction_inclusive_s')
    for regime in ('fixed32','wall60'):
        for arm in ARMS:
            rows=[r for r in unit_rows if r['regime']==regime and r['arm']==arm and r['status']=='COMPLETE']
            row=dict(regime=regime,arm=arm,complete_units=len(rows),expected_units=8)
            for metric in metrics:
                values=[r[metric] for r in rows if r.get(metric) is not None]
                row['mean_'+metric]=mean(values) if len(values)==8 else None
                row['observed_sum_'+metric]=math.fsum(values) if values else None
            method_rows.append(row)
    write_csv('per_regime_arm.csv',method_rows)

    differences=[];per_case=[]
    for regime in ('fixed32','wall60'):
        for case in CASES:
            for reference in ('H','D'):
                pairs=[]
                for seed in (1000,1001):
                    e=results.get(f'{case}_{seed}_{regime}_E');r=results.get(f'{case}_{seed}_{regime}_{reference}')
                    if not e or not r or e['status']!='COMPLETE' or r['status']!='COMPLETE':
                        continue
                    loss=r['final']['equivalent_loss_cost_U']
                    row=dict(regime=regime,case=case,search_seed=seed,reference=reference,
                             delta_U=e['final']['net_benefit_U']-r['final']['net_benefit_U'],
                             equivalent_loss_reduction_fraction=(loss-e['final']['equivalent_loss_cost_U'])/loss if loss>0 else None)
                    for key in ('quality_loss_value_U','distance_cost_U','refrigeration_cost_U','used_vehicles'):
                        row['delta_'+key]=e['cost_decomposition'][key]-r['cost_decomposition'][key]
                    differences.append(row);pairs.append(row)
                per_case.append(dict(regime=regime,case=case,reference=reference,paired_seeds=len(pairs),
                                     delta_U=mean([r['delta_U'] for r in pairs]) if len(pairs)==2 else None))
    write_csv('paired_differences.csv',differences)
    write_csv('per_case_differences.csv',per_case)
    macro={}
    for regime,reference in [('fixed32','H'),('wall60','H'),('wall60','D')]:
        rows=[r for r in per_case if r['regime']==regime and r['reference']==reference]
        values=[r['delta_U'] for r in rows if r['delta_U'] is not None]
        macro[regime+'_E_minus_'+reference]=mean(values) if len(values)==4 and complete else None
    positive_cases=sum(r['delta_U']>0 for r in per_case if r['regime']=='wall60' and r['reference']=='H' and r['delta_U'] is not None)
    gates=dict(complete_audited_and_scope_resource_compliant=bool(complete and resource_ok),
               fixed32_E_minus_H_ge_0=macro['fixed32_E_minus_H']>=0 if complete else None,
               wall60_E_minus_H_gt_1=macro['wall60_E_minus_H']>1 if complete else None,
               wall60_positive_cases_ge_3=positive_cases>=3 if complete else None,
               wall60_E_minus_D_gt_0=macro['wall60_E_minus_D']>0 if complete else None)
    if complete:
        assert worker_summary is not None
        for key,value in macro.items():
            assert abs(worker_summary['differences'][key]['mean_U']-value)<=1e-7
        assert worker_summary['gates']==gates
    totals=Counter()
    for result in results.values():
        totals.update(result['counts'])
    elapsed=None
    authorized_end_to_main_finish_s=None
    setup_to_main_start_s=None
    if (O/'started_utc.txt').exists() and (O/'finished_utc.txt').exists():
        start=dt.datetime.fromisoformat((O/'started_utc.txt').read_text().strip().replace('Z','+00:00'))
        finish=dt.datetime.fromisoformat((O/'finished_utc.txt').read_text().strip().replace('Z','+00:00'))
        elapsed=(finish-start).total_seconds()
        authorization=dt.datetime.fromisoformat(read(O/'authorization.json')['authorized_utc'])
        authorized_end_to_main_finish_s=(finish-authorization).total_seconds()
        setup_to_main_start_s=(start-authorization).total_seconds()
    summary=dict(status='COMPLETE' if complete else 'NOT_COMPLETE',exit_code=exit_code,
                 decision='WORTH_PROPOSING_FURTHER_VALIDATION' if complete and all(gates.values()) else 'STOP_PHASE_B_RULE' if complete else 'STOP_INCOMPLETE_NO_RETRY',
                 cells_saved=len(results),cells_complete=sum(r['status']=='COMPLETE' for r in results.values()),
                 missing=missing,incomplete=incomplete,primary_mean_E_minus_H_U=macro['wall60_E_minus_H'],
                 macro_differences=macro,positive_cases_wall60_E_H=positive_cases if complete else None,gates=gates,
                 scope_resource_compliant=resource_ok,resource_deviations=resource_deviations,
                 audit=audit,retained_candidate_records=trajectory_candidates,incumbent_references=references,
                 counters_from_saved_units=dict(totals),warmup_forwards=identity['warmup_forwards'] if identity else None,
                 total_forwards=totals['forward_attempts']+1 if complete else None,
                 shell_main_wall_s=elapsed,worker_phases=worker_summary.get('phases') if worker_summary else None,
                 authorized_end_to_main_finish_s=authorized_end_to_main_finish_s,
                 selection_pack_upload_import_preflight_to_main_start_s=setup_to_main_start_s,
                 worker_full_wall_s=worker_summary.get('full_wall_s') if worker_summary else None,
                 resource=dict(cpu=cpu,gpu_index=plan['runtime']['gpu_index'],gpu_uuid=uuid,admission=admission,
                               telemetry_samples=len(telemetry),shared_gpu_utilization_mean=mean([r['shared_gpu_utilization_percent'] for r in telemetry]),
                               gpu_free_min_mib=min((r['gpu_free_mib'] for r in telemetry),default=None),
                               main_process_sampled_peak_rss_mib=max((r['main_process_sampled_rss_mib'] for r in telemetry),default=None),
                               own_device_memory_peak_mib=None,wrapper_snapshot=str(wrapper_path.relative_to(O))),
                 versions=identity.get('versions') if identity else None,download_verification=verification,
                 validation_added=0,base_budget=[16,5,4,4],formal_test=False,monitor='PAUSED',retries=0,
                 stageA_checkpoint_only=True,repeat03_release_changed=False,next_experiment_authorized=False)
    save(O/'report_summary.json',summary)

    def fmt(v):return 'NA' if v is None else f'{v:+.6f}'
    method_table='\n'.join(f"|{r['regime']}|{r['arm']}|{r['complete_units']}/8|{fmt(r['mean_final_U'])}|{fmt(r['mean_quality_loss_value_U'])}|{fmt(r['mean_distance_cost_U'])}|{fmt(r['mean_refrigeration_cost_U'])}|{fmt(r['mean_used_vehicles'])}|" for r in method_rows)
    case_table='\n'.join(f"|{case}|"+'|'.join(fmt(next(r['delta_U'] for r in per_case if r['case']==case and r['regime']==g and r['reference']==a)) for g,a in [('fixed32','H'),('wall60','H'),('wall60','D')])+'|' for case in CASES)
    gate_table='\n'.join(f'|{k}|{v}|' for k,v in gates.items())
    work_table='\n'.join(f"|{r['regime']}|{r['arm']}|{fmt(r['observed_sum_complete_reconstructions'])}|{fmt(r['observed_sum_accepted_improvements'])}|{fmt(r['mean_acceptance_fraction'])}|{fmt(r['observed_sum_forward_attempts'])}|{fmt(r['observed_sum_total_route_requests'])}|{fmt(r['observed_sum_route_cache_hits'])}|{fmt(r['observed_sum_route_cache_misses'])}|" for r in method_rows)
    status_text='完整48项及独立复算完成' if complete else '矩阵未完成，主要指标NOT_COMPLETE；完整子集仅作描述'
    decision_text=('达到预定门槛，仅值得提出后续验证申请' if complete and all(gates.values()) else
                   '未达到预定继续门槛，本版经济排序候选停止' if complete else '本次停止；不自动重试或补齐')
    report=f'''# 经济短名单阶段B：完整重建与同墙钟比较

状态：**{summary['status']}**。{status_text}。{decision_text}。

唯一主要指标wall60 E−H：**{fmt(macro['wall60_E_minus_H'])} U**；fixed32 E−H为{fmt(macro['fixed32_E_minus_H'])} U，wall60 E−D为{fmt(macro['wall60_E_minus_D'])} U。

## 收益与费用

H为训练热图，D为新增距离排序，E为阶段A固定出库传播的经济近似。D不指历史方向网络模块。

|制度|排序|完成单元|净效益 U|品质价值损失 U|距离费 U|制冷费 U|车辆数|
|---|---|---|---:|---:|---:|---:|---:|
{method_table}

每行完整时先平均实例内两个搜索种子，再对四实例等权；没有按单元完成数重新加权。不完整组主均值NA。车辆数只报告，不参与目标。配对等价损失相对变化按参照正损失计算，见paired_differences.csv，不以总收入为分母。

|原实例|fixed32 E−H U|wall60 E−H U|wall60 E−D U|
|---|---:|---:|---:|
{case_table}

逐实例、种子和1/10/60秒见per_unit.csv；fixed32以32次终值计分，时间端点NOT_REQUESTED。完整候选及有效incumbent原路线见outputs/cells/。

## 预定继续条件

|条件|结果|
|---|---|
{gate_table}

本次只使用阶段A原dev09升级教师1440步权重、四个fold0/train原实例、搜索1000/1001和既定H/D/E顺序，固定top8、remove10及精确regret2。没有训练、验证调参或残余遗憾特例。

## 实际工作量与缓存

|制度|排序|完整重建合计|接受改善合计|单元接受率均值|搜索前向合计|总路线请求|缓存命中|缓存miss|
|---|---|---:|---:|---:|---:|---:|---:|---:|
{work_table}

三臂每次尝试均执行一次相同网络前向，D/E只计算自身排序，不能解释为无网络速度。路线请求包含task缓存接口命中及在线初解直接模型调用；后处理独立请求另列。相同重建次数和top8不表示等route调用或等FLOPs。全量调用分项、部分尝试和嵌套时间见per_unit.csv及report_summary.json。

## 审计、资源与完整成本

退出码{exit_code}；下载SHA证据为download_verification.json，核验{verification['files']}件输出。独立复算状态为{audit['status'] if audit else 'MISSING'}；保留候选记录{trajectory_candidates}、incumbent引用{references}。独立审计在全部搜索后执行，不反馈排序。

登记CPU{cpu}，共享GPU{plan['runtime']['gpu_index']}、UUID {uuid}；整自有树采样符合登记：{resource_ok}。父bash、timeout、worker实际亲和性见owned_tree_runtime_snapshot.json；连续采样见outputs/shared_resources.jsonl。资源准入仅一次，无等待队列、无停止其他任务。共享GPU负载均值{summary['resource']['shared_gpu_utilization_mean']}%，最小可用显存{summary['resource']['gpu_free_min_mib']} MiB，主进程采样RSS峰值{summary['resource']['main_process_sampled_peak_rss_mib']} MiB；自有显存峰值未测量，整卡利用率不是本任务能耗。

主shell墙钟{elapsed}秒；worker完整墙钟{summary['worker_full_wall_s']}秒，预检、加载/JIT一次预热、fixed32/wall60核心、收尾、独立审计和其他进程余量分别保留于report_summary.json的worker_phases。嵌套修复/前向/路线包围时间不能相加；初始化及接受前审计在核心计时内，越界不计成绩。单次预热与搜索前向分开；完整运行时含预热总前向为{summary['total_forwards']}。

从专项登记至主作业结束的端到端墙钟为{authorized_end_to_main_finish_s}秒，其中设备选择、打包上传及导入预检到主启动合计{setup_to_main_start_s}秒；它不是纯预检或纯CPU用时。服务端日期记录为整秒精度，端到端值不表示毫秒级时钟同步证明。

缺失单元：{missing}。失败/未完成单元：{incomplete}。原失败日志及未启动清单保持；缺失不填0。

## 证据范围与结束状态

这是单个dev09权重、已见R/RC训练实例的机制比较；不支持未见空间泛化，也不代表锁定基础适配12权重上的验证收益。未替换METHOD_FINAL，未开启108项、正式种子或outer-test。基础预算16/5/4/4不变，新增validation配置0；监控PAUSED，无提交推送。完成后停止，不自动追加评分、种子、训练或性能矩阵。

E选位不使用神经热图，统一前向只用于匹配计算流程；因此经济排序的收益不能解释为学习贡献增强，也不是新学习价值头或去网络部署速度证据。本批没有ALNS/VNS单元，不与其他批次成绩拼接强基线排名。

远端专项导入预检一次、36项无数据测试通过并受120秒保护，其独立实测耗时未记录；worker_phases中的preflight_s是工作器内布局及唯一容量准入阶段。上传、打包与只读回收/本地报告不属于新路由实验，未冒充核心求解时间。

复查文件：report_summary.json、per_unit.csv、per_regime_arm.csv、per_case_differences.csv、paired_differences.csv、outputs/independent_verification.json、payload_identity.json及原始run.log。

本批已执行命令：

```powershell
python -B C-VRP_Cold-chainVehicleRoutingProblem/tools/economic_phaseB_study.py execute
python -B C-VRP_Cold-chainVehicleRoutingProblem/tools/economic_phaseB_study.py status
python -B C-VRP_Cold-chainVehicleRoutingProblem/tools/economic_phaseB_study.py pull
python -B C-VRP_Cold-chainVehicleRoutingProblem/tools/report_economic_phaseB.py
```

execute已经使用，不能重跑；报告入口只读原结果，不触发模型、路由搜索或评价器。
'''
    with (O/'RESULTS.md').open('x',encoding='utf-8') as f:f.write(report)
    print(json.dumps(dict(status=summary['status'],decision=summary['decision'],primary_delta_U=summary['primary_mean_E_minus_H_U'],gates=gates),ensure_ascii=False))


if __name__=='__main__':
    main()
