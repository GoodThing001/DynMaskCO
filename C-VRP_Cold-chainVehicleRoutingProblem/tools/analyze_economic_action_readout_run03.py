"""Verify run03 endpoints and archived-action decisions without model or route calls."""
import csv
import json
from pathlib import Path
import statistics
import sys
import datetime

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from project_paths import EXTENSION_ROOT as E, WORKSPACE_ROOT as ROOT

LOCAL = E / 'results/static_delivery/economic_action_readout_20261025/run03'
CASES = ('r101','r201','rc101','rc201')
ARMS = ('B','Q','T','S')


def read(path):
    return json.loads(Path(path).read_text(encoding='utf-8-sig'))


def save(path, value):
    with Path(path).open('x', encoding='utf-8') as stream:
        json.dump(value,stream,ensure_ascii=False,indent=2,allow_nan=False)


def table(path, rows):
    if not rows:return
    fields=list(dict.fromkeys(key for row in rows for key in row))
    with Path(path).open('x',encoding='utf-8-sig',newline='') as stream:
        writer=csv.DictWriter(stream,fieldnames=fields);writer.writeheader();writer.writerows(rows)


def check_p1(plan, destination):
    p1=LOCAL/'outputs/P1'
    if not (p1/'completion.json').exists():return None
    complete=read(p1/'completion.json');catalog=read(p1/'head_catalog.json')
    rows=read(p1/'per_action_set.json')
    source=ROOT/'research/paper_preparation_20261023/economic_shortlist_diagnostic_20261024/outputs/positions.csv'
    actions={}
    with source.open(encoding='utf-8-sig',newline='') as stream:
        for raw in csv.DictReader(stream):
            key=(raw['context'],int(raw['customer']))
            row=dict(raw,route_id=int(raw['route_id']),position=int(raw['position']),feasible=raw['feasible']=='True',
                     delta_U=float(raw['delta_U']) if raw['delta_U'] else None)
            actions.setdefault(key,[]).append(row)
    contexts={r['id']:r for r in plan['contexts']}
    heads=[]
    for head in catalog:
        file=p1/'heads'/head['id']/'parameters.npz'
        with np.load(file,allow_pickle=False) as data:
            if set(data.files)!={'query_kernel','key_kernel'} or any(data[k].shape!=(256,256) or data[k].dtype!=np.float32 or not np.isfinite(data[k]).all() for k in data.files):
                raise ValueError('invalid final head parameters')
        group=head['label_train_group'];expected={c['id'] for c in plan['contexts'] if ('RC' if c['case'].startswith('rc') else 'R')==group}
        counts={key:head['order'].count(key) for key in set(head['order'])}
        lines=[json.loads(line) for line in (file.parent/'training.jsonl').read_text(encoding='utf-8').splitlines()]
        if head['steps']!=600 or set(head['training_contexts'])!=expected or set(counts)!=expected or set(counts.values())!={75} or [r['step'] for r in lines]!=list(range(1,601)):
            raise ValueError('head training identity/order/update count mismatch')
        if [r['context'] for r in lines]!=head['order']:
            raise ValueError('actual training order differs')
        heads.append(dict(id=head['id'],train_group=group,eval_group=head['label_eval_group'],updates=600,
            parameters=131072,seconds=head['seconds'],parameter_path=file.relative_to(ROOT).as_posix()))
    if len(heads)!=6:raise ValueError('six final heads required')
    inherited = LOCAL.parent/'run01/outputs/P1'
    reuse = read(p1/'cache_reuse_verification.json')
    extraction=[json.loads(line) for line in (inherited/'cache_extraction.jsonl').read_text(encoding='utf-8').splitlines()]
    if [r['context'] for r in extraction]!=[r['id'] for r in plan['contexts']] or [r['full_forward_number'] for r in extraction]!=list(range(1,17)):
        raise ValueError('inherited original extraction identity differs')
    if complete['full_forwards']!=0 or complete['inherited_full_forwards']!=16 or complete['historical_run01_end_digest_audit'] is not False:
        raise ValueError('cached P1 must add zero backbone forwards without retroactive historical audit')
    if complete['frozen_digest_after'] is not None or complete['frozen_digest_before']!=reuse['parameter_digest']:
        raise ValueError('P1 should train heads only without instantiating the frozen backbone')
    if reuse['status']!='PASS_READONLY_CACHE_REUSE' or reuse['contexts']!=16:
        raise ValueError('actual source cache reuse verification incomplete')
    differences=[];maximum=0.
    for metric in rows:
        key=(metric['context'],metric['customer']); available=actions[key]
        positions={(r['route_id'],r['position']):r for r in available if r['kind']=='existing'}
        singles=[r for r in available if r['kind']=='singleton' and r['feasible']]
        feasible=[r for r in positions.values() if r['feasible']]
        chosen=[positions[tuple(position)] for position in metric['shortlists'] if positions[tuple(position)]['feasible']]
        oracle=max((r['delta_U'] for r in feasible+singles))
        shortlist=max((r['delta_U'] for r in chosen+singles))
        expected=max(0.,oracle-shortlist)
        error=abs(expected-metric['action_regret_U']);maximum=max(maximum,error)
        if error>1e-7 or metric['no_feasible_shortlist'] != (len(chosen)==0) or metric['feasible_top8']!=len(chosen):
            raise ValueError('archived-action metric mismatch')
        if metric['arm']!='B':
            actual_group='RC' if metric['case'].startswith('rc') else 'R'
            role='fit' if metric['head_train_group']==actual_group else 'heldout'
            if metric['label_role']!=role:raise ValueError('head label role mismatch')
        winner=min(chosen+singles,key=lambda r:(-r['delta_U'],r['route_id'],r['position']))
        differences.append(dict(context=key[0],case=metric['case'],customer=key[1],arm=metric['arm'],head=metric['head'],
            role=metric.get('label_role','fixed_B'),action_regret_U=expected,
            selected_kind=winner['kind'],selected_route=winner['route_id'],selected_position=winner['position'],
            selected_delta_U=winner['delta_U'],
            delta_quality_loss_U=float(winner['delta_quality_loss_U']),delta_distance_U=float(winner['delta_distance_cost_U']),
            delta_refrigeration_U=float(winner['delta_refrigeration_U'])))
    per_case={}
    for case in CASES:
        per_case[case]={}
        for arm in ARMS:
            selected=[r for r in rows if r['case']==case and r['arm']==arm and (arm=='B' or r['label_role']=='heldout')]
            if len(selected)!=40 or len({r['context'] for r in selected})!=4:raise ValueError('heldout panel incomplete')
            per_case[case][arm]=dict(action_regret_U=statistics.mean(r['action_regret_U'] for r in selected),
                no_feasible_shortlist=sum(r['no_feasible_shortlist'] for r in selected))
    macro={arm:statistics.mean(per_case[c][arm]['action_regret_U'] for c in CASES) for arm in ARMS}
    improved=sum(per_case[c]['T']['action_regret_U']<per_case[c]['B']['action_regret_U'] for c in CASES)
    gates=dict(identity=read(p1/'identity_readout_checks.json')['passed'],
        reduction_25_percent=macro['B']>0 and macro['T']<=.75*macro['B'],improved_cases=improved>=3,
        no_case_increase=all(per_case[c]['T']['action_regret_U']<=per_case[c]['B']['action_regret_U'] for c in CASES),
        beats_Q=macro['T']<macro['Q'],beats_S=macro['T']<macro['S'],
        no_feasible_shortlist=all(per_case[c]['T']['no_feasible_shortlist']<=per_case[c]['B']['no_feasible_shortlist'] for c in CASES))
    original=read(p1/'admission.json')
    if gates!=original['gates'] or all(gates.values())!=original['passed']:
        raise ValueError('independent P1 gate decision differs')
    proof=dict(status='PASS_ARCHIVED_ACTION_LOOKUP',metric_rows=len(rows),maximum_absolute_error=maximum,
        per_case=per_case,macro=macro,gates=gates,passed=all(gates.values()),heads=heads,
        new_head_forwards=0,new_backbone_forwards=0,new_route_evaluations=0)
    save(destination/'P1_independent_lookup.json',proof)
    table(destination/'head_summary.csv',heads);table(destination/'offline_selected_actions.csv',differences)
    table(destination/'P1_heldout.csv',[dict(case=c,arm=a,**per_case[c][a]) for c in CASES for a in ARMS])
    return proof


