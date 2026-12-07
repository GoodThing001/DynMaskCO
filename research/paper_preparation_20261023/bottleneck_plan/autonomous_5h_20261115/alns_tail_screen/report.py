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
        arms['ALNS_TAIL'] = base_report.endpoint(terminal)
        arms['ALNS55'] = base_report.baseline(terminal)
        arms['ALNS60'] = base_report.scores(cell['archived60_score'], cell['archived60_distance'], [])
        tail = terminal['ejection']
        rr, swap = tail['phases']['reinsertion'], tail['phases']['swap']
        rows.append(dict(id=cell['id'], geometry=cell['geometry'], block_seed=cell['block_seed'],
            source_cell=cell['source_cell'], source_elapsed_s=cell['source_elapsed_s'],
            alns55_U=arms['ALNS55']['U'], archived_alns60_U=arms['ALNS60']['U'],
            tail_U=arms['ALNS_TAIL']['U'],
            opportunity_cost_U=arms['ALNS60']['U']-arms['ALNS55']['U'],
            corrected_gain_U=arms['ALNS_TAIL']['U']-arms['ALNS60']['U'],
            reinsertion_gain_U=sum(h['gain_U'] for h in rr['history']),
            swap_gain_U=sum(h['gain_U'] for h in swap['history']),
            swap_acceptances=len(swap['history']), swap_exit=swap['termination_reason'],
            swap_start_s=tail['swap_start_s'], swap_deadline_s=tail['swap_deadline_s']))
    with (folder/'alns_tail_components.csv').open('x', encoding='utf8', newline='') as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    corrected = base_report.stats(base_report.comparisons(blocks, 'ALNS_TAIL', 'ALNS60'))
    direct = base_report.stats(base_report.comparisons(blocks, 'ALNS_TAIL', 'ALNS55'))
    opportunity = base_report.stats(base_report.comparisons(blocks, 'ALNS60', 'ALNS55'))
    checks = dict(mean=corrected['mean']['U']>=15, improved=corrected['improved']>=6,
                  worst=corrected['worst']>=-25)
    return dict(decision='ALNS_TAIL_SCREEN_COMPLETE',
        evidence='ARCHIVED_REPLAY_OPPORTUNITY_COST_CORRECTED',
        end_to_end_same_batch='NOT_RUN',
        comparisons=dict(tail_minus_archived_alns60=corrected,
                         tail_minus_alns55=direct, archived_alns60_minus_alns55=opportunity),
        checks=checks, selected='ALNS_TAIL' if all(checks.values()) else 'BASE')


base_report.probe_decision = decision
close = base_report.close
