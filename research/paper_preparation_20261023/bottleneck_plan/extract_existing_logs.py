"""Aggregate saved JSON/CSV records without importing experiment code."""
from pathlib import Path
import csv
import json
import statistics

OUT = Path(__file__).resolve().parent
ROOT = OUT.parents[2]
RESULTS = ROOT / 'C-VRP_Cold-chainVehicleRoutingProblem/results/static_delivery'


def load(path):
    return json.loads(path.read_text(encoding='utf-8-sig'))


def mean(values):
    return statistics.mean(values) if values else None


def save(name, value):
    (OUT / name).write_text(json.dumps(value, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')


def csv_out(name, rows):
    with (OUT / name).open('w', encoding='utf-8-sig', newline='') as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)


timing = []
for run in ('dev05', 'dev08'):
    for path in sorted((RESULTS / f'algorithm_dev_20261021/remote/{run}/outputs').rglob('runtime_profile.json')):
        data = load(path)
        for scope in ('all_four_variants', 'maskco_base'):
            rows = [r for r in data['rows'] if not r['timed_with_cprofile'] and
                    (scope != 'maskco_base' or r['variant'] == scope)]
            phases = {k: mean([r['times'][k] for r in rows]) for k in rows[0]['times']}
            for key, value in phases.items():
                timing.append(dict(study=run, implementation=path.parent.name, scope=scope,
                                   observations=len(rows), metric=key, mean_s=value,
                                   relation='exclusive phase', source=str(path.relative_to(ROOT)),
                                   locator=f'rows[!timed_with_cprofile].times.{key}'))
            keys = sorted(set().union(*(r['inclusive_detail'] for r in rows)))
            for key in keys:
                values = [r['inclusive_detail'][key] for r in rows if key in r['inclusive_detail']]
                timing.append(dict(study=run, implementation=path.parent.name, scope=scope,
                                   observations=len(values), metric=key, mean_s=mean(values),
                                   relation='inclusive; do not add to phase sum', source=str(path.relative_to(ROOT)),
                                   locator=f'rows[!timed_with_cprofile].inclusive_detail.{key}'))
            timing.append(dict(study=run, implementation=path.parent.name, scope=scope,
                               observations=len(rows), metric='sum_exclusive_phases_s', mean_s=sum(phases.values()),
                               relation='sum of exclusive phase means', source=str(path.relative_to(ROOT)),
                               locator='rows[!timed_with_cprofile].times'))
csv_out('stage_timing.csv', timing)


records = []


def add(study, arm, regime, data, path):
    hist = data['history']
    first = hist[0]['score']['net_benefit_U']
    final = data['final']['net_benefit_U']
    attempts = data.get('trace', data.get('attempts', []))
    accepted_best = len([h for h in hist if h['iteration'] > 0])
    it = data['iterations']
    # Trace fields retain each study's completion convention.
    complete_trace = sum(bool(a.get('completed', a.get('completed_s') is not None)) for a in attempts)
    trace_has_acceptance = any('accepted' in a for a in attempts)
    accepted = data.get('accepted', sum(bool(a.get('accepted')) for a in attempts)
                        if trace_has_acceptance else accepted_best)
    budget = data['timing']['budget_s']
    total = data['timing']['total_measured_s']
    endpoints = {}
    for t in (1, 10, 60):
        value = data['anytime'].get(str(t))
        if value and 'incumbent' in value:
            value = value['incumbent']
        endpoints[t] = value['score']['net_benefit_U'] if value else None
    records.append(dict(study=study, arm=arm, regime=regime, case=data.get('case', data.get('spec', {}).get('case')),
                        seed=data.get('seed', data.get('spec', {}).get('seed', 1000)),
                        iterations=it, attempted=len(attempts), trace_complete=complete_trace,
                        accepted_working=accepted, accepted_best=accepted_best,
                        best_improvement_rate=accepted_best / it if it else None,
                        working_acceptance_rate=accepted / it if it else None,
                        initial_U=first, final_U=final, gain_U=final - first,
                        nominal_budget_s=budget, total_measured_s=total,
                        gain_per_budget_s=(final-first)/budget if regime == 'wall' else None,
                        gain_per_measured_s=(final-first)/total,
                        U1=endpoints[1], U10=endpoints[10], U60=endpoints[60],
                        early_1_10_U_per_s=(endpoints[10]-endpoints[1])/9 if endpoints[1] is not None and endpoints[10] is not None and regime=='wall' else None,
                        late_10_60_U_per_s=(endpoints[60]-endpoints[10])/50 if endpoints[60] is not None and endpoints[10] is not None and regime=='wall' else None,
                        exact_positions=data.get('operator_counts', {}).get('exact_positions'),
                        position_feasible_rate=None,
                        source=str(path.relative_to(ROOT))))


for p in sorted((RESULTS / 'wm_mechanism_20261021/remote/wm01/outputs/wm').glob('*.json')):
    d = load(p)
    if 'trace' in d:
        add('WM', d['policy'] + '/' + d['ranking'], d['regime'], d, p)
for p in sorted((RESULTS / 'heatmap_refresh_20261022/remote/refresh01/outputs/refresh').glob('cell_*.json')):
    d = load(p)
    add('refresh', d['spec']['arm'], d['regime'], d, p)
for p in sorted((RESULTS / 'teacher4_pair_20261022/remote/pair01/outputs/pair').glob('cell_*.json')):
    d = load(p)
    add('teacher4', d['paired_model_spec']['model_arm'], 'wall', d, p)
for row in csv.DictReader((RESULTS / 'alns_mechanism_20261021/per_run.csv').open(encoding='utf-8-sig')):
    p = ROOT / 'C-VRP_Cold-chainVehicleRoutingProblem' / row['source']
    d = load(p)
    add('m1', row['arm'], row['regime'], d, p)
for p in sorted((RESULTS / 'algorithm_dev_20261021/remote/dev11/outputs/diagnostics/wall').glob('maskco_base_*.json')):
    d = load(p)
    add('dev11', d['arm'] + '/remove' + str(d['remove_count']), 'wall', d, p)
csv_out('search_efficiency.csv', records)

groups = []
for key in sorted(set((r['study'], r['arm'], r['regime']) for r in records)):
    rows = [r for r in records if (r['study'], r['arm'], r['regime']) == key]
    fields = [k for k,v in rows[0].items() if isinstance(v,(int,float)) and k not in ('seed',)]
    g = dict(study=key[0], arm=key[1], regime=key[2], n=len(rows))
    g.update({k:mean([r[k] for r in rows if r[k] is not None]) for k in fields})
    g['pooled_best_improvement_rate'] = sum(r['accepted_best'] for r in rows)/sum(r['iterations'] for r in rows)
    g['pooled_working_acceptance_rate'] = sum(r['accepted_working'] for r in rows)/sum(r['iterations'] for r in rows)
    groups.append(g)

signal = list(csv.DictReader((RESULTS / 'training_signal_20261022/forward_metrics.csv').open(encoding='utf-8-sig')))
forward = [float(r['forward_s']) for r in signal]
metrics = dict(status='LOCAL_EXISTING_RECORDS_ONLY', training_inference_search_evaluation_calls=0,
               aggregation='Arithmetic means of per-cell values; pooled ratios separately named; null means unknown.',
               profile_timing=timing, search_groups=groups,
               training_signal_forward=dict(n=len(forward), first_s=forward[0], all_mean_s=mean(forward),
                                            remaining_n=len(forward)-1, remaining_mean_s=mean(forward[1:]),
                                            remaining_median_s=statistics.median(forward[1:]),
                                            remaining_min_s=min(forward[1:]), remaining_max_s=max(forward[1:])),
               unknown=['standalone sorting wall time for current base', 'current insertion-position feasibility rate',
                        'current route-oracle cache-miss time', 'full acceptance-audit cumulative wall time',
                        'true best-insertion top8 coverage and decision regret'])
save('metrics.json', metrics)
print(json.dumps(dict(profile_rows=len(timing), search_cells=len(records), search_groups=len(groups),
                      signal=metrics['training_signal_forward']), ensure_ascii=False))
