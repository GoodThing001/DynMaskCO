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
        arms['ALNS_PAIRONLY'] = base_report.endpoint(terminal)
        arms['ALNS55'] = base_report.baseline(terminal)
        arms['ALNS60'] = base_report.scores(cell['archived60_score'], cell['archived60_distance'], [])
        arms['ARCHIVED_RR_SWAP'] = base_report.scores(cell['archived_rr_score'], cell['archived_rr_distance'], [])
        arms['ARCHIVED_FULL'] = base_report.scores(cell['archived_full_score'],cell['archived_full_distance'],[])
        tail = terminal['pipeline']
        rr = terminal['ejection']
        swap = rr['extra']
        native_count = len(tail['history'])-len(rr['history'])
        native_history = tail['history'][:native_count]
        rows.append(dict(id=cell['id'], geometry=cell['geometry'], block_seed=cell['block_seed'],
            source_cell=cell['source_cell'], source_elapsed_s=cell['source_elapsed_s'],
            alns55_U=arms['ALNS55']['U'], archived_alns60_U=arms['ALNS60']['U'],
            tail_U=arms['ALNS_PAIRONLY']['U'],
            opportunity_cost_U=arms['ALNS60']['U']-arms['ALNS55']['U'],
            corrected_gain_U=arms['ALNS_PAIRONLY']['U']-arms['ALNS60']['U'],
            native_gain_U=(native_history[-1]['score']['net_benefit_U']-arms['ALNS55']['U']) if native_history else 0,
            native_truncated=tail['native'].get('native_truncated',0),
            native_prefixes=tail['native'].get('native_prefixes',0),
            native_groups_2=tail['native'].get('native_groups_2',0),
            native_groups_3=tail['native'].get('native_groups_3',0),
            native_prefixes_2=tail['native'].get('native_prefixes_2',0),
            native_prefixes_3=tail['native'].get('native_prefixes_3',0),
            native_truncated_2=tail['native'].get('native_truncated_2',0),
            native_truncated_3=tail['native'].get('native_truncated_3',0),
            archived_full_U=arms['ARCHIVED_FULL']['U'],
            archived_full_minus_paironly_U=arms['ARCHIVED_FULL']['U']-arms['ALNS_PAIRONLY']['U'],
            archived_full_native_gain_U=cell['archived_full_native_gain_U'],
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
            archived_rr_swap_U=arms['ARCHIVED_RR_SWAP']['U'],
            native_pipeline_minus_archived_rr_swap_U=arms['ALNS_PAIRONLY']['U']-arms['ARCHIVED_RR_SWAP']['U']))
    with (folder/'paironly_components.csv').open('x', encoding='utf8', newline='') as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    corrected = base_report.stats(base_report.comparisons(blocks, 'ALNS_PAIRONLY', 'ALNS60'))
    direct = base_report.stats(base_report.comparisons(blocks, 'ALNS_PAIRONLY', 'ALNS55'))
    opportunity = base_report.stats(base_report.comparisons(blocks, 'ALNS60', 'ALNS55'))
    native_comparison = base_report.stats(base_report.comparisons(blocks, 'ALNS_PAIRONLY', 'ARCHIVED_RR_SWAP'))
    full_comparison=base_report.stats(base_report.comparisons(blocks,'ARCHIVED_FULL','ALNS_PAIRONLY'))
    return dict(decision='PAIRONLY_ABLATION_COMPLETE',
        evidence='ARCHIVED_REPLAY_OPPORTUNITY_COST_CORRECTED',
        end_to_end_same_batch='NOT_RUN',
        archived_rr_swap_comparison='FIXED_IDENTICAL_START_CROSS_REPLAY',
        candidate_identity='ALNS_PLUS_BOUNDED_LABELLED_PAIR_COLUMNS_SUBSET_PARTITION',
        ablation_identity='TWO_ROUTE_GROUP_ENUMERATION_ONLY',
        archived_full_size_counts='UNKNOWN_NOT_RECORDED',
        promotion_gate='NOT_APPLICABLE_DIAGNOSTIC_ONLY',
        comparisons=dict(tail_minus_archived_alns60=corrected,
                         tail_minus_alns55=direct, archived_alns60_minus_alns55=opportunity,
                         native_pipeline_minus_archived_rr_swap=native_comparison,
                         archived_full_minus_paironly=full_comparison))


base_report.probe_decision = decision
close = base_report.close
