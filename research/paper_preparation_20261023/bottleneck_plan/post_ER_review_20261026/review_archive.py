"""Archived JSON/CSV mechanism review. No solver, model or task imports."""
import csv
import json
import math
from pathlib import Path
import statistics as st

ROOT=Path(__file__).resolve().parents[4]
E=ROOT/'C-VRP_Cold-chainVehicleRoutingProblem'
B=E/'results/static_delivery/economic_destroy_region_20261025/b02'
OUT=Path(__file__).resolve().parent
EPS=1e-7
CASES=('r101','r201','rc101','rc201')
ARMS=('U','SR','ER')

def read(p):return json.loads(Path(p).read_text(encoding='utf-8-sig'))
def save(name,x):
 with (OUT/name).open('x',encoding='utf-8') as f:json.dump(x,f,ensure_ascii=False,indent=2,allow_nan=False)
def csvsave(name,rows):
 keys=list(dict.fromkeys(k for r in rows for k in r))
 with (OUT/name).open('x',encoding='utf-8-sig',newline='') as f:
  w=csv.DictWriter(f,fieldnames=keys);w.writeheader();w.writerows(rows)
def avg(xs):return math.fsum(xs)/len(xs) if xs else None
def median(xs):return st.median(xs) if xs else None
def percentile(xs,p):
 if not xs:return None
 s=sorted(xs);i=(len(s)-1)*p;lo=int(i);hi=math.ceil(i)
 return s[lo]+(s[hi]-s[lo])*(i-lo)
def corr(xs,ys):
 if len(xs)<3:return None
 mx,my=avg(xs),avg(ys);xx=math.fsum((x-mx)**2 for x in xs);yy=math.fsum((y-my)**2 for y in ys)
 return math.fsum((x-mx)*(y-my) for x,y in zip(xs,ys))/math.sqrt(xx*yy) if xx>0 and yy>0 else None
def components(score):
 return dict(U=score['net_benefit_U'],Q=score['quality_loss_value_U'],
  D=score['equivalent_loss_cost_U']-score['quality_loss_value_U']-score['refrigeration_cost_U'],C=score['refrigeration_cost_U'])
def state_key(routes):return tuple(sorted(tuple(r) for r in routes))
def seqbin(i):
 return '01-08' if i<=8 else '09-16' if i<=16 else '17-32' if i<=32 else '033-128' if i<=128 else '129-512' if i<=512 else '513+'
def timebin(t):
 return '[0,1)' if t<1 else '[1,10)' if t<10 else '[10,30)' if t<30 else '[30,60)' if t<60 else '[60,inf)'

save('analysis_plan.json',dict(status='READONLY_POSTHOC_DESCRIPTIVE',source=str(B),
 output=str(OUT),sequence_bins=['01-08','09-16','17-32','033-128','129-512','513+'],
 time_bins_s=['[0,1)','[1,10)','[10,30)','[30,60)','[60,inf)'],
 time_assignment='attempt.started_s after selection; complete-time and selection timestamps retained separately',
 concentration='source-route removed counts k: HHI=sum((k/10)^2), max share=max(k)/10, affected route count',
 primary_descriptive_population='original counter-qualified complete reconstructions; late completes listed separately',
 aggregation='per-unit then two seeds within case then equal four cases; no p values or causal coefficients',
 unknowns=['incomplete feasibility','exact-position infeasible proportion','per-reconstruction forward/repair cost','best attainable fixed-skeleton repair U'],
 joins_fail_action='stop analysis if source/candidate/attempt identity cannot be aligned; no re-evaluation',
 numerical_experiment_calls=dict(forwards=0,training=0,route_evaluation=0,search=0)))
