"""Arithmetic reconstruction of saved records; no numerical oracle imports."""
from pathlib import Path
import csv
import math
from feasible_archive_io import read, write
from feasible_archive_worker import matrix, CASES, ARMS

POOLS = ('prep_strict', 'core_strict', 'post_closing_strict', 'independent', 'forward_attempts')


def reconstruct(raw, records):
    integration=read(raw/'integration.json');rows=[]
    if integration['status']!='PASS_4_CONTEXTS_8_REBUILDS' or len(integration['contexts'])!=4:
        raise ValueError('complete integration counters required')
    for context in integration['contexts']:
        c=context['counts']
        rows.append(dict(kind='integration',case=context['case'],cost=dict(prep_strict=c['route_requests']+c['direct_model_requests'],
            core_strict=0,post_closing_strict=0,independent=c['online_independent_routes'],forward_attempts=c['forward_attempts'])))
    for cid,result in records.items():
        c=result['counts'];core=result['quota']['cell_core_strict']
        strict=c['route_requests']+c['direct_model_requests']
        if strict<core:raise ValueError('core exceeds saved strict requests')
        # Frozen ALNS has no network path; absence of a neural meter there is structural.
        forward=0 if result['arm']=='ALNS' else c['forward_attempts']
        cost=dict(prep_strict=0,core_strict=core,post_closing_strict=strict-core,
            independent=c['online_independent_routes'],forward_attempts=forward)
        if cost!=result['cost']:raise ValueError('raw cell counters differ from saved pool delta: '+cid)
        rows.append(dict(kind='cell',id=cid,cost=cost))
    proof=read(raw/'independent_verification.json');count=0
    with (raw/'independent_verification_routes.jsonl').open(encoding='utf-8') as stream:
        for line in stream:
            record=__import__('json').loads(line)
            if record['max_absolute_error']>1e-7:raise ValueError('saved independent audit error')
            count+=1
    if count!=proof['routes']:raise ValueError('independent audit route-record count differs')
    rows.append(dict(kind='post',cost=dict(prep_strict=0,core_strict=0,post_closing_strict=count,independent=count,forward_attempts=0)))
    return rows


