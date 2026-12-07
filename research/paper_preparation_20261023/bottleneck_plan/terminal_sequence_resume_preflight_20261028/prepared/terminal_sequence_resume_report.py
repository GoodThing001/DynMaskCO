"""Read-only numerical-source reporting for complete or stopped continuation."""
import argparse
import csv
import datetime as dt
import gzip
import json
from pathlib import Path

POOLS = ('prep_strict','core_strict','post_closing_strict','independent','total','forward_attempts')
ENVIRONMENT_RECEIPTS = 1024
TRAINING_RECEIPTS_PER_HEAD = 8192
HEADS = ('F9100','F9101','S9100','S9101')


def read(path):
    return json.loads(Path(path).read_text(encoding='utf-8'))


def write(path, value):
    Path(path).write_text(json.dumps(value,ensure_ascii=False,indent=2,allow_nan=False),encoding='utf-8')


def reconstruct(raw, online_costs, summaries):
    sums = {k:0 for k in POOLS if k!='total'}
    def add(cost):
        for key in sums:
            sums[key] += cost[key]
    proof = read(raw/'integration_equivalence.json')
    if proof['cumulative_rebuilds']!=10 or [r['case'] for r in proof['contexts']]!=['r101','r201','rc101','rc201']:
        raise ValueError('integration evidence differs')
    for row in proof['contexts'][1:]:
        add(row['baseline_cost']);add(row['policy_cost'])
    count = 0
    with (raw/'environments.jsonl').open(encoding='utf-8') as stream:
        for line in stream:
            add(json.loads(line)['cost']);count+=1
    if count!=ENVIRONMENT_RECEIPTS:
        raise ValueError('environment receipts incomplete')
    for head in HEADS:
        count=0
        with gzip.open(raw/'training'/(head+'.jsonl.gz'),'rt',encoding='utf-8') as stream:
            for line in stream:
                add(json.loads(line)['cost']);count+=1
        if count!=TRAINING_RECEIPTS_PER_HEAD:
            raise ValueError('training receipts incomplete: '+head)
    for cost in online_costs:
        add(cost)
    for summary in summaries.values():
        proof = summary['audit']
        if proof['status']!='PASS_REQUIRED_STATES':
            raise ValueError('stage independent audit not complete')
        sums['post_closing_strict']+=proof['routes']
        sums['independent']+=proof['routes']
    sums['total'] = sum(sums[k] for k in POOLS[:4])
    return sums


