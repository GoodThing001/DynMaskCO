from collections import defaultdict
import csv

import base_report


def decision(cells,terminals,folder):
    blocks=defaultdict(dict)
    initials={}
    rows=[]
    for cell in cells:
        terminal=terminals[cell['id']]
        key=cell['geometry'],cell['case'],cell['block_seed']
        blocks[key][cell['arm']]=base_report.endpoint(terminal)
        initial=base_report.baseline(terminal)
        if initials.setdefault(key,initial)!=initial:
            raise ValueError('Iterative SWAP starting states differ')
        tail=terminal['ejection'];rr=tail['phases']['reinsertion'];swap=tail['phases']['swap']
        rows.append(dict(id=cell['id'],geometry=cell['geometry'],arm=cell['arm'],
            reinsertion_gain_U=sum(h['gain_U'] for h in rr['history']),
            swap_gain_U=sum(h['gain_U'] for h in swap['history']),swap_acceptances=len(swap['history']),
            reached_acceptance_cap=swap['reached_acceptance_cap'],swap_exit=swap['termination_reason'],
            swap_requests=swap['counts'].get('route_requests',0),swap_start_s=tail['swap_start_s'],
            swap_deadline_s=tail['swap_deadline_s']))
    with (folder/'iter_components.csv').open('x',encoding='utf8',newline='') as stream:
        writer=csv.DictWriter(stream,fieldnames=list(rows[0]));writer.writeheader();writer.writerows(rows)
    stats=base_report.stats(base_report.comparisons(blocks,'ITER','CONTROL'))
    checks=dict(mean=stats['mean']['U']>=15,improved=stats['improved']>=6,worst=stats['worst']>=-25)
    return dict(decision='ITER_SCREEN_COMPLETE',comparisons=dict(iter_minus_control=stats),
                checks=checks,selected='ITER' if all(checks.values()) else 'BASE')


base_report.probe_decision=decision
close=base_report.close