plan=read(B/'execution.json');allrows=[];units=[];unknowns=[];maximum_error=0.;source_repeat_rows=[]
for cell in plan['cells']:
 cid=cell['id'];r=read(B/'outputs/cells'/f'{cid}.json')
 history={e['iteration']:e for e in r['history']}
 if 0 not in history:raise ValueError('initial incumbent missing: '+cid)
 selections={x['iteration']:x for x in r['selection_records']}
 attempts={x['iteration']:x for x in r['attempts']}
 source=history[0];unique_candidates=set();source_masks=set();rows=[];complete_count=0
 candidate_path=B/'outputs/candidates'/f'{cid}.jsonl'
 with candidate_path.open(encoding='utf-8') as stream:
  for lineno,line in enumerate(stream,1):
   c=json.loads(line)
   if c['kind']!='candidate':continue
   complete_count+=1;i=c['reconstruction']
   if i!=complete_count or i not in attempts or i not in selections:raise ValueError('candidate sequence not aligned: '+cid)
   a,s=attempts[i],selections[i]
   if a['removed']!=s['removed'] or len(set(s['removed']))!=10:raise ValueError('selection mismatch')
   if a.get('candidate_net_benefit_U') is not None and abs(a['candidate_net_benefit_U']-c['score']['net_benefit_U'])>EPS:raise ValueError('attempt/candidate value mismatch')
   old,new=components(source['score']),components(c['score'])
   delta={k:new[k]-old[k] for k in old}
   error=abs(delta['U']+delta['Q']+delta['D']+delta['C']);maximum_error=max(maximum_error,error)
   if error>EPS:raise ValueError('saved amount decomposition differs')
   removed=set(s['removed']);touch=[len(removed.intersection(route)) for route in source['routes']];counts=[v for v in touch if v]
   if sum(counts)!=10:raise ValueError('removed source coverage cannot be recovered')
   hhi=math.fsum((v/10)**2 for v in counts);maxshare=max(counts)/10
   currentkey=state_key(source['routes']);candidatekey=state_key(c['routes'])
   source_mask=(tuple(tuple(route) for route in source['routes']),tuple(sorted(removed)))
   repeated=source_mask in source_masks;source_masks.add(source_mask)
   candidate_duplicate=candidatekey in unique_candidates;unique_candidates.add(candidatekey)
   accepted=i in history
   if accepted:
    e=history[i]
    if state_key(e['routes'])!=candidatekey or abs(e['score']['net_benefit_U']-new['U'])>EPS:raise ValueError('accepted candidate mismatch')
    if delta['U']<=EPS or e['elapsed_s']>cell['seconds']:raise ValueError('accepted non-improvement or late state')
   qualified=i<=r['completed_reconstructions_in_budget']
   row=dict(id=cid,case=cell['case'],seed=cell['seed'],regime=cell['regime'],arm=cell['arm'],iteration=i,
    source_incumbent_iteration=source['iteration'],source_U=old['U'],candidate_U=new['U'],delta_U=delta['U'],
    delta_quality_loss_U=delta['Q'],delta_distance_cost_U=delta['D'],delta_refrigeration_cost_U=delta['C'],
    quality_gain_U=-delta['Q'],distance_gain_U=-delta['D'],refrigeration_gain_U=-delta['C'],
    candidate_feasibility='ORIGINAL_EVALUATOR_PASSED',completion_counter_qualified=qualified,
    before_output_s=c['completed_before_output_s'],attempt_started_s=a['started_s'],attempt_completed_s=a['completed_s'],
    attempt_within_budget=a['within_budget'],accepted=accepted,acceptance_completed_s=history[i]['elapsed_s'] if accepted else None,
    numeric_positive=delta['U']>EPS,numeric_zero=abs(delta['U'])<=EPS,numeric_negative=delta['U']< -EPS,
    sequence_bin=seqbin(i),time_bin=timebin(a['started_s']),affected_routes=len(counts),removed_route_HHI=hhi,
    max_route_share=maxshare,source_vehicle_count=len(source['routes']),candidate_vehicle_count=len(c['routes']),
    fully_removed_routes=sum(k==len(route) for k,route in zip(touch,source['routes']) if k),
    route_count_bin='1-3' if len(counts)<=3 else '4-6' if len(counts)<=6 else '7-10',
    HHI_bin='[.10,.20)' if hhi<.2 else '[.20,.35)' if hhi<.35 else '[.35,1]',
    same_directed_route_set_as_source=candidatekey==currentkey,repeated_candidate_route_set=candidate_duplicate,
    repeated_exact_source_and_removed_set=repeated,selection_s=s['selection_s'],selection_requests=s['selection_requests'],
    anchor=s['anchor'],source_current_loss_U=s['current_loss']['total_U'] if s['current_loss'] else None,
    candidate_record=f'{candidate_path.relative_to(ROOT).as_posix()}:{lineno}',source_record=f'outputs/cells/{cid}.json#history/iteration={source["iteration"]}',
    independent_scope='ALL_FIXED32_CANDIDATES' if cell['regime']=='fixed32' else 'COUNTED_INCUMBENT' if accepted else 'NO_NEW_AUDIT_IN_REVIEW')
   rows.append(row);allrows.append(row)
   if accepted:source=history[i]
 if complete_count!=r['counts']['complete_reconstructions_returned']:raise ValueError('complete row count mismatch')
 if sum(x['accepted'] for x in rows)!=len(r['history'])-1:raise ValueError('history not exhausted')
 if abs(source['score']['net_benefit_U']-r['final']['net_benefit_U'])>EPS:raise ValueError('terminal source/final mismatch')
 q=[x for x in rows if x['completion_counter_qualified']]
 incomplete=len(attempts)-complete_count
 unknowns.append(dict(id=cid,outer_attempts=len(attempts),saved_selections=len(selections),completed_candidates=complete_count,
  complete_counter_qualified=len(q),late_complete=complete_count-len(q),no_complete_record=incomplete,
  incomplete_feasibility='UNKNOWN' if incomplete else 'NOT_APPLICABLE',exact_position_feasibility='UNKNOWN',
  per_reconstruction_neural_repair_s='UNKNOWN',total_forward_attempts=r['counts']['forward_attempts']))
 def summarize(group):
  positives=[x['delta_U'] for x in group if x['numeric_positive']];accepted_gains=[x['delta_U'] for x in group if x['accepted']]
  return dict(n=len(group),mean_delta_U=avg([x['delta_U'] for x in group]),median_delta_U=median([x['delta_U'] for x in group]),
   p25_delta_U=percentile([x['delta_U'] for x in group],.25),p75_delta_U=percentile([x['delta_U'] for x in group],.75),
   mean_quality_gain_U=avg([x['quality_gain_U'] for x in group]),mean_distance_gain_U=avg([x['distance_gain_U'] for x in group]),
   mean_refrigeration_gain_U=avg([x['refrigeration_gain_U'] for x in group]),
   positive_rate=avg([int(x['numeric_positive']) for x in group]),zero_rate=avg([int(x['numeric_zero']) for x in group]),negative_rate=avg([int(x['numeric_negative']) for x in group]),
   acceptance_rate=avg([int(x['accepted']) for x in group]),accepted_count=len(accepted_gains),accepted_gain_mean_U=avg(accepted_gains),accepted_gain_median_U=median(accepted_gains),
   accepted_gain_total_U=math.fsum(accepted_gains),positive_proposal_mean_gain_U=avg(positives),
   mean_affected_routes=avg([x['affected_routes'] for x in group]),mean_HHI=avg([x['removed_route_HHI'] for x in group]),
   mean_max_route_share=avg([x['max_route_share'] for x in group]),source_equal_rate=avg([int(x['same_directed_route_set_as_source']) for x in group]),
   duplicate_candidate_rate=avg([int(x['repeated_candidate_route_set']) for x in group]),
   repeated_source_mask_rate=avg([int(x['repeated_exact_source_and_removed_set']) for x in group]))
 unit=dict(id=cid,case=cell['case'],seed=cell['seed'],arm=cell['arm'],regime=cell['regime'],**summarize(q),
  complete_feasible_rate=1. if rows else None,outer_attempts=len(attempts),unknown_incomplete=incomplete,
  known_feasible_fraction_of_outer_attempts=complete_count/len(attempts),
  source_states=len(r['history']),late_complete=complete_count-len(q),final_U=r['final']['net_benefit_U'],
  improvement_U=r['final']['net_benefit_U']-r['initial']['net_benefit_U'],
  core_s=r['timing']['search_finished_s'],selection_total_s=r['phase_seconds'].get('removal_selection_s'),
  neural_total_s=r['phase_seconds'].get('neural_input_s',0)+r['phase_seconds'].get('forward_sync_logprob_s',0),
  repair_total_s=r['phase_seconds'].get('repair_inclusive_s'),audit_total_s=r['phase_seconds'].get('online_independent_audit_s'),
  corr_HHI_delta=corr([x['removed_route_HHI'] for x in q],[x['delta_U'] for x in q]),
  corr_routes_delta=corr([x['affected_routes'] for x in q],[x['delta_U'] for x in q]))
 units.append(unit)
 # Per-unit bins, never pool raw reconstructions across adaptive trajectories.
 for grouping in ('sequence_bin','time_bin','route_count_bin','HHI_bin'):
  for value in sorted({x[grouping] for x in q}):
   group=[x for x in q if x[grouping]==value]
   source_repeat_rows.append(dict(id=cid,case=cell['case'],seed=cell['seed'],arm=cell['arm'],regime=cell['regime'],
    grouping=grouping,bin=value,**summarize(group)))