def main():
    completion = read(LOCAL/'outputs/completion.json'); plan = read(LOCAL/'execution.json')
    download = read(LOCAL/'download_verification.json'); identity = read(LOCAL/'postrun_identity.json')
    preflight = read(LOCAL/'preflight.json')
    if download['status']!='PASS_SHA' or identity['status']!='PASS' or preflight['status']!='PASS_REAL_CACHE_PREFLIGHT':
        raise ValueError('recovery/source/preflight evidence incomplete')
    destination=LOCAL/'analysis';destination.mkdir(exist_ok=False)
    p1=check_p1(plan,destination)
    actual_updates=sum(len(p.read_text(encoding='utf-8').splitlines()) for p in (LOCAL/'outputs/P1/heads').glob('*/training.jsonl'))
    if p1 is not None and actual_updates!=3600:raise ValueError('six endpoints require exactly 3600 logged updates')
    if p1 is None:
        partial=[]
        for h in plan['prepared_heads']:
            folder=LOCAL/'outputs/P1/heads'/h['id']; path=folder/'training.jsonl'
            events=[json.loads(line) for line in path.read_text().splitlines()] if path.exists() else []
            partial.append(dict(id=h['id'],status='PARTIAL' if events else 'NOT_STARTED',updates=len(events),
                final_parameter_path=str(folder/'parameters.npz') if (folder/'parameters.npz').exists() else None))
        table(destination/'head_summary.csv',partial)
    results=[read(p) for p in sorted((LOCAL/'outputs/P2/cells').glob('*.json'))]
    by_id={r['id']:r for r in results}
    units=[]
    coefficient=read(E/'configs/static_delivery/publication_model_v1.json')['money']['distance_U_per_km']
    for c in plan['cells']:
        r=by_id.get(c['id']);score=r.get('final') if r else None
        row=dict(id=c['id'],case=c['case'],arm=c['arm'],search_seed=c['seed'],regime=c['regime'],
            status=r['status'] if r else 'NOT_STARTED',U=score['net_benefit_U'] if score else None,
            quality_loss_U=score['quality_loss_value_U'] if score else None,
            distance_U=score['distance_km']*coefficient if score else None,
            refrigeration_U=score['refrigeration_cost_U'] if score else None,
            vehicles=score['used_vehicles'] if score else None)
        if r:
            row.update(completed=r['completed_reconstructions_in_budget'],
                accepted_improvements=len(r['history'])-1,forwards=r['counts'].get('forward_attempts'),
                cache_hit=r['counts'].get('cache_hit'),cache_miss=r['counts'].get('cache_miss'),
                direct_requests=r['counts'].get('direct_model_requests'),
                online_independent_routes=r['counts'].get('online_independent_routes'),
                route_requests_in_cell=r['route_requests_in_cell'],
                phase_seconds=json.dumps(r['phase_seconds']),timing=json.dumps(r['timing']))
            for endpoint in (1,10,60):
                point=r['anytime'][str(endpoint)]
                row[f'U_{endpoint}']=point['incumbent']['score']['net_benefit_U'] if point['status']=='VALID' and point['incumbent'] else None
                row[f'endpoint_{endpoint}_status']=point['status']
            if score:
                initial=r['history'][0]['score']['net_benefit_U']
                row['improvement_U_per_s']=(score['net_benefit_U']-initial)/60 if c['regime']=='wall60' else None
                row['completed_per_s']=r['completed_reconstructions_in_budget']/c['seconds']
                row['late_improvement_U_per_s']=(row['U_60']-row['U_10'])/50 if row['U_60'] is not None and row['U_10'] is not None else None
        units.append(row)
    table(destination/'per_unit.csv',units)
    p2=None; audit=None
    if completion['status']=='COMPLETE':
        if len(results)!=64 or set(by_id)!={c['id'] for c in plan['cells']}:
            raise ValueError('complete P2 requires 64 unique expected units')
        audit=read(LOCAL/'outputs/P2/independent_verification.json')
        if audit['status']!='PASS_REQUIRED_STATES':raise ValueError('required route audit incomplete')
        sys.path[:0]=[str(E/'scripts'),str(E/'scripts/static_profit')]
        from economic_action_study_worker import p2_summary
        p2=p2_summary(results,True,True)
        original=read(LOCAL/'outputs/P2/RESULTS.json')
        if p2['gates']!=original['gates'] or abs(p2['primary_delta_U']-original['primary_delta_U'])>1e-7:
            raise ValueError('P2 business gate summary mismatch')
        save(destination/'P2_independent_summary.json',p2)
    stamp=lambda root,name:datetime.datetime.fromisoformat((root/name).read_text().strip().replace('Z','+00:00'))
    costs=[]
    for run in ('run01','run02','run03'):
        root=LOCAL.parent/run;raw=read(root/'outputs/completion.json')
        updates=sum(len(p.read_text().splitlines()) for p in (root/'outputs/P1/heads').glob('*/training.jsonl'))
        costs.append(dict(run=run,status=raw['status'],head_updates=updates,
            complete_backbone_extractions=16 if run=='run01' else 0,
            completed_heads=len(list((root/'outputs/P1/heads').glob('*/metadata.json'))),
            completed_P2_units=len(list((root/'outputs/P2/cells').glob('*.json'))),
            recorded_main_seconds=raw['seconds'],shell_seconds=(stamp(root,'finished_utc.txt')-stamp(root,'started_utc.txt')).total_seconds()))
    table(destination/'batch_costs.csv',costs)
    samples=[json.loads(line) for line in (LOCAL/'outputs/shared_resources.jsonl').read_text().splitlines()]
    resources=dict(samples=len(samples),all_single_cpu=all(m['affinity']==[3] for r in samples for m in r['own_process_tree']),
        sampled_peak_RSS_MiB=max((r['main_process_sampled_rss_mib'] for r in samples),default=None),
        shared_gpu_free_min_MiB=min((r['gpu_free_mib'] for r in samples),default=None),
        shared_gpu_utilization_percent_range=[min((r['shared_gpu_utilization_percent'] for r in samples),default=None),
            max((r['shared_gpu_utilization_percent'] for r in samples),default=None)],
        exclusive_task_GPU_energy_or_peak_memory_measured=False)
    if not resources['all_single_cpu']:raise ValueError('owned process affinity deviation')
    summary=dict(status=completion['status'],decision=completion.get('decision','NOT_COMPLETE'),
        P1=p1,P2=p2,P2_completed_cells=len(results),actual_new_head_updates=actual_updates,
        cumulative_actual_head_updates=sum(r['head_updates'] for r in costs),new_P1_backbone_forwards=0,
        preflight=preflight['status'],cache_verification=preflight['cache'],
        costs=costs,resource_observations=resources,download=download,source_identity=identity,
        primary_business_delta_U=p2['primary_delta_U'] if p2 else None,
        validation_added=0,base_budget=[16,5,4,4],monitor='PAUSED',formal_test=False,
        historical_run01_frozen_end_audit_completed=False,automatic_next_stage=False)
    save(destination/'summary.json',summary)
    lines=['# 冻结主干经济动作读出run03','',f"状态：**{summary['status']}**；决定：**{summary['decision']}**。",'',
        '## 来源与预检','',
        '原run01根目录保持，配置明确从workspace/execution.json读取，outputs/P1仍相对于该根目录。来源清单与读取位置一致；未遍历猜测路径、复制配置或覆盖旧载荷。', '',
        '本地真实目录布局回归1项通过。远端主启动前调用数值阶段同一verify_cache_source，22件来源记录和16份缓存全部通过：context映射、f0_r0/seed2000/final1440、归一化、WM源状态CE和已有身份读出证据一致。预检不加载模型权重，不作前向、更新或路线评价。原日志回归和P0数学测试沿用已通过记录。','']
    if p1:
        lines+=['## P1六头与留组结果','',
            '六头均从独立单位阵和新Adam开始，Q/T/S×R/RC各600步，恰好3600次更新，固定终点；R实例使用fit_RC头，RC实例使用fit_R头。没有继承历史一步、骨干重提取、补标签、调参或中途选优。','',
            '|实例|B遗憾U|Q遗憾U|T遗憾U|S遗憾U|','|---|---:|---:|---:|---:|']
        for case in CASES:lines.append('|'+case+'|'+'|'.join(f"{p1['per_case'][case][a]['action_regret_U']:.6f}" for a in ARMS)+'|')
        lines+=['|四实例等权|'+'|'.join(f"{p1['macro'][a]:.6f}" for a in ARMS)+'|','',
            '|原门槛|满足|','|---|---|']+[f'|{key}|{value}|' for key,value in p1['gates'].items()]
        lines+=['',f"T相对B平均遗憾变化{100*(p1['macro']['T']/p1['macro']['B']-1):+.4f}%；{sum(p1['per_case'][c]['T']['action_regret_U']<p1['per_case'][c]['B']['action_regret_U'] for c in CASES)}/4实例改善。",'',
            f"全部{p1['metric_rows']}条动作指标使用原归档真值独立查表，最大金额差{p1['maximum_absolute_error']:.3g}U；没有再次评价路线或运行模型。逐头参数、固定训练顺序和耗时见outputs/P1/heads及analysis/head_summary.csv；留组指标、无可行top8和最佳位置覆盖见outputs/P1/per_case.json；归档动作成本分解见analysis/offline_selected_actions.csv。",'',
            'P1仅处理缓存和新Q/K参数，未实例化或更新骨干/final_norm，新增完整主干前向0。run01未完成的末端冻结摘要核对仍未完成，不补称通过。','']
    else:
        lines+=['## P1未完成','',f"实际记录{actual_updates}/3600次头部更新，六头终点与留组准入未完整交付。错误：{completion.get('error','见原日志')}。工程失败不判断方法无效，缺失不填0。",'']
    if p2:
        lines+=['## P2完整原矩阵','',f"64/64项完成，唯一主要指标wall60 T−B四实例等权差{p2['primary_delta_U']:.6f}U。",'',
            '|原P2门槛|满足|','|---|---|']+[f'|{key}|{value}|' for key,value in p2['gates'].items()]
        lines+=['',f"规定独立路线核验{audit['status']}，完整状态{audit['required_states']}，独立路线{audit['independent_routes']}，最大差{audit['max_absolute_error']:.3g}。",'',
            '逐单元U、品质损失、距离费、制冷费、车辆数、1/10/60秒端点、重建数、接受改善、前向/缓存计数和分阶段耗时见analysis/per_unit.csv；原完整轨迹、候选和audit保留。','']
    else:
        lines+=['## P2范围','',f"完成{len(results)}/64。主要业务指标未完成；未运行单元均NOT_STARTED，缺失为null/空值。",'']
        if completion['status']=='COMPLETE_P1_STOP':
            lines+=['P1未全部满足原门槛，依规则停止本冻结主干头部配方；P2没有启动。固定状态动作遗憾不替代60秒净效益证据。','']
    lines+=['## 成本与原件','', '|批次|抽取|头更新|终点|P2单元|shell秒|','|---|---:|---:|---:|---:|---:|']
    lines += [f"|{c['run']}|{c['complete_backbone_extractions']}|{c['head_updates']}|{c['completed_heads']}|{c['completed_P2_units']}|{c['shell_seconds']:.0f}|" for c in costs]
    resource=read(LOCAL/'outputs/resource_admission.json')
    lines+=['',f"累计实际更新{summary['cumulative_actual_head_updates']}次；历史一步单列，run01、run02原NOT_COMPLETE和全部成本保留。shell按秒级UTC统计，包含启动/收尾；逐阶段与完整主墙钟有包含关系，不相加。部署记录在transport_events.jsonl，主阶段、逐头编译/更新/保存耗时在progress.jsonl、head_catalog.json与training.jsonl。",'',
        f"CPU3／数值线程1，{resource['cpu_model']}；共享{resource['gpu_name']} GPU{resource['gpu_index']}，UUID {resource['gpu_uuid']}。一次准入显存{resource['gpu_free_mib']:.0f}MiB、RAM{resource['available_ram_gib']:.3f}GiB、磁盘{resource['free_disk_gib']:.3f}GiB。资源采样{resources['samples']}次，样本峰值RSS{resources['sampled_peak_RSS_MiB']}MiB；共享整卡观测不是本任务独占峰值或能耗。",'',
        f"63件载荷身份一致；{download['files']}件输出下载SHA通过；7件根文件核验见root_download_verification.json。日志、退出码、来源和检查点身份、六头参数及未启动项全部保留。主作业只启动一次，没有自动重试。",'',
        '## 推断与停止','',
        '结果只涉及一个固定骨干、历史已见fold0/train四实例和16个首次mask10状态。两个标签留组头不是最终部署模型；没有独立空间泛化、ALNS/DeepACO优势或正式检验证据。输入方向、静态热图及后续插入状态覆盖的限制保持。', '',
        'METHOD_FINAL、12份终点、预算16/5/4/4和既有STOP保持；validation新增0，监控PAUSED，第二训练根、强基线比较和正式测试未启用，无提交或推送。完成后停止，不自动追加。','',
        '已执行命令：','', '```text',
        'python -B C-VRP_Cold-chainVehicleRoutingProblem/tools/economic_action_readout_run03.py prepare',
        'python -B C-VRP_Cold-chainVehicleRoutingProblem/tools/economic_action_readout_run03.py execute',
        'python -B C-VRP_Cold-chainVehicleRoutingProblem/tools/economic_action_readout_run03.py pull',
        'python -B C-VRP_Cold-chainVehicleRoutingProblem/tools/analyze_economic_action_readout_run03.py','```','',
        'execute已使用一次，不可重跑；analysis/summary.json为机器可读总汇总。']
    with (LOCAL/'RESULTS.md').open('x',encoding='utf-8') as stream:stream.write('\n'.join(lines)+'\n')
    print(json.dumps(dict(status=summary['status'],decision=summary['decision'],P1_macro=p1['macro'] if p1 else None,
        P2_cells=len(results),cumulative_actual_updates=summary['cumulative_actual_head_updates']),ensure_ascii=False))


if __name__=='__main__':main()

