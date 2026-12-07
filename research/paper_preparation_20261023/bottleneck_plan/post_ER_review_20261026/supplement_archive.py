"""Additional archived grouping and exact prefix comparison, without numerical oracles."""
import csv,json,math
from collections import defaultdict
from pathlib import Path
O=Path(__file__).resolve().parent
R=O.parents[3];E=R/'C-VRP_Cold-chainVehicleRoutingProblem';B=E/'results/static_delivery/economic_destroy_region_20261025/b02'
def read(p):return json.loads(p.read_text(encoding='utf-8'))
def save(n,v):
 with (O/n).open('x',encoding='utf-8') as f:json.dump(v,f,ensure_ascii=False,indent=2,allow_nan=False)
def csvsave(n,rows):
 keys=list(dict.fromkeys(k for r in rows for k in r))
 with (O/n).open('x',encoding='utf-8-sig',newline='') as f:
  w=csv.DictWriter(f,fieldnames=keys);w.writeheader();w.writerows(rows)
def mean(x):return math.fsum(x)/len(x) if x else None
def corr(x,y):
 if len(x)<3:return None
 mx,my=mean(x),mean(y);xx=sum((v-mx)**2 for v in x);yy=sum((v-my)**2 for v in y)
 return sum((a-mx)*(b-my) for a,b in zip(x,y))/math.sqrt(xx*yy) if xx and yy else None
with (O/'reconstruction_details.csv').open(encoding='utf-8-sig') as f:allrows=list(csv.DictReader(f))
rows=[r for r in allrows if r['completion_counter_qualified']=='True']
units={};novel=[];associations=[];prefix=[];archived_contexts=[]
for f in sorted((B/'outputs/cells').glob('*.json')):
 r=read(f);units[r['id']]=r
 q=[x for x in rows if x['id']==r['id']]
 for category,g in (('novel_state_mask',[x for x in q if x['repeated_exact_source_and_removed_set']=='False']),
                    ('repeated_state_mask',[x for x in q if x['repeated_exact_source_and_removed_set']=='True'])):
  novel.append(dict(id=r['id'],case=r['case'],seed=r['seed'],arm=r['arm'],regime=r['regime'],category=category,n=len(g),
   mean_delta_U=mean([float(x['delta_U']) for x in g]),acceptance_rate=mean([int(x['accepted']=='True') for x in g]),
   positive_rate=mean([int(x['numeric_positive']=='True') for x in g])))
 for time in sorted({x['time_bin'] for x in q}):
  g=[x for x in q if x['time_bin']==time]
  associations.append(dict(id=r['id'],case=r['case'],seed=r['seed'],arm=r['arm'],regime=r['regime'],time_bin=time,n=len(g),
   corr_HHI_delta=corr([float(x['removed_route_HHI']) for x in g],[float(x['delta_U']) for x in g]),
   corr_affected_routes_delta=corr([float(x['affected_routes']) for x in g],[float(x['delta_U']) for x in g])))
 if r['regime']=='wall60' and r['arm']=='U':
  # Draft-only selectors: first recorded source-equal complete candidate at/after 30s.
  options=[x for x in q if float(x['attempt_started_s'])>=30 and x['same_directed_route_set_as_source']=='True']
  if options:
   chosen=min(options,key=lambda x:int(x['iteration']));i=int(chosen['iteration']);source_i=int(chosen['source_incumbent_iteration'])
   source=next(x for x in r['history'] if x['iteration']==source_i)
   selection=next(x for x in r['selection_records'] if x['iteration']==i)
   archived_contexts.append(dict(id=r['id']+'_iteration'+str(i),case=r['case'],seed=r['seed'],source_incumbent_iteration=source_i,
    reconstruction_iteration=i,before_routes=source['routes'],removed=selection['removed'],source_score=source['score'],
    baseline_complete_U=float(chosen['candidate_U']),archived_candidate=chosen['candidate_record'],
    role='fold0/train',status='DRAFT_NOT_AUTHORIZED',selection_rule='first source-equal complete U reconstruction with attempt_started_s>=30',
    already_seen=True,new_evaluation=False))
# Finite related-mask support and whole-source/removed repeat counts, computed directly.
mask_summary=[]
for uid,r in units.items():
 selected=[s for s in r['selection_records'] if s['iteration']<=r['completed_reconstructions_in_budget']]
 mask_summary.append(dict(id=uid,case=r['case'],seed=r['seed'],arm=r['arm'],regime=r['regime'],n=len(selected),
   distinct_removed_sets=len({tuple(sorted(s['removed'])) for s in selected}),
   distinct_anchors=len({s['anchor'] for s in selected if s['anchor'] is not None})))
# Exact direct comparisons, with directed route order retained inside each route.
for r in units.values():
 if r['regime']!='fixed32':continue
 other=units[r['id'].replace('_fixed32_','_wall60_')]
 def candidates(cid):
  result=[]
  with (B/'outputs/candidates'/f'{cid}.jsonl').open(encoding='utf-8') as f:
   for line in f:
    x=json.loads(line)
    if x['kind']=='candidate':result.append(x)
    if len(result)==32:break
  return result
 a,b=candidates(r['id']),candidates(other['id'])
 if len(a)!=32 or len(b)!=32:raise ValueError('first32 missing')
 equal=all(x['routes']==y['routes'] and x['score']==y['score'] for x,y in zip(a,b))
 same_removed=all(x['removed']==y['removed'] for x,y in zip(r['selection_records'],other['selection_records'][:32]))
 if not equal or not same_removed:raise ValueError('archived fixed32/wall prefix differs; cannot treat as duplicated evidence')
 prefix.append(dict(case=r['case'],seed=r['seed'],arm=r['arm'],compared=32,identical_routes_and_scores=equal,identical_removed_sets=same_removed))
csvsave('novelty_unit_metrics.csv',novel);csvsave('stage_within_unit_associations.csv',associations);csvsave('mask_support48.csv',mask_summary)
save('fixed32_wall_prefix_identity.json',dict(comparisons=len(prefix),candidate_pairs=32*len(prefix),passed=True,records=prefix,
   interpretation='fixed32 and wall60 first32 duplicate the same candidate trajectories, not independent corroboration'))
save('archived_contexts8_DRAFT.json',dict(status='DRAFT_NOT_AUTHORIZED',contexts=archived_contexts,count=len(archived_contexts),
   no_new_states=True,weight_loads=0,forwards=0,route_evaluations=0,searches=0))
# Descriptive macro within time; correlations averaged only when defined and reporting support.
macro=[]
for regime in ('fixed32','wall60'):
 for arm in ('U','SR','ER'):
  for category in ('novel_state_mask','repeated_state_mask'):
   g=[r for r in novel if (r['regime'],r['arm'],r['category'])==(regime,arm,category)]
   row=dict(regime=regime,arm=arm,category=category,n=sum(x['n'] for x in g))
   for k in ('mean_delta_U','acceptance_rate','positive_rate'):
    percase=[mean([x[k] for x in g if x['case']==case and x[k] is not None]) for case in ('r101','r201','rc101','rc201')]
    v=[x for x in percase if x is not None];row[k]=mean(v);row[k+'_cases']=len(v)
   macro.append(row)
csvsave('novelty_macro_metrics12.csv',macro)
print(json.dumps(dict(contexts=len(archived_contexts),prefix_pairs=len(prefix)*32,novelty=macro),ensure_ascii=False))
