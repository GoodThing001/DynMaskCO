from collections import defaultdict
from statistics import fmean
import csv

import base_report


def decision(cells,terminals,folder):
    blocks=defaultdict(dict)
    source_values={}
    first=[]
    for cell in cells:
        terminal=terminals[cell['id']]
        key=(cell['geometry'],cell['case'],cell['block_seed'])
        blocks[key][cell['arm']]=base_report.endpoint(terminal)
        initial=base_report.baseline(terminal)
        if source_values.setdefault(key,initial)!=initial:
            raise ValueError('Ranking arms use different initial states')
        ranking=terminal['ejection']['sweeps'][0]
        economic,distance=ranking['economic_winner'],ranking['distance_winner']
        first.append(dict(id=cell['id'],geometry=cell['geometry'],case=cell['case'],
            block_seed=cell['block_seed'],arm=cell['arm'],complete_scan=ranking['complete_scan'],
            positive_candidates=ranking['positive_candidates'],cut_reason=ranking['cut_reason'],
            route_requests=ranking['cumulative_route_requests'],
            economic_net_gain_U=economic['net_gain_U'] if economic else 0.0,
            economic_distance_gain_km=economic['distance_gain_km'] if economic else 0.0,
            distance_net_gain_U=distance['net_gain_U'] if distance else 0.0,
            distance_distance_gain_km=distance['distance_gain_km'] if distance else 0.0,
            selection_regret_U=ranking['selection_regret_U'],ranking_reversal=ranking['ranking_reversal'],
            economic_regret_positive=ranking['economic_regret_positive'],
            different_winners=ranking['different_winners']))
    with (folder/'first_sweep_rankings.csv').open('x',encoding='utf8',newline='') as stream:
        writer=csv.DictWriter(stream,fieldnames=list(first[0]))
        writer.writeheader()
        writer.writerows(first)
    metrics=base_report.stats(base_report.comparisons(blocks,'ECONOMIC','DISTANCE'))
    paired_first=defaultdict(dict)
    for row in first:
        paired_first[row['geometry'],row['case'],row['block_seed']][row['arm']]=row
    paired_complete=0
    for versions in paired_first.values():
        if all(row['complete_scan'] for row in versions.values()):
            paired_complete+=1
            left,right=versions['ECONOMIC'],versions['DISTANCE']
            for field in ('positive_candidates','economic_net_gain_U','economic_distance_gain_km',
                          'distance_net_gain_U','distance_distance_gain_km'):
                if abs(left[field]-right[field])>1e-7:
                    raise ValueError('Completed first-sweep candidate pools disagree')
    ranks={}
    for arm in ('ECONOMIC','DISTANCE'):
        rows=[r for r in first if r['arm']==arm]
        bygeo=defaultdict(list)
        for r in rows:
            bygeo[r['geometry']].append(r)
        geos={g:dict(mean_regret_U=fmean(r['selection_regret_U'] for r in rr),
                     reversals=sum(r['ranking_reversal'] for r in rr),
                     positive_regrets=sum(r['economic_regret_positive'] for r in rr),
                     complete_scans=sum(r['complete_scan'] for r in rr)) for g,rr in bygeo.items()}
        ranks[arm]=dict(mean_regret_U=fmean(v['mean_regret_U'] for v in geos.values()),
            reversals=sum(r['ranking_reversal'] for r in rows),
            positive_regrets=sum(r['economic_regret_positive'] for r in rows),
            complete_scans=sum(r['complete_scan'] for r in rows),by_geometry=geos)
    return dict(decision='RANKING_SCREEN_COMPLETE',comparisons=dict(economic_minus_distance=metrics),
        first_sweep_rankings=ranks,
        paired_complete_first_sweeps=paired_complete,paired_truncated_first_sweeps=len(paired_first)-paired_complete,
        candidate_pool_scope='Each trace compares both rankings on its own identical generated positive-gain pool. Cross-arm wall-clock truncation can yield different prefixes; no full-neighborhood claim.')


base_report.probe_decision=decision
close=base_report.close
