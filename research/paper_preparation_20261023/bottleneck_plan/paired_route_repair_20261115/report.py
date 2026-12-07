from collections import defaultdict
from statistics import fmean

import base_report


def decision(cells, terminals, folder):
    blocks=defaultdict(dict)
    for c in cells:
        t=terminals[c['id']]
        key=(c['geometry'],c['case'],c['block_seed'])
        blocks[key][c['arm']]=base_report.endpoint(t)
    differences={}
    for name,left,right in [('donor_R8','D12_R8','D4_R8'),('donor_R12','D12_R12','D4_R12'),
                           ('receiver_D4','D4_R12','D4_R8'),('receiver_D12','D12_R12','D12_R8'),
                           ('joint','D12_R12','D4_R8'),('repair','PAIR','CONTINUE')]:
        differences[name]=base_report.stats(base_report.comparisons(blocks,left,right))
    interaction={g:differences['donor_R12']['by_geometry'][g]['U']-v['U']
                 for g,v in differences['donor_R8']['by_geometry'].items()}
    repair=differences['repair']
    bygeo=repair['by_geometry']
    wins={g:sum(v['PAIR']['U']>v['CONTINUE']['U']+1e-7 for k,v in blocks.items() if k[0]==g)
          for g in ('XTW-n125','XTW-n115')}
    witnesses=defaultdict(list)
    for c in cells:
        if c['arm']!='PAIR':
            continue
        t=terminals[c['id']]
        before=t['history'][0]['score']
        for h in t['ejection']['history']:
            after=h['score']
            geo=c['geometry']
            if geo=='XTW-n125' and after['used_vehicles']<before['used_vehicles'] and not h['original_order_expressible'] and t['distance_decomposition']['roundtrip_depot_km']<t['initial_distance']['roundtrip_depot_km']:
                witnesses[geo].append(c['id'])
            if geo=='XTW-n115' and after['used_vehicles']==before['used_vehicles'] and after['quality_loss_value_U']<before['quality_loss_value_U']:
                witnesses[geo].append(c['id'])
    checks=dict(mean=repair['mean']['U']>=30,geometries=repair['improved']>=6,
        n125=bygeo['XTW-n125']['U']>=125 and wins['XTW-n125']>=2 and bool(witnesses['XTW-n125']),
        n115=bygeo['XTW-n115']['U']>=50 and wins['XTW-n115']>=2 and bool(witnesses['XTW-n115']))
    return dict(decision='ELIGIBLE_FOR_ONLINE_PROPOSAL' if all(checks.values()) else 'STOP_MECHANISM_SCREEN',
        comparisons=differences,interaction=dict(mean=fmean(interaction.values()),by_geometry=interaction),
        checks=checks,paired_seed_wins=wins,mechanism_witnesses=dict(witnesses))


base_report.probe_decision=decision
close=base_report.close
