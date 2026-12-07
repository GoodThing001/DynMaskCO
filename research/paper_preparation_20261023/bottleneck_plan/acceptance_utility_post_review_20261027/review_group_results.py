"""Read-only paired accounting of archived A/L/S_A source-group metrics."""
import os
for key in ('OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','MKL_NUM_THREADS','NUMEXPR_NUM_THREADS'):
    os.environ[key]='1'
os.environ['CUDA_VISIBLE_DEVICES']=''
os.environ['JAX_PLATFORMS']='cpu'
import csv
import json
import math
from pathlib import Path
import time
import psutil

ROOT=Path('D:/PyCharm_/MASKCO-Main');OUT=Path(__file__).resolve().parent
NEW=ROOT/'C-VRP_Cold-chainVehicleRoutingProblem/results/static_delivery/acceptance_utility_target_variant_20261027/v01/group_metrics.csv'
OLD=ROOT/'C-VRP_Cold-chainVehicleRoutingProblem/results/static_delivery/archival_removal_ranking_20261026/a02/group_metrics.csv'
CASES=('r101','r201','rc101','rc201');TOL=1e-7
FEES=('quality','distance','refrigeration')

def average(values):return math.fsum(values)/len(values)

def write_csv(name,rows):
    keys=list(dict.fromkeys(key for row in rows for key in row))
    with (OUT/name).open('x',encoding='utf-8-sig',newline='') as stream:
        writer=csv.DictWriter(stream,fieldnames=keys);writer.writeheader();writer.writerows(rows)

def sign(value):return 'positive' if value>TOL else 'negative' if value< -TOL else 'tie'

