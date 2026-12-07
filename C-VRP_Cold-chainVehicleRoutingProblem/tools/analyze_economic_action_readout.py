"""Read back locked run01 artifacts and independently check archived-action metrics."""
import csv
import json
from pathlib import Path
import statistics
import sys

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from project_paths import EXTENSION_ROOT as E, WORKSPACE_ROOT as ROOT

LOCAL = E / 'results/static_delivery/economic_action_readout_20261025/run01'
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
    extraction=[json.loads(line) for line in (p1/'cache_extraction.jsonl').read_text(encoding='utf-8').splitlines()]
    if [r['context'] for r in extraction]!=[r['id'] for r in plan['contexts']] or [r['full_forward_number'] for r in extraction]!=list(range(1,17)):
        raise ValueError('sixteen original single extractions not complete')
    for context in plan['contexts']:
        with np.load(p1/'cache'/(context['id']+'.npz'),allow_pickle=False) as data:
            if data['normalized_embeddings'].shape!=(1,101,256) or data['B_logits'].shape!=(101,101):
                raise ValueError('cache is not the declared embedding and original readout')
    if complete['frozen_digest_before']!=complete['frozen_digest_after']:
        raise ValueError('frozen backbone changed')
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


def check_available_p1(plan, destination):
    """Verify retained extraction evidence without completing the failed study."""
    p1=LOCAL/'outputs/P1'
    logs=p1/'cache_extraction.jsonl'
    extraction=[json.loads(line) for line in logs.read_text(encoding='utf-8').splitlines()] if logs.exists() else []
    contexts={c['id']:c for c in plan['contexts']}
    identity=read(p1/'identity_readout_checks.json') if (p1/'identity_readout_checks.json').exists() else None
    caches=[]
    for record in extraction:
        context=contexts[record['context']]
        with np.load(p1/'cache'/(context['id']+'.npz'),allow_pickle=False) as data:
            if data['normalized_embeddings'].shape!=(1,101,256) or data['B_logits'].shape!=(101,101):
                raise ValueError('retained cache shape mismatch')
            if not np.isfinite(data['normalized_embeddings']).all() or not np.isfinite(data['B_logits']).all():
                raise ValueError('non-finite retained extraction')
            target=np.zeros((101,101),np.float32)
            for route in context['before_routes']:
                for a,b in zip([0]+route,route+[0]):target[a,b]+=1;target[b,a]+=1
            target/=np.maximum(target.sum(1,keepdims=True),1)
            if not np.array_equal(target,data['ce_targets']) or not np.array_equal(data['row_weights'],np.r_[0.,np.ones(100)]):
                raise ValueError('WM source CE target mismatch')
        caches.append(record['context'])
    if extraction and ([r['full_forward_number'] for r in extraction]!=list(range(1,len(extraction)+1)) or caches!=[c['id'] for c in plan['contexts'][:len(caches)]]):
        raise ValueError('retained extraction identity/count mismatch')
    heads=[];updates=0
    for head in plan['prepared_heads']:
        file=p1/'heads'/head['id']/'training.jsonl'
        records=[json.loads(line) for line in file.read_text(encoding='utf-8').splitlines()] if file.exists() else []
        updates+=len(records)
        heads.append(dict(id=head['id'],train_group=head['label_training_group'],eval_group=head['evaluation_group'],
            requested_updates=600,logged_completed_updates=len(records),
            status='FAILED_PARTIAL' if records else 'NOT_STARTED',
            final_parameters_available=(file.parent/'parameters.npz').exists(),
            last_update_elapsed_s=records[-1]['elapsed_s'] if records else None,
            last_context=records[-1]['context'] if records else None))
    table(destination/'head_summary.csv',heads)
    proof=dict(status='PASS_AVAILABLE_EXTRACTION_EVIDENCE_ONLY',extractions=len(extraction),
        saved_caches=len(caches),source_CE_verified=len(caches),
        identity_readout_complete=bool(identity and identity['passed'] and len(identity['contexts'])==16),
        max_identity_logit_error=max((r['max_logit_error'] for r in identity['contexts']),default=None) if identity else None,
        max_identity_H_error=max((r['max_H_error'] for r in identity['contexts']),default=None) if identity else None,
        identity_large_gap_inversions=sum(r['large_gap_inversions'] for r in identity['contexts']) if identity else None,
        logged_head_updates=updates,final_heads=sum(h['final_parameters_available'] for h in heads),heads=heads,
        P1_complete=False,P1_gate_decision='NOT_COMPLETE',new_model_forwards=0,new_route_evaluations=0,
        frozen_digest_after_available=False)
    save(destination/'available_evidence_verification.json',proof)
    return proof


