"""Describe audited archived trajectories without reevaluating routes."""
from collections import defaultdict
import csv
import gzip
import json
from pathlib import Path
from statistics import fmean

ROOT=Path(__file__).resolve().parent
BASE=ROOT.parent
MODES=('ARCHIVE_ONLY','BEST_ONLY','RESET_BOTH')


def read(path):
    if path.suffix=='.gz':
        with gzip.open(path,'rt',encoding='utf-8') as f: return json.load(f)
    return json.loads(path.read_text(encoding='utf-8-sig'))


def main():
    mechanism=BASE/'economic_feedback_resume03_20261116/mechanism/probe'
    plan=read(mechanism/'plan.json')
    rows=[]
    components=[]
    for block in plan['blocks']:
        cellroot=mechanism/'recovered/outputs/cells'
        common=read(cellroot/block['common_id']/'terminal.json.gz')
        prefix=common['frozen_state']['best_U']
        candidate=common['economic_candidate']
        q=candidate['score']['net_benefit_U'] if candidate else prefix
        row=dict(block=block['id'],geometry=block['geometry'],seed=block['seed'],candidate_gain_U=q-prefix,
                 prefix_stagnant_iterations=128-common['alns_native_history'][-1]['iteration'])
        for rec in common['pipeline']['records']:
            components.append(dict(dataset='feedback',arm='COMMON',geometry=block['geometry'],seed=block['seed'],
                call=1,component=rec['component'],status=rec['status'],exit=rec.get('exit'),
                gain_U=rec['gain_U'],seconds=rec.get('finished_s',rec.get('started_s',0))-rec.get('started_s',0),
                requests=rec.get('native',{}).get('native_prefixes',0) if rec['component']=='native' else rec.get('counts',{}).get('route_requests',0)))
        for cid in block['branch_ids']:
            branch=read(cellroot/cid/'terminal.json.gz')
            arm=branch['research_arm']
            row[arm+'_final_U']=branch['final']['net_benefit_U']
            row[arm+'_beyond_q_U']=branch['final']['net_benefit_U']-q
            improved=[e for e in branch['alns_native_history'] if e['score']['net_benefit_U']>q+1e-7]
            row[arm+'_first_beyond_q_iteration']=min((e['iteration']-128 for e in improved),default=None)
            row[arm+'_wall_s']=branch['branch_wall_s']
        row['reset_minus_archive_U']=row['RESET_BOTH_final_U']-row['ARCHIVE_ONLY_final_U']
        row['reset_minus_best_U']=row['RESET_BOTH_final_U']-row['BEST_ONLY_final_U']
        rows.append(row)
    metrics=['candidate_gain_U','prefix_stagnant_iterations','reset_minus_archive_U','reset_minus_best_U']+[m+'_beyond_q_U' for m in MODES]
    grouped=defaultdict(list)
    for row in rows: grouped[row['geometry']].append(row)
    geometries={geo:{key:fmean(r[key] for r in values) for key in metrics} for geo,values in grouped.items()}
    overall={key:fmean(g[key] for g in geometries.values()) for key in metrics}
    continuation={m:dict(blocks_improving_beyond_q=sum(r[m+'_beyond_q_U']>1e-7 for r in rows),
        first_beyond_q_iterations=[r[m+'_first_beyond_q_iteration'] for r in rows if r[m+'_first_beyond_q_iteration'] is not None]) for m in MODES}
    calls=[]
    online=BASE/'economic_timing_20261116/online/dev'
    metadata={c['id']:c for c in read(online/'plan.json')['cells']}
    for path in sorted((online/'recovered/outputs/cells').glob('*/terminal.json.gz')):
        t=read(path)
        cell=metadata[path.parent.name]
        for call in t.get('economic_calls',[]):
            record=dict(id=cell['id'],geometry=cell['geometry'],seed=cell['block_seed'],arm=cell['arm'],
                call=call['call'],gain_U=call['gain_U'],source_age_s=call.get('actual_start_s',0)-call.get('source_elapsed_s',0),
                source_U=call.get('source_net_benefit_U'),status=call['status'])
            calls.append(record)
            for rec in call.get('result',{}).get('records',[]):
                components.append(dict(dataset='online_timing',arm=cell['arm'],geometry=cell['geometry'],seed=cell['block_seed'],
                    call=call['call'],component=rec['component'],status=rec['status'],exit=rec.get('exit'),gain_U=rec['gain_U'],
                    seconds=rec.get('finished_s',rec.get('started_s',0))-rec.get('started_s',0),
                    requests=rec.get('native',{}).get('native_prefixes',0) if rec['component']=='native' else rec.get('counts',{}).get('route_requests',0)))
    comp_summary={}
    for dataset,arm in sorted({(r['dataset'],r['arm']) for r in components}):
        subset=[r for r in components if r['dataset']==dataset and r['arm']==arm]
        comp_summary[dataset+':'+arm]={}
        for component in ('native','long','rr','swap'):
            values=[r for r in subset if r['component']==component]
            comp_summary[dataset+':'+arm][component]=dict(calls=len(values),zero_work=sum(r['requests']==0 for r in values),
                time_exit=sum(r['exit']=='TIME' for r in values),positive=sum(r['gain_U']>1e-7 for r in values),
                mean_s=fmean(r['seconds'] for r in values),total_gain_U=sum(r['gain_U'] for r in values))
    for filename,table in [('mechanism_blocks.csv',rows),('component_calls.csv',components),('timing_calls.csv',calls)]:
        with (ROOT/filename).open('w',encoding='utf-8',newline='') as f:
            w=csv.DictWriter(f,fieldnames=list(table[0]));w.writeheader();w.writerows(table)
    result=dict(status='OFFLINE_COMPLETE',real_route_evaluations=0,new_candidates=0,new_experiments=0,
        mechanism_macro=overall,mechanism_geometries=geometries,continuation=continuation,component_summary=comp_summary,
        timings_by_arm={arm:{str(call):dict(count=len(v:=[r for r in calls if r['arm']==arm and r['call']==call]),
            zero_gain=sum(r['gain_U']<=1e-7 for r in v),mean_source_age_s=fmean(r['source_age_s'] for r in v),
            mean_gain_U=fmean(r['gain_U'] for r in v)) for call in (1,2)} for arm in ('INTERLEAVED','LATE')})
    (ROOT/'diagnosis.json').write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(json.dumps(result,ensure_ascii=False,indent=2))


if __name__=='__main__': main()
