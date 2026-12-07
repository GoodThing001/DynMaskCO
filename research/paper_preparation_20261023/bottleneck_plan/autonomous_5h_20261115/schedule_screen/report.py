from collections import defaultdict
from statistics import fmean
import csv

import base_report
from stage_plan import SOURCE


def decision(cells,terminals,folder):
    blocks=defaultdict(dict)
    inputs=defaultdict(dict)
    components=[]
    for cell in cells:
        terminal=terminals[cell['id']]
        key=(cell['geometry'],cell['case'],cell['block_seed'])
        blocks[key][cell['arm']]=base_report.endpoint(terminal)
        inputs[key][cell['arm']]=base_report.baseline(terminal)
        pipeline=terminal['pipeline']
        addon=pipeline['ejection']
        extra=addon['extra']
        swap_gain=sum(h['gain_U'] for h in extra['history'])
        reinsertion_gain=sum(h['gain_U'] for h in addon['history'])-swap_gain
        total=terminal['final']['net_benefit_U']-terminal['history'][0]['score']['net_benefit_U']
        components.append(dict(id=cell['id'],geometry=cell['geometry'],arm=cell['arm'],
            source_U=terminal['history'][0]['score']['net_benefit_U'],final_U=terminal['final']['net_benefit_U'],
            native_gain_U=total-reinsertion_gain-swap_gain,reinsertion_gain_U=reinsertion_gain,
            swap_gain_U=swap_gain,swap_exit=extra['exit'],
            native_prefixes=pipeline['native'].get('native_prefixes',0),
            final_absolute_s=cell['cutoff_s']+terminal['timing']['search_finished_s']))
    with (folder/'schedule_components.csv').open('x',encoding='utf8',newline='') as stream:
        writer=csv.DictWriter(stream,fieldnames=list(components[0]))
        writer.writeheader()
        writer.writerows(components)
    comparison=base_report.stats(base_report.comparisons(blocks,'S50','S55'))
    input_comparison=base_report.stats(base_report.comparisons(inputs,'S50','S55'))
    with (SOURCE/'matrix_status.csv').open(encoding='utf8') as stream:
        alns={(r['geometry'],r['case'],int(r['block_seed'])):float(r['U'])
              for r in csv.DictReader(stream) if r['arm']=='ALNS'}
    descriptive={}
    for arm in ('S50','S55'):
        bygeo=defaultdict(list)
        for key,versions in blocks.items():
            bygeo[key[0]].append(versions[arm]['U']-alns[key])
        means={g:fmean(v) for g,v in bygeo.items()}
        descriptive[arm]=dict(mean=fmean(means.values()),improved=sum(v>1e-7 for v in means.values()),by_geometry=means)
    checks=dict(mean=comparison['mean']['U']>=15,improved=comparison['improved']>=6,worst=comparison['worst']>=-25)
    return dict(decision='SCHEDULE_SCREEN_COMPLETE',comparisons=dict(S50_minus_S55=comparison),
        input_comparison=input_comparison,archived_ALNS_descriptive=descriptive,
        exploratory_selection_checks=checks,selected='S50' if all(checks.values()) else 'S55')


base_report.probe_decision=decision
close=base_report.close