def report(raw, destination, *, identities_passed, within_budget, plan=None, budget_check=None):
    raw, destination = Path(raw), Path(destination)
    destination.mkdir(exist_ok=False)
    completion = read(raw / 'completion.json')
    records = {p.stem: read(p) for p in (raw / 'cells').glob('*.json')}
    receipt_file = raw / 'receipts.jsonl'
    receipts = [read_line for line in (receipt_file.read_text(encoding='utf-8').splitlines() if receipt_file.exists() else [])
                if (read_line := __import__('json').loads(line))]
    reconstructed=[];reconstruction_error=None
    try:reconstructed=reconstruct(raw,records)
    except (KeyError,ValueError,FileNotFoundError) as exc:reconstruction_error=str(exc)
    totals = {k: sum(r['cost'][k] for r in reconstructed) if reconstruction_error is None else None for k in POOLS}
    quota = completion['quota']
    unknown_usage = [str(p.relative_to(raw)) for p in (raw/'diagnostics').glob('*_unknown_usage.json')]
    key=lambda r:(r['kind'],r.get('id',r.get('case')))
    receipts_match=(len(receipts)==65 and len({key(r) for r in receipts})==65 and
        {key(r):r['cost'] for r in receipts}=={key(r):r['cost'] for r in reconstructed})
    closed = all(totals[k] == quota[k] for k in POOLS) and receipts_match and not unknown_usage
    if plan is not None:
        limits=plan['request_limits']
        within_budget = within_budget and all(quota[k] <= limits[k] for k in POOLS)
        within_budget = within_budget and sum(quota[k] for k in POOLS[:-1]) <= limits['total']
        within_budget = within_budget and all(r.get('cost') is not None and r['cost']['core_strict'] <= plan['cell_core_limits'][r['arm']] for r in records.values())
        state=read(raw/'state.json') if (raw/'state.json').exists() else None
        integration=read(raw/'integration.json') if (raw/'integration.json').exists() else None
        within_budget = within_budget and state is not None and state['starts']==60 and len(state['completed'])==60
        within_budget = within_budget and integration is not None and completion['ledger'].get('offline_rebuilds_complete')==8 and integration['status']=='PASS_4_CONTEXTS_8_REBUILDS'
    write(destination / 'accounting_reconstruction.json', dict(status='UNKNOWN' if unknown_usage else 'PASS' if closed else 'MISMATCH',
        unknown_usage=unknown_usage,reconstruction_error=reconstruction_error,receipts_match=receipts_match,
        reconstructed=totals,worker={k: quota[k] for k in POOLS},record_costs=reconstructed,receipts=receipts), new=True)
    fields = ['id', 'case', 'seed', 'arm', 'status', 'net_benefit_U', 'quality_loss_value_U',
        'distance_cost_U', 'refrigeration_cost_U', 'used_vehicles', 'valid_iterations', 'throughput_per_s',
        'cost', 'counts', 'phase_seconds', 'timing']
    with (destination / 'all_cells_60.csv').open('x', encoding='utf-8-sig', newline='') as stream:
        writer = csv.DictWriter(stream, fields); writer.writeheader()
        for cell in matrix():
            result = records.get(cell['id']); row = {k: cell[k] for k in ('id', 'case', 'seed', 'arm')}
            row['status'] = 'NOT_RECOVERED' if result is None else 'COMPLETE' if not result.get('failure') else 'FAILED'
            if result:
                final = result['final']
                row.update({k: final[k] for k in ('net_benefit_U', 'quality_loss_value_U', 'refrigeration_cost_U', 'used_vehicles')})
                row['distance_cost_U'] = final['equivalent_loss_cost_U'] - final['quality_loss_value_U'] - final['refrigeration_cost_U']
                attempts = result.get('attempts')
                row['valid_iterations'] = None if attempts is None else sum(
                    e.get('completed_s') is not None and e['completed_s'] <= 60 for e in attempts)
                row['throughput_per_s'] = None if row['valid_iterations'] is None else row['valid_iterations']/60
                for k in ('cost', 'counts', 'phase_seconds', 'timing'):
                    row[k] = __import__('json').dumps(result.get(k), ensure_ascii=False)
            writer.writerow(row)
    with (destination / 'endpoints.csv').open('x', encoding='utf-8-sig', newline='') as stream:
        writer = csv.DictWriter(stream, ['id', 'seconds', 'net_benefit_U', 'elapsed_s']); writer.writeheader()
        for cid, result in records.items():
            for t in (1, 10, 30, 60):
                eligible = [e for e in result['history'] if e['elapsed_s'] <= t]
                writer.writerow(dict(id=cid, seconds=t, net_benefit_U=eligible[-1]['score']['net_benefit_U'] if eligible else None,
                    elapsed_s=eligible[-1]['elapsed_s'] if eligible else None))
    complete = (len(records) == 60 and set(records) == {c['id'] for c in matrix()} and
        all(not r.get('failure') and r.get('selected_incumbent_in_budget') for r in records.values()) and
        completion['status'] == 'NUMERICAL_COMPLETE_PENDING_DELIVERY')
    if budget_check is not None:within_budget = within_budget and budget_check()
    valid = complete and identities_passed and within_budget and closed and completion.get('audit', {}).get('status') == 'PASS_REQUIRED_STATES'
    per = {}; differences = {}; means = {}; gates = {}; decision = 'NOT_COMPLETE'
    if valid:
        for case in CASES:
            per[case] = {}
            for arm in ARMS:
                rows = [r for r in records.values() if r['case'] == case and r['arm'] == arm]
                if len(rows) != 3:
                    raise ValueError('incomplete paired repeats')
                per[case][arm] = {k: math.fsum(r['final'][k] for r in rows)/3 for k in
                    ('net_benefit_U', 'quality_loss_value_U', 'distance_km', 'refrigeration_cost_U', 'used_vehicles')}
                per[case][arm]['distance_cost_U'] = math.fsum(r['final']['equivalent_loss_cost_U'] - r['final']['quality_loss_value_U'] - r['final']['refrigeration_cost_U'] for r in rows)/3
        for arm in ('B', 'Q', 'M-D', 'ALNS'):
            differences['M-' + arm] = {c: per[c]['M']['net_benefit_U'] - per[c][arm]['net_benefit_U'] for c in CASES}
            means['M-' + arm] = math.fsum(differences['M-' + arm].values())/4
        gates = dict(mean_ge25=means['M-B'] >= 25, positive_three=sum(v > 0 for v in differences['M-B'].values()) >= 3,
            worst_ge_minus25=min(differences['M-B'].values()) >= -25, M_Q_positive=means['M-Q'] > 0,
            matrix_audit_delivery_accounting=True)
        decision = 'PASS_FEASIBLE_ARCHIVE_RULE' if all(gates.values()) else 'STOP_FEASIBLE_ARCHIVE_RULE'
        with (destination/'paired_cases.csv').open('x',encoding='utf-8-sig',newline='') as stream:
            writer=csv.DictWriter(stream,['case','M-B','M-Q','M-M-D','M-ALNS']);writer.writeheader()
            for case in CASES:writer.writerow(dict(case=case,**{k:v[case] for k,v in differences.items()}))
    summary = dict(status='COMPLETE' if valid else 'NOT_COMPLETE', decision=decision, gates=gates,
        per_case=per, differences=differences, means=means, learning_contribution_supported=valid and means['M-M-D'] > 0,
        identities_passed=identities_passed, within_budget=within_budget, accounting_closed=closed)
    write(destination / 'summary.json', summary, new=True)
    text = '# 完整可行解档案同时间开发结果\n\n' + f'状态：{summary["status"]}；判定：{decision}。\n\n'
    if valid:
        text += '|差额|四实例等权均值/U|\n|---|---:|\n'
        text += ''.join(f'|{k}|{v:.6f}|\n' for k, v in means.items())
        text += '\n先平均实例内三个搜索种子，再四实例等权。四例均为历史可见train条件，不作正式泛化或显著性结论。\n'
        if decision == 'PASS_FEASIBLE_ARCHIVE_RULE':
            write(destination / 'locked_M.json', dict(capacity=4, arm='M',
                checkpoint_reference=None if plan is None else plan['checkpoint_reference'],
                numerical_configuration=None if plan is None else plan['numerical'],
                source_reference='downloaded source/ plus original payload_manifest.json and postrun_identity.json',
                implementation=['feasible_archive.py','feasible_archive_worker.py'],status='DEVELOPMENT_CANDIDATE_ONLY'), new=True)
            (destination / 'validation_handoff_DRAFT.md').write_text('# 独立验证及统一比较交接草案\n\n锁定M/容量4，唯一参数和实现见locked_M.json；当前收益来自四个反复可见train实例。\n\n独立validation须另行明确几何角色、历史可见性、一次性确认矩阵和请求/时间预算，并取得新授权；不反复查看面板选版。确认不通过则保留固定适配版并停止本路线。\n\n独立确认通过后才申请六个冻结对照的统一同时间比较；CPU资格、108项及正式测试继续关闭。本包不启动这些工作，不替换METHOD_FINAL。M-M-D未为正时不作学习贡献归因。\n', encoding='utf-8')
    text += '\n逐单元、费用、端点和耗时见all_cells_60.csv、endpoints.csv及accounting_reconstruction.json。缺失留空，不使用部分矩阵判定。METHOD_FINAL、12终点、16/5/4/4及旧STOP保持。\n'
    (destination / 'RESULTS.md').write_text(text, encoding='utf-8')
    return summary
