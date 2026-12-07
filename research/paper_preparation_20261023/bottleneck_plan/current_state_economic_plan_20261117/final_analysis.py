"""Summarize completed paired records without evaluating routes."""
import collections
import csv
import datetime as dt
import gzip
import json
from pathlib import Path
import statistics

ROOT = Path(__file__).resolve().parent
ARMS = ('BEST_GLOBAL', 'CURRENT_GLOBAL', 'CURRENT_LOCAL')


def read(path):
    if path.suffix == '.gz':
        with gzip.open(path, 'rt', encoding='utf-8') as stream:
            return json.load(stream)
    return json.loads(path.read_text(encoding='utf-8-sig'))


def canonical(routes):
    return sorted(tuple(route) for route in routes)


def common_trace_equal(left, right):
    return all({k: v for k, v in a.items() if k != 'elapsed_s'} ==
               {k: v for k, v in b.items() if k != 'elapsed_s'}
               for a, b in zip(left, right))


def main():
    stage = ROOT / 'A'
    out = stage / 'recovered/outputs'
    plan = read(stage / 'plan.json')
    summary = read(stage / 'summary.json')
    campaign = read(ROOT / 'campaign_close.json')
    assert summary['status'] == 'COMPLETE' and summary['valid_tickets'] == 132
    assert campaign['stages']['B']['status'] == 'NOT_RUN'
    assert not (ROOT / 'B/launch_intent.json').exists()
    rows = []
    timing_differences = []
    sources = []
    local_events = []
    same_source_probe_differences = []
    arm_totals = collections.defaultdict(collections.Counter)

    def terminal(cid):
        return read(out / 'cells' / cid / 'terminal.json.gz')

    for block in plan['blocks']:
        prefix = terminal(block['prefix_id'])
        source = prefix['source_state']
        probes = {terminal(cid)['research_arm']: terminal(cid) for cid in block['probe_ids']}
        branches = {terminal(cid)['research_arm']: terminal(cid) for cid in block['branch_ids']}
        row = dict(block_id=block['id'], geometry=block['geometry'], seed=block['seed'],
                   best_U=source['best_U'], current_U=source['current_U'],
                   gap_U=source['best_U']-source['current_U'],
                   different_route_set=canonical(source['best_routes']) != canonical(source['current_routes']),
                   exact_routes_equal=source['best_routes'] == source['current_routes'])
        for arm, t in branches.items():
            row[arm] = t['final']['net_benefit_U']
            row[arm+'_iterations'] = t['completed_iterations']
            row[arm+'_best_gain_U'] = row[arm]-source['best_U']
            row[arm+'_local_only'] = t['feedback']['local_only']
        for cid in [block['prefix_id']] + block['probe_ids'] + block['branch_ids']:
            t = terminal(cid)
            control = read(out/'cells'/cid/'controller.json')
            arm = t['research_arm']
            arm_totals[arm].update(cells=1, wall_s=control['wall_s'], cpu_s=control['cpu_s'])
            phases = control['runtime']['phases']
            completed = sum(phase['completed_iterations'] for phase in phases if phase['ticket']==cid)
            if arm in ARMS:
                assert completed == t['completed_iterations'] == len(t['trace'])
            elif arm=='PREFIX':
                assert completed == len(t['trace'])
            arm_totals[arm]['iterations'] += completed
        row['L-G'] = row['CURRENT_LOCAL']-row['CURRENT_GLOBAL']
        row['L-R'] = row['CURRENT_LOCAL']-row['BEST_GLOBAL']
        row['G-R'] = row['CURRENT_GLOBAL']-row['BEST_GLOBAL']
        if row['different_route_set']:
            sources.append({k: row[k] for k in ('block_id','gap_U','G-R','L-G','L-R')})
        l, g = branches['CURRENT_LOCAL'], branches['CURRENT_GLOBAL']
        if l['feedback']['local_only']:
            local_events.append(dict(block_id=block['id'], feedback=l['feedback'],
                final_gain_over_prefix_best_U=row['CURRENT_LOCAL_best_gain_U'],
                final_L_minus_G_U=row['L-G'], final_L_minus_R_U=row['L-R'],
                iterations={arm: row[arm+'_iterations'] for arm in ARMS}))
        elif abs(row['L-G']) > 1e-7:
            equal = common_trace_equal(l['trace'],g['trace'])
            assert equal
            n = min(len(l['trace']),len(g['trace']))
            extra = [dict(iteration=e['iteration'],best_U=e['state']['best_U'],elapsed_s=e['elapsed_s'])
                     for e in g['trace'][n:] if e['outcome']=='BEST']
            timing_differences.append(dict(block_id=block['id'],delta_U=row['L-G'],
                common_trace_equal=equal, G_iterations=len(g['trace']),L_iterations=len(l['trace']),extra_G_best=extra))
        qb,qc=probes['PROBE_BEST']['economic_candidate'],probes['PROBE_CURRENT']['economic_candidate']
        same_q=(qb is None and qc is None) or (qb is not None and qc is not None and canonical(qb['routes'])==canonical(qc['routes']))
        if row['exact_routes_equal'] and not same_q:
            details={}
            for arm, probe in probes.items():
                q=probe['economic_candidate']
                details[arm]=dict(gain_over_best_U=None if q is None else q['score']['net_benefit_U']-source['best_U'],
                    candidate_time_s=None if q is None else q['elapsed_s'],
                    components=[{k:r.get(k) for k in ('component','started_s','finished_s','gain_U','exit','cuts')}
                                for r in probe['pipeline']['records']])
            same_source_probe_differences.append(dict(block_id=block['id'],G_minus_R_U=row['G-R'],L_minus_R_U=row['L-R'],probes=details))
        rows.append(row)
    assert len(rows)==22
    for name in ('G-R','L-G','L-R'):
        by_geometry={g:statistics.mean(r[name] for r in rows if r['geometry']==g) for g in {r['geometry'] for r in rows}}
        assert by_geometry==summary['comparisons'][name]['by_geometry']
        assert abs(statistics.mean(by_geometry.values())-summary['comparisons'][name]['mean_U'])<1e-9
    receipts=[json.loads(line) for line in (out/'receipts.jsonl').read_text().splitlines()]
    assert len(receipts)==275 and len({(r['kind'],r['id']) for r in receipts})==275
    totals=collections.Counter(); counts=collections.Counter()
    for receipt in receipts:
        totals.update(receipt['cost'])
    assert dict(totals)==summary['known_request_totals']
    completion=read(out/'completion.json')
    assert completion['ledger']['audited']==132 and completion['accounting']['status']=='PASS'
    detailed=completion['accounting']['records']
    assert {(r['kind'],r['id']):r['cost'] for r in detailed}=={(r['kind'],r['id']):r['cost'] for r in receipts}
    for record in detailed:
        counts.update(record['counts'])
    assert len(local_events)==summary['local_only_blocks']
    assert all(r['final_L_minus_G_U']==0 for r in local_events)
    elapsed=(dt.datetime.now(dt.timezone.utc)-dt.datetime.fromisoformat(read(ROOT/'authorization.json')['started_utc'])).total_seconds()
    assert elapsed<18000
    result=dict(status='PASS',scientific_decision=summary['decision'],real_evaluations=0,
        source_differences=sources,local_only_events=local_events,continuation_timing_differences=timing_differences,
        identical_source_probe_differences=same_source_probe_differences,arm_totals=dict(arm_totals),
        known_request_totals=dict(totals),counts=dict(counts),receipt_count=len(receipts),
        controller_close_wall_s=campaign['wall_used_s'],wall_until_review_s=elapsed,
        worker_wall_s=summary['worker_wall_s'],worker_cpu_s=summary['cpu_s'],
        controller_exited=True,remote_A_exit=0,B='NOT_RUN',C='NOT_AUTHORIZED')
    with (ROOT/'final_audit.json').open('w',encoding='utf-8') as f:json.dump(result,f,ensure_ascii=False,indent=2)
    with (ROOT/'mechanism_blocks.csv').open('w',encoding='utf-8',newline='') as f:
        writer=csv.DictWriter(f,fieldnames=list(rows[0]));writer.writeheader();writer.writerows(rows)
    print(json.dumps(result,ensure_ascii=False))


if __name__=='__main__':
    main()
