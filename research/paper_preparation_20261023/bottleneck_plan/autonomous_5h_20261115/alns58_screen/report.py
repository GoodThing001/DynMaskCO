from collections import defaultdict
import csv
import base_report


def decision(cells,terminals,folder):
    blocks=defaultdict(dict)
    rows=[]
    for cell in cells:
        terminal=terminals[cell['id']]
        key=cell['geometry'],cell['case'],cell['block_seed']
        arm=cell['arm'];block=blocks[key]
        block[arm]=base_report.endpoint(terminal)
        block['INPUT'+str(cell['cutoff_s'])]=base_report.baseline(terminal)
        block['ALNS60']=base_report.scores(cell['archived60_score'],cell['archived60_distance'],[])
        pipeline=terminal['pipeline'];rr=terminal['ejection'];swap=rr['extra']
        native_count=len(pipeline['history'])-len(rr['history'])
        native=pipeline['history'][:native_count]
        initial=terminal['history'][0]['score']['net_benefit_U']
        rows.append(dict(id=cell['id'],geometry=cell['geometry'],block_seed=cell['block_seed'],
            arm=arm,source_cell=cell['source_cell'],source_elapsed_s=cell['source_elapsed_s'],
            cutoff_s=cell['cutoff_s'],tail_budget_s=cell['seconds'],initial_U=initial,
            final_U=block[arm]['U'],archived60_U=block['ALNS60']['U'],
            opportunity_cost_U=block['ALNS60']['U']-initial,
            corrected_gain_U=block[arm]['U']-block['ALNS60']['U'],
            native_gain_U=native[-1]['score']['net_benefit_U']-initial if native else 0,
            native_acceptances=native_count,native_prefixes=pipeline['native'].get('native_prefixes',0),
            native_truncated=pipeline['native'].get('native_truncated',0),
            reinsertion_gain_U=sum(h['gain_U'] for h in rr['history'])-sum(h['gain_U'] for h in swap['history']),
            swap_gain_U=sum(h['gain_U'] for h in swap['history']),
            swap_acceptances=len(swap['history']),swap_exit=swap['exit']))
    with (folder/'schedule58_components.csv').open('x',encoding='utf8',newline='') as stream:
        writer=csv.DictWriter(stream,fieldnames=list(rows[0]));writer.writeheader();writer.writerows(rows)
    pairs={
        'late58_minus_archived_alns60':('LATE58','ALNS60'),
        'control55_minus_archived_alns60':('CONTROL55','ALNS60'),
        'late58_minus_control55':('LATE58','CONTROL55'),
        'source58_minus_source55':('INPUT58','INPUT55'),
        'late58_tail_gain':('LATE58','INPUT58'),
        'control55_tail_gain':('CONTROL55','INPUT55'),
        'alns60_minus_source58_opportunity':('ALNS60','INPUT58'),
        'alns60_minus_source55_opportunity':('ALNS60','INPUT55')}
    groups={name:base_report.comparisons(blocks,*arms) for name,arms in pairs.items()}
    groups['late_minus_control_tail_gain']={g:{
        k:row[k]-groups['source58_minus_source55'][g][k] for k in row}
        for g,row in groups['late58_minus_control55'].items()}
    comparisons={name:base_report.stats(group) for name,group in groups.items()}
    late=comparisons['late58_minus_archived_alns60']
    checks=dict(mean=late['mean']['U']>=15,improved=late['improved']>=6,worst=late['worst']>=-25,
                late_beats_control=comparisons['late58_minus_control55']['mean']['U']>0)
    return dict(decision='ALNS58_SCREEN_COMPLETE',checks=checks,
        selected='ALNS58' if all(checks.values()) else 'BASE',comparisons=comparisons,
        evidence='ARCHIVED_TRAJECTORY_CUTOFF_PAIRED_REPLAY',end_to_end_same_batch='NOT_RUN',
        cutoffs=[55,58],additional_cutoff_search='NONE',
        decomposition='endpoint difference = source58-source55 + tail gain difference')


base_report.probe_decision=decision
close=base_report.close
