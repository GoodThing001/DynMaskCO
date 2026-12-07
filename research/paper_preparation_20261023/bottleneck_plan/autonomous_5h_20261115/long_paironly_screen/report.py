from collections import defaultdict
import csv

import base_report


def decision(cells, terminals, folder):
    blocks = defaultdict(dict)
    rows = []
    for cell in cells:
        terminal = terminals[cell['id']]
        key = cell['geometry'], cell['case'], cell['block_seed']
        arms = blocks[key]
        arms['LONG_PAIRONLY'] = base_report.endpoint(terminal)
        arms['ALNS58'] = base_report.baseline(terminal)
        arms['ALNS60'] = base_report.scores(cell['archived60_score'], cell['archived60_distance'], [])
        arms['ARCHIVED_FULL'] = base_report.scores(cell['archived_full_score'],cell['archived_full_distance'],[])
        tail = terminal['pipeline']
        rr = terminal['ejection']
        swap = rr['extra']
        long_tail=tail['long_tail']
        native_count = len(tail['history'])-len(rr['history'])-len(long_tail['history'])
        native_history = tail['history'][:native_count]
        rows.append(dict(id=cell['id'], geometry=cell['geometry'], block_seed=cell['block_seed'],
            source_cell=cell['source_cell'], source_elapsed_s=cell['source_elapsed_s'],
            alns55_U=arms['ALNS58']['U'], archived_alns60_U=arms['ALNS60']['U'],
            tail_U=arms['LONG_PAIRONLY']['U'],
            opportunity_cost_U=arms['ALNS60']['U']-arms['ALNS58']['U'],
            corrected_gain_U=arms['LONG_PAIRONLY']['U']-arms['ALNS60']['U'],
            native_gain_U=(native_history[-1]['score']['net_benefit_U']-arms['ALNS58']['U']) if native_history else 0,
            native_truncated=tail['native'].get('native_truncated',0),
            native_prefixes=tail['native'].get('native_prefixes',0),
            archived_full_U=arms['ARCHIVED_FULL']['U'],
            archived_full_minus_paironly_U=arms['ARCHIVED_FULL']['U']-arms['LONG_PAIRONLY']['U'],
            long_tail_gain_U=sum(h['gain_U'] for h in long_tail['history']),
            long_tail_acceptances=len(long_tail['history']),
            long_tail_exit=long_tail['exit'],
            long_tail_requests=long_tail['counts'].get('route_requests',0),
            archived_full_native_gain_U=cell['archived_full_native_gain_U'],
            archived_full_long_gain_U=cell['archived_full_long_gain_U'],
            native_groups_2=tail['native'].get('native_groups_2',0),
            native_groups_3=tail['native'].get('native_groups_3',0),
            native_prefixes_2=tail['native'].get('native_prefixes_2',0),
            native_prefixes_3=tail['native'].get('native_prefixes_3',0),
            native_truncated_2=tail['native'].get('native_truncated_2',0),
            native_truncated_3=tail['native'].get('native_truncated_3',0),
            archived_full_rr_gain_U=cell['archived_full_rr_gain_U'],
            archived_full_swap_gain_U=cell['archived_full_swap_gain_U'],
            archived_full_native_groups=cell['archived_full_native'].get('native_groups',0),
            archived_full_native_prefixes=cell['archived_full_native'].get('native_prefixes',0),
            archived_full_native_truncated=cell['archived_full_native'].get('native_truncated',0),
            archived_full_groups_2='UNKNOWN',archived_full_groups_3='UNKNOWN',
            native_acceptances=len(native_history),
            reinsertion_gain_U=sum(h['gain_U'] for h in rr['history'])-sum(h['gain_U'] for h in swap['history']),
            swap_gain_U=sum(h['gain_U'] for h in swap['history']),
            swap_acceptances=len(swap['history']), swap_exit=swap['exit'],
            source_cutoff_s=cell['cutoff_s'],tail_budget_s=cell['seconds']))
    with (folder/'long_paironly_components.csv').open('x', encoding='utf8', newline='') as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    corrected = base_report.stats(base_report.comparisons(blocks, 'LONG_PAIRONLY', 'ALNS60'))
    direct = base_report.stats(base_report.comparisons(blocks, 'LONG_PAIRONLY', 'ALNS58'))
    opportunity = base_report.stats(base_report.comparisons(blocks, 'ALNS60', 'ALNS58'))
    full_comparison=base_report.stats(base_report.comparisons(blocks,'ARCHIVED_FULL','LONG_PAIRONLY'))
    return dict(decision='LONG_PAIRONLY_ABLATION_COMPLETE',
        evidence='ARCHIVED_REPLAY_OPPORTUNITY_COST_CORRECTED',
        end_to_end_same_batch='NOT_RUN',
        archived_full_comparison='FIXED_IDENTICAL_ALNS58_START_CROSS_REPLAY',
        candidate_identity='ALNS58_PAIR_NATIVE_LONG_TAIL_RR_SWAP',
        promotion_gate='NOT_APPLICABLE_FINAL_DIAGNOSTIC_ONLY',
        experiment_role='DEVELOPMENT_ARCHIVED_SCREEN_NOT_CONFIRMATION',
        archived_full_size_counts='UNKNOWN_NOT_RECORDED',
        comparisons=dict(tail_minus_archived_alns60=corrected,
                         tail_minus_alns58=direct, archived_alns60_minus_alns58=opportunity,
                         archived_full_minus_paironly=full_comparison))


base_report.probe_decision = decision
close = base_report.close
