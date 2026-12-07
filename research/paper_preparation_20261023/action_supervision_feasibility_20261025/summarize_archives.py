"""Summarize archived insertion rows without importing routing or model code."""
import csv
import json
from collections import Counter, defaultdict
from pathlib import Path


ROOT = Path(__file__).resolve().parents[3]
OUT = Path(__file__).resolve().parent
PHASE_A = ROOT / 'research/paper_preparation_20261023/economic_shortlist_diagnostic_20261024'
T2 = ROOT / 'C-VRP_Cold-chainVehicleRoutingProblem/results/static_delivery/action_utility_calibration_20261024/t2_02'


def main():
    plan = json.loads((PHASE_A / 'plan.json').read_text(encoding='utf-8-sig'))
    contexts = {c['id']: c for c in plan['contexts']}
    with (PHASE_A / 'outputs/positions.csv').open(encoding='utf-8-sig', newline='') as stream:
        rows = list(csv.DictReader(stream))
    for number, row in enumerate(rows, 2):
        row['source_csv_line'] = number
    t2_rows = json.loads((T2 / 'outputs/per_action_set.json').read_text(encoding='utf-8-sig'))
    lists = {(r['context'], int(r['customer']), r['arm']): set(map(tuple, r['shortlists'])) for r in t2_rows}
    partial = {}
    input_groups = defaultdict(list)
    for cid, context in contexts.items():
        removed = set(context['removed'])
        partial[cid] = [r for original in context['before_routes'] if (r := [i for i in original if i not in removed])]
        visible_edges = Counter()
        for route in context['before_routes']:
            for a, b in zip([0] + route, route + [0]):
                if a not in removed and b not in removed:
                    visible_edges[a, b] += 1
                    visible_edges[b, a] += 1
        key = (context['case'], tuple(sorted(removed)), tuple(sorted(visible_edges.items())))
        input_groups[key].append(cid)
    grouped = defaultdict(list)
    for row in rows:
        if row['kind'] == 'existing' and ((row['a'] == '0') != (row['b'] == '0')):
            grouped[row['context'], int(row['customer']), int(row['route_id'])].append(row)
    counts = {case: Counter() for case in ('r101', 'r201', 'rc101', 'rc201')}
    evidence = []
    for (cid, customer, rid), group in grouped.items():
        if len(group) != 2:
            continue
        a, b = sorted(group, key=lambda r: int(r['position']))
        if (a['a'], a['b']) != (b['b'], b['a']):
            continue
        route = partial[cid][rid]
        if len(route) != 1 or (int(a['a']), int(a['b']), int(b['a']), int(b['b'])) != (0, route[0], route[0], 0):
            raise ValueError('Archived singleton-pair grouping contradicts saved visible routes')
        counter = counts[a['case']]
        counter['reverse_pairs'] += 1
        feasible_count = sum(r['feasible'] == 'True' for r in (a, b))
        counter[f'feasible_{feasible_count}'] += 1
        if feasible_count != 2:
            continue
        gap = float(b['delta_U']) - float(a['delta_U'])
        if abs(gap) <= 1e-7:
            counter['both_feasible_equal_U'] += 1
            continue
        counter['both_feasible_unequal_U'] += 1
        record = dict(context=cid, case=a['case'], customer=customer, route_id=rid,
                      visible_customer=route[0], source_before_routes=contexts[cid]['source_path'],
                      left_source_csv_line=a['source_csv_line'], right_source_csv_line=b['source_csv_line'],
                      left_route=f'{customer},{route[0]}', right_route=f'{route[0]},{customer}',
                      right_minus_left_U=gap,
                      old_dev09_H_right_minus_left=float(b['H_priority']) - float(a['H_priority']))
        for prefix, row in (('left', a), ('right', b)):
            for field in ('delta_U', 'delta_quality_loss_U', 'delta_distance_cost_U', 'delta_refrigeration_U', 'H_rank'):
                record[f'{prefix}_{field}'] = float(row[field]) if field != 'H_rank' else int(row[field])
            for arm in ('H', 'C', 'N', 'A'):
                record[f't2_{arm}_{prefix}_in_top8'] = (rid, int(row['position'])) in lists[cid, customer, arm]
        evidence.append(record)
    evidence.sort(key=lambda r: (r['context'], r['customer'], r['route_id']))
    with (OUT / 'structural_collision_examples.csv').open('w', encoding='utf-8-sig', newline='') as stream:
        writer = csv.DictWriter(stream, fieldnames=list(evidence[0]))
        writer.writeheader()
        writer.writerows(evidence)
    summary = dict(
        status='EVIDENCE_ONLY_UNCHANGED_B_DIRECTED_RANKING_NOT_FULLY_EXPRESSIBLE',
        source_positions='research/paper_preparation_20261023/economic_shortlist_diagnostic_20261024/outputs/positions.csv',
        source_contexts='research/paper_preparation_20261023/economic_shortlist_diagnostic_20261024/plan.json',
        source_t2_shortlists='C-VRP_Cold-chainVehicleRoutingProblem/results/static_delivery/action_utility_calibration_20261024/t2_02/outputs/per_action_set.json',
        archived_position_rows=len(rows), existing_position_rows=sum(r['kind'] == 'existing' for r in rows),
        singleton_rows=sum(r['kind'] == 'singleton' for r in rows), contexts=len(contexts),
        per_case={c: dict(n) for c, n in counts.items()},
        total_reverse_pairs=sum(c['reverse_pairs'] for c in counts.values()),
        both_feasible_unequal_U=len(evidence),
        unequal_pair_contexts=len({r['context'] for r in evidence}),
        unequal_pair_action_sets=len({(r['context'], r['customer']) for r in evidence}),
        t2_H_membership=dict(
            both_in=sum(r['t2_H_left_in_top8'] and r['t2_H_right_in_top8'] for r in evidence),
            exactly_one_in=sum(r['t2_H_left_in_top8'] != r['t2_H_right_in_top8'] for r in evidence),
            neither_in=sum(not r['t2_H_left_in_top8'] and not r['t2_H_right_in_top8'] for r in evidence)),
        duplicate_visible_input_context_groups=[v for v in input_groups.values() if len(v) > 1],
        duplicate_input_scope='16 archived first-reconstruction inputs, fixed main condition; no inference about later repair states',
        evidence_selection='All archived singleton-route reverse position pairs; retain all both-feasible gaps above existing EPS1e-7',
        new_model_forwards=0, weight_loads=0, fits=0, training_updates=0,
        route_evaluations=0, searches=0, new_labels=0, new_validation_configurations=0,
        archived_U_reaudited=False, U_authority='existing phase-A independent audit, not recalculated here',
        budget=[16, 5, 4, 4], monitor='PAUSED', formal_test_enabled=False)
    (OUT / 'archived_evidence_summary.json').write_text(json.dumps(summary, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(json.dumps(summary, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