def report(attempt):
    attempt = Path(attempt)
    plan = read(attempt/'execution.json')
    raw = attempt/'remote/outputs'
    completion = read(raw/'completion.json')
    origin = read(raw/'continuation_origin.json')
    old = origin['historical_quota']; quota = completion['quota']
    if quota['total'] != sum(quota[k] for k in POOLS[:4]):
        raise ValueError('saved cumulative pools do not add up')
    delta = {k:quota[k]-old[k] for k in POOLS}
    if any(v < 0 for v in delta.values()):
        raise ValueError('historical costs were reset')
    rows = []
    summaries = {}
    online_costs = []
    for stage, cells in plan['locked_matrices'].items():
        stage_rows = []
        for cell in cells:
            path = raw/stage/'cells'/(cell['id']+'.json')
            record = read(path) if path.is_file() else None
            valid = bool(record and not record.get('failure') and record.get('selected_incumbent_in_budget'))
            if valid and (record['id'] != cell['id'] or record['timing']['budget_s'] != 60):
                raise ValueError('cell identity or timing differs')
            score = record['final'] if valid else {}
            if valid:
                counts = record['counts']
                core = record['quota']['cell_core_strict']
                # Meter serializes sparse Counter events; absent events have count zero.
                strict = counts.get('route_requests',0)+counts.get('direct_model_requests',0)
                if strict < core:
                    raise ValueError('online strict event count smaller than core count')
                online_costs.append(dict(prep_strict=0,core_strict=core,
                    post_closing_strict=strict-core,
                    independent=counts.get('online_independent_routes',0),
                    forward_attempts=counts.get('forward_attempts',0)))
            row = dict(panel=stage, id=cell['id'], case=cell['case'], seed=cell['seed'],arm=cell['arm'],
                       status='VALID_60S' if valid else 'NO_VALID_CELL_RECORD',
                       net_benefit_U=score.get('net_benefit_U'),
                       quality_loss_value_U=score.get('quality_loss_value_U'),
                       distance_km=score.get('distance_km'),
                       refrigeration_cost_U=score.get('refrigeration_cost_U'))
            rows.append(row); stage_rows.append(row)
        summary = raw/stage/'summary.json'
        if summary.is_file() and all(r['status']=='VALID_60S' for r in stage_rows):
            summaries[stage] = read(summary)
    complete = completion['status']=='COMPLETE'
    if complete and (len(rows)!=144 or any(r['status']!='VALID_60S' for r in rows)):
        raise ValueError('completion status conflicts with cell records')
    if complete and set(summaries)!=set(plan['locked_matrices']):
        raise ValueError('complete stage summaries required')
    if complete:
        ledger = completion['ledger']
        if (ledger['search_units_complete'],ledger['parameter_updates_complete'],
            ledger['environments_complete'])!=(144,4096,1024):
            raise ValueError('completed counters differ')
        rebuilt = reconstruct(raw,online_costs,summaries)
        if rebuilt!=delta:
            raise ValueError('new consumption does not match independent receipt reconstruction')
    else:
        rebuilt = None
    active_start = dt.datetime.fromisoformat(plan['continuation']['active_start_utc'])
    new_active = (dt.datetime.now(dt.timezone.utc)-active_start).total_seconds()
    review = plan['continuation']['engineering_review_upper_s']
    end_to_end = origin['historical_budget']['end_to_end_s']+review+new_active
    value = dict(status=completion['status'],
        decision=completion.get('decision') if complete else None,
        valid_cells=sum(r['status']=='VALID_60S' for r in rows),planned_cells=len(rows),
        stages=summaries,ledger=completion['ledger'],
        historical_pools={k:old[k] for k in POOLS},new_saved_pools=delta,
        cumulative_saved_pools={k:quota[k] for k in POOLS},
        accounting_level='PASS_EXACT_NEW_POOLS' if complete else 'SAVED_AGGREGATE_ONLY',
        independently_reconstructed_new_pools=rebuilt,
        original_per_rebuild_gap_preserved=True,
        engineering_review_upper_s=review,
        end_to_end_upper_through_report_s=end_to_end,
        error=completion.get('error'), numerical_calls=0)
    output = attempt/'continuation_report';output.mkdir(exist_ok=True)
    with (output/'matrix_status_144.csv').open('w',encoding='utf-8-sig',newline='') as stream:
        writer = csv.DictWriter(stream,fieldnames=list(rows[0]));writer.writeheader();writer.writerows(rows)
    write(output/'summary.json',value)
    lines = ['# 终端序列策略续接结果','',
        '**'+value['status']+'**，有效槽位'+str(value['valid_cells'])+'/144。', '',
        '判定：'+str(value['decision'])+'。' if complete else '流程未完成，不作最终方法效果判定。', '',
        '|阶段|F−B/U|F−S/U|F−ALNS/U|','|---|---:|---:|---:|']
    for stage in plan['locked_matrices']:
        means = summaries.get(stage,{}).get('means',{})
        lines.append('|'+stage+'|'+'|'.join(str(means.get(k,'未知')) for k in ('F_B','F_S','F_ALNS'))+'|')
    lines += ['', '历史失败原件及第二上下文逐重建缺口保留。累计账本包含历史保存的聚合消耗；新增消耗核对层级：'+value['accounting_level']+'。',
        '', '四个历史可见fold0/train实例；不作正式泛化结论。METHOD_FINAL、原12终点、基础账本及旧STOP不变，正式测试关闭，监控PAUSED。']
    (output/'RESULTS.md').write_text('\n'.join(lines)+'\n',encoding='utf-8')
    return value


if __name__ == '__main__':
    parser = argparse.ArgumentParser();parser.add_argument('--attempt',type=Path,required=True)
    args = parser.parse_args()
    value = report(args.attempt)
    print(json.dumps(dict(status=value['status'],valid_cells=value['valid_cells'],numerical_calls=0)))
