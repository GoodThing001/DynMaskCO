from collections import defaultdict
import csv
from statistics import fmean

import base_report


def write_csv(path,rows):
    fields=list(dict.fromkeys(key for row in rows for key in row))
    with path.open('x',encoding='utf8',newline='') as stream:
        writer=csv.DictWriter(stream,fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)


def decision(cells,terminals,folder):
    blocks=defaultdict(dict)
    sources={}
    rows,component_rows=[],[]
    gain_groups=defaultdict(lambda:defaultdict(lambda:defaultdict(list)))
    for cell in cells:
        terminal=terminals[cell['id']]
        key=cell['geometry'],cell['case'],cell['block_seed']
        arm=cell['arm']
        initial=terminal['history'][0]
        source=(initial['routes'],initial['score'])
        if sources.setdefault(key,source)!=source:
            raise ValueError('Four-arm replay initial states differ')
        blocks[key][arm]=base_report.endpoint(terminal)
        blocks[key]['ALNS60']=base_report.scores(cell['archived60_score'],cell['archived60_distance'],[])
        pipeline=terminal['pipeline']
        components={name:sum(r['gain_U'] for r in pipeline['records'] if r['component']==name)
                    for name in ('native','long','rr','swap')}
        for name,gain in components.items():
            gain_groups[arm][cell['geometry']][name].append(gain)
        segment_gains={segment:sum(r['gain_U'] for r in pipeline['records'] if r['segment']==segment)
                       for segment in (0,1)}
        rows.append(dict(id=cell['id'],geometry=cell['geometry'],block_seed=cell['block_seed'],arm=arm,
            archive=cell['archive'],source_cell=cell['source_cell'],source_elapsed_s=cell['source_elapsed_s'],
            initial_U=initial['score']['net_benefit_U'],final_U=terminal['final']['net_benefit_U'],
            archived_alns60_U=cell['archived60_score']['net_benefit_U'],
            direct_gain_U=terminal['final']['net_benefit_U']-initial['score']['net_benefit_U'],
            first_segment_gain_U=segment_gains[0],second_segment_gain_U=segment_gains[1],
            unused_window_s=sum(max(0,w['deadline_s']-w['finished_s']) for w in pipeline['windows']),
            **{name+'_gain_U':gain for name,gain in components.items()},**pipeline['state']))
        for record in pipeline['records']:
            component_rows.append(dict(id=cell['id'],geometry=cell['geometry'],arm=arm,
                segment=record['segment'],component=record['component'],status=record['status'],
                started_s=record.get('started_s'),finished_s=record.get('finished_s'),
                deadline_s=record.get('deadline_s'),gain_U=record['gain_U'],
                acceptances=record['acceptances'],native_prefixes=record.get('native',{}).get('native_prefixes',0),
                native_truncated=record.get('native',{}).get('native_truncated',0),
                route_requests=record.get('counts',{}).get('route_requests',record.get('counts',{}).get('strict_requests',0))))
    write_csv(folder/'screen_components.csv',rows)
    write_csv(folder/'component_calls.csv',component_rows)
    pairs={
        'core_split_minus_full_split':('CORE_SPLIT','FULL_SPLIT'),
        'core_minus_full_continuous':('CORE','FULL'),
        'full_split_minus_continuous':('FULL_SPLIT','FULL'),
        'core_split_minus_continuous':('CORE_SPLIT','CORE'),
        **{arm.lower()+'_minus_archived_alns60':(arm,'ALNS60')
           for arm in ('FULL','CORE','FULL_SPLIT','CORE_SPLIT')}}
    comparisons={name:base_report.stats(base_report.comparisons(blocks,*pair)) for name,pair in pairs.items()}
    choice=comparisons['core_split_minus_full_split']
    checks=dict(mean=choice['mean']['U']>=-5,worst_geometry=choice['worst']>=-25)
    component_gains={arm:{name:fmean(fmean(data[name]) for data in geometries.values())
                    for name in ('native','long','rr','swap')} for arm,geometries in gain_groups.items()}
    return dict(decision='ECONOMIC_TIMING_SCREEN_COMPLETE',selected='CORE' if all(checks.values()) else 'FULL',
        checks=checks,selection_basis='CORE_SPLIT_MINUS_FULL_SPLIT',comparisons=comparisons,
        component_gains=component_gains,evidence='ARCHIVED_ALNS58_FOUR_ARM_REPLAY',
        online_effect_estimate='NOT_ESTIMATED',split_comparison='RESTART_AND_WINDOW_DIAGNOSTIC_ONLY',
        shared_limits=dict(native_prefixes=500000,native_strict=400000,long_requests=180000,
                           rr_requests=180000,swap_requests=180000),
        per_call_round_limits=dict(native=8,long=2,rr=2,swap=2),
        search_state_reset_each_call=True,idle_first_segment='WAIT_UNTIL_GLOBAL_59')


base_report.probe_decision=decision
close=base_report.close