def main():
    started=time.perf_counter();process=psutil.Process();process.cpu_affinity([min(process.cpu_affinity())])
    groups={};input_references=[]
    for path,arms in ((NEW,('A','S_A')),(OLD,('L',))):
        with path.open(encoding='utf-8-sig',newline='') as stream:
            for line,row in enumerate(csv.DictReader(stream),2):
                if row['arm'] not in arms:continue
                key=(row['source_group'],row['arm'])
                if key in groups:raise ValueError('duplicate group/arm')
                result={key:float(row[key]) for key in ('delta_U','accept_opportunity_U','regret_U','vehicles','tie_size')}
                result.update({prefix+name+'_gain_U':float(row[prefix+name+'_gain_U']) for name in FEES for prefix in ('','accepted_')})
                if not all(math.isfinite(value) for value in result.values()):raise ValueError('missing or nonfinite group values')
                if abs(result['delta_U']-math.fsum(result[name+'_gain_U'] for name in FEES))>TOL:raise ValueError('raw fee conflict')
                if abs(result['accept_opportunity_U']-math.fsum(result['accepted_'+name+'_gain_U'] for name in FEES))>TOL:raise ValueError('accept fee conflict')
                result.update(case=row['case'],group=row['source_group'],arm=row['arm'],
                    candidates=int(row['candidates']),source=f'{path.as_posix()}:{line}',
                    selected_evidence_ids=row['selected_evidence_ids'])
                result['nonaccept_signed_U']=result['delta_U']-result['accept_opportunity_U']
                for name in FEES:result['nonaccept_'+name+'_gain_U']=result[name+'_gain_U']-result['accepted_'+name+'_gain_U']
                if row['arm']=='L':result['audited_selection_probability']=float(row['original_audited_selected_candidates'])/float(row['tie_size'])
                else:result['audited_selection_probability']=float(row['original_audited_selected_probability'])
                groups[key]=result
        input_references.append(path.as_posix())
    ids=sorted({gid for gid,arm in groups})
    if len(ids)!=146 or len(groups)!=438:raise ValueError('incomplete A/L/S_A coverage')
    for gid in ids:
        rows=[groups[gid,arm] for arm in ('A','L','S_A')]
        if len({r['case'] for r in rows})!=1 or len({r['candidates'] for r in rows})!=1:raise ValueError('panel mismatch')
        if max(r['regret_U']+r['delta_U'] for r in rows)-min(r['regret_U']+r['delta_U'] for r in rows)>TOL:
            raise ValueError('different implied same-source oracle')
    read_s=time.perf_counter()-started;aggregate_started=time.perf_counter()
    fields=['delta_U','accept_opportunity_U','nonaccept_signed_U','regret_U','vehicles','tie_size','audited_selection_probability']
    fields += [prefix+name+'_gain_U' for prefix in ('','accepted_','nonaccept_') for name in FEES]
    case_arm=[];pair_rows=[];case_pairs=[]
    for case in CASES:
        case_ids=[gid for gid in ids if groups[gid,'A']['case']==case]
        for arm in ('A','L','S_A'):
            rows=[groups[gid,arm] for gid in case_ids]
            case_arm.append(dict(case=case,arm=arm,groups=len(rows),
                groups_with_positive_opportunity=sum(row['accept_opportunity_U']>TOL for row in rows),
                groups_with_negative_raw_mean=sum(row['delta_U']< -TOL for row in rows),
                **{key:average([row[key] for row in rows]) for key in fields}))
        for control in ('L','S_A'):
            selected=[]
            for gid in case_ids:
                A=groups[gid,'A'];B=groups[gid,control]
                row=dict(case=case,source_group=gid,comparison='A-'+control,
                    A_source=A['source'],control_source=B['source'],
                    A_selected=A['selected_evidence_ids'],control_selected=B['selected_evidence_ids'],
                    selection_same_set=set(A['selected_evidence_ids'].split(';'))==set(B['selected_evidence_ids'].split(';')),
                    **{key:A[key]-B[key] for key in fields})
                row['opportunity_sign']=sign(row['accept_opportunity_U']);row['raw_sign']=sign(row['delta_U'])
                row['A_raw_U']=A['delta_U'];row['control_raw_U']=B['delta_U']
                row['A_accept_U']=A['accept_opportunity_U'];row['control_accept_U']=B['accept_opportunity_U']
                if abs(row['regret_U']+row['delta_U'])>TOL:raise ValueError('paired regret identity')
                if abs(row['delta_U']-row['accept_opportunity_U']-row['nonaccept_signed_U'])>TOL:raise ValueError('paired decomposition')
                selected.append(row);pair_rows.append(row)
            case_pairs.append(dict(case=case,comparison='A-'+control,groups=len(selected),
                positive_opportunity_groups=sum(row['opportunity_sign']=='positive' for row in selected),
                negative_opportunity_groups=sum(row['opportunity_sign']=='negative' for row in selected),
                tied_opportunity_groups=sum(row['opportunity_sign']=='tie' for row in selected),
                raw_improved_groups=sum(row['raw_sign']=='positive' for row in selected),
                raw_worsened_groups=sum(row['raw_sign']=='negative' for row in selected),
                opportunity_up_raw_down_groups=sum(row['opportunity_sign']=='positive' and row['raw_sign']=='negative' for row in selected),
                **{key:average([row[key] for row in selected]) for key in fields}))
    macro=[]
    for comparison in ('A-L','A-S_A'):
        rows=[row for row in case_pairs if row['comparison']==comparison]
        macro.append(dict(comparison=comparison,**{key:average([row[key] for row in rows]) for key in fields}))
    rc201=[row for row in pair_rows if row['case']=='rc201' and row['comparison']=='A-L']
    ordered=sorted(rc201,key=lambda row:(row['delta_U'],row['source_group']))
    witness_ids=[row['source_group'] for row in ordered[:3]]
    witness_ids += [row['source_group'] for row in sorted(rc201,key=lambda row:(-row['delta_U'],row['source_group']))[:3]]
    witness_rows=[row for row in pair_rows if row['case']=='rc201' and row['source_group'] in witness_ids]
    aggregate_s=time.perf_counter()-aggregate_started;export_started=time.perf_counter()
    write_csv('case_arm.csv',case_arm);write_csv('group_differences.csv',pair_rows)
    write_csv('case_differences.csv',case_pairs);write_csv('macro_differences.csv',macro)
    write_csv('rc201_witnesses.csv',witness_rows)
    facts=dict(status='COMPLETE_READ_ONLY_REVIEW',sources=input_references,groups=146,
        macro_differences=macro,case_differences=case_pairs,
        witness_rule='rc201 three smallest and three largest A-L raw delta differences; both A-L and A-S_A retained',
        rc201_witness_ids=witness_ids,method_status='STOP_ACCEPTANCE_UTILITY_TARGET_VARIANT_RULE',
        parent_status='STOP_FIXED_FOUR_FEATURE_RIDGE_RULE',base_budget=[16,5,4,4],monitor='PAUSED',
        fits=0,labels_collected=0,weight_reads=0,forwards=0,route_evaluations=0,
        independent_recomputations=0,searches=0,remote_calls=0)
    (OUT/'facts.json').write_text(json.dumps(facts,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    timing=dict(text_reading_s=read_s,aggregation_s=aggregate_s,export_s=time.perf_counter()-export_started,
        wall_s=time.perf_counter()-started,CPU_affinity=process.cpu_affinity(),threads=1,GPU=False,
        working_set_bytes=process.memory_info().rss)
    (OUT/'timing.json').write_text(json.dumps(timing,indent=2)+'\n',encoding='utf-8')
    print(json.dumps(dict(macro=macro,case_pairs=case_pairs,witnesses=witness_rows),ensure_ascii=False))

if __name__=='__main__':main()
