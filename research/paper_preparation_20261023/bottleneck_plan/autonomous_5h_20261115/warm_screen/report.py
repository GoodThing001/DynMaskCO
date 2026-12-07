from collections import defaultdict
import csv

import base_report


def decision(cells,terminals,folder):
    blocks=defaultdict(dict)
    initial={}
    phases=[]
    for cell in cells:
        terminal=terminals[cell['id']]
        key=(cell['geometry'],cell['case'],cell['block_seed'])
        blocks[key][cell['arm']]=base_report.endpoint(terminal)
        source=base_report.baseline(terminal)
        if initial.setdefault(key,source)!=source:
            raise ValueError('Warm screen starts differ')
        parts=terminal['ejection']['phases']
        phases.append(dict(id=cell['id'],geometry=cell['geometry'],arm=cell['arm'],
            warm_gain_U=sum(h['gain_U'] for h in parts.get('warm',{}).get('history',[])),
            reinsertion_gain_U=sum(h['gain_U'] for h in parts['reinsertion']['history']),
            swap_gain_U=sum(h['gain_U'] for h in parts['swap']['history']),
            warm_exit=parts.get('warm',{}).get('exit'),warm_wall_s=parts.get('warm',{}).get('elapsed_s'),
            initial_audit_s=terminal['timing']['initial_audit_outside_replay_s']))
    with (folder/'warm_components.csv').open('x',encoding='utf8',newline='') as stream:
        writer=csv.DictWriter(stream,fieldnames=list(phases[0]));writer.writeheader();writer.writerows(phases)
    stats=base_report.stats(base_report.comparisons(blocks,'WARM','CONTROL'))
    checks=dict(mean=stats['mean']['U']>=15,improved=stats['improved']>=6,worst=stats['worst']>=-25)
    return dict(decision='WARM_SCREEN_COMPLETE',comparisons=dict(warm_minus_control=stats),
                checks=checks,selected='WARM' if all(checks.values()) else 'BASE')


base_report.probe_decision=decision
close=base_report.close