# Common equal-work prefix protects descriptive quality comparison from different wall60 lengths.
for unit in units:
 for suffix,selected in (('first32',[x for x in allrows if x['id']==unit['id'] and x['completion_counter_qualified'] and x['iteration']<=32]),
                         ('after32',[x for x in allrows if x['id']==unit['id'] and x['completion_counter_qualified'] and x['iteration']>32])):
  source_repeat_rows.append(dict(id=unit['id'],case=unit['case'],seed=unit['seed'],arm=unit['arm'],regime=unit['regime'],grouping='work_prefix',bin=suffix,**summarize(selected)))

def macro_records(records,group_keys):
 keys=[]
 for x in records:
  k=tuple(x[t] for t in group_keys)
  if k not in keys:keys.append(k)
 result=[]
 numeric=['mean_delta_U','median_delta_U','mean_quality_gain_U','mean_distance_gain_U','mean_refrigeration_gain_U','positive_rate','zero_rate','negative_rate',
  'acceptance_rate','accepted_gain_mean_U','accepted_gain_total_U','mean_affected_routes','mean_HHI','source_equal_rate','duplicate_candidate_rate','repeated_source_mask_rate','corr_HHI_delta','corr_routes_delta']
 for k in keys:
  group=[x for x in records if tuple(x[t] for t in group_keys)==k]
  cases={}
  for case in CASES:
   g=[x for x in group if x['case']==case]
   if not g:continue
   cases[case]={name:avg([v[name] for v in g if v.get(name) is not None]) for name in numeric}
  row=dict(zip(group_keys,k));row.update(units=len(group),cases=len(cases),n=sum(x['n'] for x in group),aggregation='within case seeds then equal available cases')
  for name in numeric:
   values=[g[name] for g in cases.values() if g[name] is not None]
   row[name]=avg(values);row[name+'_contributing_cases']=len(values)
  result.append(row)
 return result