def main():
    if read(LOCAL/'download_verification.json')['status']!='PASS_SHA' or read(LOCAL/'postrun_identity.json')['status']!='PASS':
        raise ValueError('download/payload identity not verified')
    destination=LOCAL/'analysis';destination.mkdir(exist_ok=False)
    plan=read(LOCAL/'execution.json');completion=read(LOCAL/'outputs/completion.json')
    p1=check_p1(plan,destination)
    partial=check_available_p1(plan,destination) if p1 is None else None
    complete_p2=completion['status']=='COMPLETE'
    units=[]
    for path in sorted((LOCAL/'outputs/P2/cells').glob('*.json')):
        r=read(path);score=r.get('final');timing=r.get('timing',{})
        row=dict(id=r['id'],case=r['case'],arm=r['arm'],search_seed=r['seed'],regime=r['regime'],status=r['status'],failure=r.get('failure'))
        if score is not None:
            row.update(U=score['net_benefit_U'],quality_loss_U=score['quality_loss_value_U'],distance_U=score['distance_km'],
                refrigeration_U=score['refrigeration_cost_U'],vehicles=score['used_vehicles'],completed=r['completed_reconstructions_in_budget'],
                accepted_improvements=len(r['history'])-1,forwards=r['counts'].get('forward_attempts'),
                cache_hit=r['counts'].get('cache_hit'),cache_miss=r['counts'].get('cache_miss'),
                direct_requests=r['counts'].get('direct_model_requests'),online_independent_routes=r['counts'].get('online_independent_routes'),
                total_measured_s=timing.get('total_measured_s'),overrun_s=timing.get('search_overrun_s'),closing_s=timing.get('closing_audit_s'))
            for endpoint in (1,10,60):
                item=r['anytime'][str(endpoint)]
                row[f'U_{endpoint}']=item['incumbent']['score']['net_benefit_U'] if item['status']=='VALID' and item['incumbent'] else None
        units.append(row)
    if units:
        table(destination/'per_unit.csv',units)
    else:
        table(destination/'per_unit.csv',[dict(id=c['id'],case=c['case'],arm=c['arm'],search_seed=c['seed'],regime=c['regime'],
            status='NOT_STARTED',U=None,quality_loss_U=None,distance_U=None,refrigeration_U=None,vehicles=None) for c in plan['cells']])
    if complete_p2:
        expected={c['id'] for c in plan['cells']}
        if {r['id'] for r in units}!=expected or len(units)!=64 or read(LOCAL/'outputs/P2/independent_verification.json')['status']!='PASS_REQUIRED_STATES':
            raise ValueError('complete P2 evidence missing')
    summary=dict(status=completion['status'],decision=completion.get('decision','NOT_COMPLETE'),P1=p1,P1_partial=partial,
        P2_completed_cells=len(units),P2_complete=complete_p2,P2_primary_delta_U=completion.get('primary_delta_U') if complete_p2 else None,
        original_completion=completion,download=read(LOCAL/'download_verification.json'),source_identity=read(LOCAL/'postrun_identity.json'),
        P0_reused_not_rerun=True,base_weights_downloaded=False,base_checkpoint=plan['checkpoint_reference'],
        base_budget=[16,5,4,4],validation_added=0,monitor='PAUSED',formal_test=False)
    save(destination/'summary.json',summary)
    lines=['# 冻结主干经济动作读出：run01结果','',f"状态：**{summary['status']}**；决定：**{summary['decision']}**。",'',
        f"主退出码：{(LOCAL/'run.exit').read_text().strip()}。仅执行一次，未自动重试。",'']
    if p1:
        lines+=['## P1留组动作遗憾 U','','|实例|B|Q|T|S|','|---|---:|---:|---:|---:|']
        for case in CASES:lines.append('|'+case+'|'+'|'.join(f"{p1['per_case'][case][a]['action_regret_U']:.6f}" for a in ARMS)+'|')
        lines.append('|四实例等权|'+'|'.join(f"{p1['macro'][a]:.6f}" for a in ARMS)+'|')
        lines+=['','|原P1门槛|满足|','|---|---|']+[f'|{key}|{value}|' for key,value in p1['gates'].items()]
        lines+=['',f"16次抽取、6头各600步完成；全部{p1['metric_rows']}行动作指标按原真值独立查表，最大差{p1['maximum_absolute_error']:.3g}U。原骨干与final_norm摘要首尾相同，旧优化器未读取。",'',
            '逐头参数/训练来源/耗时见analysis/head_summary.csv；所有拟合与留出指标见outputs/P1/per_action_set.json；查表动作成本分解见analysis/offline_selected_actions.csv。这些是原16状态的单动作结果，不是新路线搜索收益。','']
    elif partial:
        lines+=['## 已完成与缺失','',
            f"完成{partial['extractions']}/16次真实嵌入提取；{partial['source_CE_verified']}份WM源状态CE缓存查表核对通过。实际身份读出检查完整通过：{partial['identity_readout_complete']}，最大非对角logit差{partial['max_identity_logit_error']}、H差{partial['max_identity_H_error']}，大分差逆序{partial['identity_large_gap_inversions']}。",'',
            f"日志确认头部更新{partial['logged_head_updates']}/3600次，完成终点{partial['final_heads']}/6。Q_fit_R首步已完成并刷新日志，随后日志接口异常；T/S和其他头未启动。没有600步头参数，也没有逐头留组指标或P1准入结论。",'',
            '工程失败发生在progress接收head_update事件时：调用端和记录器同时提供elapsed_s，触发TypeError。该错误由本次接口集成引入；资源准入已通过，没有触发时间保护，不归因为资源不足、模型效果或训练损失。','',
            'P1处于NOT_COMPLETE，不能判断真实ΔU监督收益或宣布该研究假设无效。保留16缓存和唯一已记录更新，不把它们当作六头完成；旧优化器未读取，末尾冻结参数摘要核对未到达，不能宣称已完成首尾参数一致审计。','']
    if not complete_p2:
        lines+=['## P2范围','',f"P2完成{len(units)}/64；主要业务指标为NOT_COMPLETE/未执行，不填0，不以P1遗憾替代60秒净效益。",'']
        if completion['status']=='COMPLETE_P1_STOP':lines+=['P1未全部通过原门槛，按规则停止本冻结主干头部配方。64项P2全部未启动；没有追加标签、系数、步数、种子或其他处理。','']
    else:
        result=read(LOCAL/'outputs/P2/RESULTS.json')
        lines+=['## P2完整比较','',f"主要wall60 T−B四实例等权差：{result['primary_delta_U']:.6f}U。",'',
            '完整门槛与逐实例结果见outputs/P2/RESULTS.json，逐单元业务/时间/调用见analysis/per_unit.csv。规定独立审计原件为outputs/P2/independent_verification.json，不重复全量路线复算。','']
    resource=read(LOCAL/'outputs/resource_admission.json')
    lines+=['## 时间、资源和原件','',f"CPU3，{resource['cpu_model']}；共享{resource['gpu_name']}物理GPU{resource['gpu_index']}，UUID {resource['gpu_uuid']}。准入显存{resource['gpu_free_mib']:.0f}MiB、RAM{resource['available_ram_gib']:.3f}GiB、磁盘{resource['free_disk_gib']:.3f}GiB。",'',
        f"主作业实测{completion.get('seconds')}秒；各头已记录工作见head_summary，加载/JIT/16次抽取见outputs/P1/extraction.json，完整逐阶段日志和共享负载见outputs/progress.jsonl与outputs/shared_resources.jsonl。分项有包含关系，不相加；整卡负载/功率不是任务能耗。",'',
        f"下载{summary['download']['files']}件输出逐件SHA通过；{summary['source_identity']['payload_files']}件载荷身份一致。实际已生成缓存及头日志均已下载，未生成的头参数不补造。原f0_r0权重仍在原repeat02路径，本批未下载该原权重、未读取其优化器。",'',
        '原日志run.log、退出码run.exit/process.exit.original、预检preflight.json和载荷payload_manifest.json保留；失败、超时或未启动项不删除。','',
        '## 推断边界与停止','',
        '结果仅为固定f0_r0骨干、历史已见fold0/train四实例和16个mask10首次状态上的标签留组机制观察。未解决输入方向缺失、静态热图和mask20/修复中后期覆盖，不构成未见几何泛化、正式检验或强基线优势。', '',
        'METHOD_FINAL、12份终点、预算16/5/4/4及全部既有STOP保持；validation新增0，监控PAUSED。正式101—110、outer-test、CPU资格、108项、第二骨干根和ALNS/DeepACO比较均未开启，无提交推送。完成后停止。','',
        '已执行：`python -B C-VRP_Cold-chainVehicleRoutingProblem/tools/economic_action_readout_study.py execute`（不可重跑）。',
        '回收：`python -B C-VRP_Cold-chainVehicleRoutingProblem/tools/economic_action_readout_study.py pull`。',
        '分析：`python -B C-VRP_Cold-chainVehicleRoutingProblem/tools/analyze_economic_action_readout.py`。']
    (LOCAL/'RESULTS.md').write_text('\n'.join(lines)+'\n',encoding='utf-8')
    print(json.dumps(dict(status=summary['status'],decision=summary['decision'],P1_macro=p1['macro'] if p1 else None,P2_cells=len(units)),ensure_ascii=False))


if __name__=='__main__':main()