macros=macro_records(units,('regime','arm'))
bins=macro_records(source_repeat_rows,('regime','arm','grouping','bin'))
case_rows=macro_records(units,('regime','arm','case'))
csvsave('reconstruction_details.csv',allrows);csvsave('unit_metrics48.csv',units);csvsave('unknowns48.csv',unknowns)
csvsave('stage_unit_metrics.csv',source_repeat_rows);csvsave('macro_metrics6.csv',macros);csvsave('stage_macro_metrics.csv',bins);csvsave('per_case_metrics24.csv',case_rows)
summary=dict(status='COMPLETE_READONLY_REVIEW',cells=len(units),complete_records=len(allrows),counter_qualified_records=sum(r['completion_counter_qualified'] for r in allrows),
 late_complete_records=sum(not r['completion_counter_qualified'] for r in allrows),outer_attempts=sum(r['outer_attempts'] for r in unknowns),
 unknown_incomplete_attempts=sum(r['no_complete_record'] for r in unknowns),max_saved_decomposition_error_U=maximum_error,
 macro=macros,stage_macro=bins,route_evaluations_added=0,forwards_added=0,training_updates_added=0,searches_added=0,
 causality='descriptive only; adaptive source states, time stage and bounded removed-set support confound arm-level associations')
save('summary.json',summary)
print(json.dumps({k:v for k,v in summary.items() if k not in ('stage_macro',)},ensure_ascii=False))
