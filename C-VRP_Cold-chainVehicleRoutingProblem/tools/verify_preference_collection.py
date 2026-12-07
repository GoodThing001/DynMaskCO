"""Readback verification of collected routes, inputs, counters and final pair gates."""
import argparse
from collections import Counter
import csv
import datetime
import hashlib
import itertools
import json
import math
from pathlib import Path
from types import SimpleNamespace
import sys
import time
import numpy as np
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
from project_paths import EXTENSION_ROOT as E,configure_imports
configure_imports(('static_profit',))
from experiment_scope import Scope,restricted_scope
from profit_core import ProfitTask,route_edges
from profit_preference import canonical,partial,target,symmetric_signature
from preflight_publication_model_v1 import independent_audit

CASES=('r101','r201','rc101','rc201');EPS=1e-7


def read(p):return json.loads(Path(p).read_text(encoding='utf-8'))
def save(p,x):
    with Path(p).open('x',encoding='utf-8') as f:json.dump(x,f,indent=2,ensure_ascii=False,allow_nan=False)
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def describe(values):
    if not values:return None
    x=np.asarray(values,float)
    return dict(n=len(x),min=float(x.min()),median=float(np.median(x)),mean=float(x.mean()),max=float(x.max()))
def csvout(path,rows):
    with path.open('x',encoding='utf-8-sig',newline='') as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)


def verify(remote,plan_file,out):
    start=time.perf_counter();remote=Path(remote);out=Path(out);out.mkdir(parents=True,exist_ok=False)
    plan=read(plan_file);folder=remote/'outputs/collection';completion=read(folder/'completion.json')
    assert (remote/'run.exit').read_text().strip()=='0'
    assert completion['status']=='COMPLETE_COLLECTION'
    manifest=read(remote/'output_manifest.json')
    for name,h in manifest.items():assert sha(remote/name)==h,name
    deadline=datetime.datetime.fromisoformat((remote/'started_utc.txt').read_text().strip().replace('Z','+00:00')).timestamp()+3600
    used=completion['requests']['route_requests'];extra=0
    def debit(n):
        nonlocal extra
        if time.time()>=deadline:raise RuntimeError('original3600s wall protection reached in readback audit')
        if used+extra+n>1100000:raise RuntimeError('combined route request limit')
        extra+=n
    contexts=[];candidate_rows=[];pair_rows=[];summary_rows=[];tasks={};shortlist_queries=0
    scope=Scope('collection-readback-four',frozenset((0,'train',c) for c in CASES))
    with restricted_scope(scope):
        for c in CASES:tasks[c]=ProfitTask(c,fold=0,role='train',**plan['condition'])
        for ci,spec in enumerate(plan['contexts']):
            raw=read(folder/f'context_{ci:02d}.json');assert raw['spec']==spec and len(raw['candidates'])==8
            task=tasks[spec['case']];source=read(folder/f"source_{spec['case']}.json")['routes']
            assert raw['source_routes']==source
            batch=np.load(folder/f'input_{ci:02d}.npz');mask=set(spec['removed']);n=101
            rows=task.ins['nodes'];features=np.zeros((n,16),np.float32)
            for i,r in enumerate(rows):
                features[i,:11]=[(r[1]-rows[0][1])/1440,(r[2]-rows[0][2])/1440,r[3]/20000,r[4]/1440,r[5]/1440,r[6]/1440,
                    task.model.rate*1440,task.model.minimum,math.log1p(task.model.price*20000/1440),task.model.cold,float(i==0 or i not in mask)]
            adjacency=np.zeros((n,n),np.float32)
            full_target=np.zeros((n,n),np.float32)
            for a,b in route_edges(source):
                full_target[a,b]+=1;full_target[b,a]+=1
                if a not in mask and b not in mask:adjacency[a,b]+=1;adjacency[b,a]+=1
            full_target/=np.maximum(full_target.sum(1,keepdims=True),1)
            np.testing.assert_array_equal(batch['features'],features[None]);np.testing.assert_array_equal(batch['adjacency'],adjacency[None])
            np.testing.assert_array_equal(batch['timestep'],np.array([adjacency[1:].sum()/200],np.float32))
            np.testing.assert_array_equal(batch['source_targets'],full_target[None])
            np.testing.assert_array_equal(batch['removed'],spec['removed'])
            logits=batch['logits'];z=logits.astype(np.float64);z-=z.max(axis=1,keepdims=True);lp=z-np.log(np.exp(z).sum(axis=1,keepdims=True))
            heat=logits-logits.max(axis=1,keepdims=True);heat=heat-np.log(np.exp(heat).sum(axis=1,keepdims=True))
            visible=tuple(tuple(i for i in r if i not in mask) for r in source);visible=tuple(r for r in visible if r)
            unique={}
            for arm,candidate in enumerate(raw['candidates']):
                disk=read(folder/f'candidate_{ci:02d}_{arm}.json');assert disk==candidate
                assert candidate['valid'] and candidate['status']=='AUDITED_WITHIN_CAP'
                assert candidate['audit_completed_s']<10 and candidate['elapsed_s']<10
                assert candidate['counters']['exact_candidate_requests']<=4096
                assert candidate['counters']['exact_candidate_requests']==candidate['stats']['exact_positions']+candidate['stats']['singleton_requests']+1
                routes=candidate['routes'];assert partial(routes,mask)==canonical(visible)
                assert sorted(i for r in routes for i in r)==list(range(1,101))
                records=[SimpleNamespace(**r) for r in candidate['route_timelines']]
                assert [r.route for r in records]==routes
                debit(len(records));u=independent_audit(task.model,records,True)
                debit(len(records));dist=[];cold=[];loss=[];money=[]
                q=task.c['quality'];w=task.c['money']['refrigeration']
                rate=w['conductivity_W_per_m_K']*w['surface_m2']/w['wall_m']*(q['T_ambient_K']-q['T_cabin_K'])*w['coefficient_U_per_W_min']
                for rec in records:
                    path=(0,*rec.route,0)
                    d=math.fsum(math.hypot(rows[a][1]-rows[b][1],rows[a][2]-rows[b][2]) for a,b in zip(path,path[1:]))
                    v=math.fsum(task.model.price*rows[s['customer']][3]*s['quality'] for s in rec.stops)
                    nominal=task.model.price*sum(rows[i][3] for i in rec.route);c=rate*(rec.returned-rec.departure)
                    for a,b in ((rec.distance,d),(rec.refrigeration_cost,c),(rec.quality_loss_value,nominal-v)):
                        assert abs(a-b)<=EPS
                    dist.append(d);cold.append(c);loss.append(nominal-v);money.append(v-d*task.c['money']['distance_U_per_km']-c)
                totals=dict(net_benefit_U=math.fsum(money),quality_loss_value_U=math.fsum(loss),distance_km=math.fsum(dist),refrigeration_cost_U=math.fsum(cold),used_vehicles=len(records),minimum_quality=min(r.min_quality for r in records))
                assert abs(totals['net_benefit_U']-u)<=EPS
                for k,val in totals.items():
                    assert abs(val-candidate['score'][k])<=EPS and abs(val-candidate['independent'][k])<=EPS,(ci,arm,k)
                # Replay only logged shortlist construction; no oracle or reconstruction.
                state=[tuple(r) for r in visible];shorts=candidate['shortlists'];cursor=0;pending=sorted(mask)
                for step,insert in enumerate(candidate['insertions']):
                    edges=np.array([(ri,pos,a,b,sum(rows[i][3] for i in r)) for ri,r in enumerate(state)
                        for pos,(a,b) in enumerate(zip((0,)+r,r+(0,)))],dtype=np.int64).reshape((-1,5))
                    H=-np.asarray(task.ins['distance']) if arm==7 else heat
                    for customer in pending:
                        recorded=shorts[cursor];cursor+=1;shortlist_queries+=1
                        assert recorded['insert_step']==step and recorded['customer']==customer
                        e=edges[edges[:,4]+rows[customer][3]<=20000]
                        if len(e):
                            rid,pos,a,b,_=e.T;priority=H[a,customer]+H[customer,b]-H[a,b]
                            if 1<=arm<=6:
                                key=[1000,ci,arm,step,customer];assert recorded['counter']==key
                                rng=np.random.Generator(np.random.PCG64(np.random.SeedSequence(key)))
                                priority=priority.astype(np.float64)+rng.gumbel(0,1,len(e))
                            order=np.lexsort((pos,rid,-priority));e=e[order]
                        assert recorded['top8']==[[int(r),int(p)] for r,p,*_ in e[:8]]
                    customer=insert['customer'];ri,pos=insert['rid'],insert['pos']
                    if ri==len(state):state.append((customer,))
                    else:state[ri]=state[ri][:pos]+(customer,)+state[ri][pos:]
                    pending.remove(customer)
                assert cursor==len(shorts) and len(candidate['insertions'])==20 and [list(r) for r in state]==routes
                candidate_rows.append(dict(context=ci,case=spec['case'],arm=candidate['arm'],**totals,
                    distance_cost_U=totals['distance_km']*task.c['money']['distance_U_per_km'],
                    audit_completed_s=candidate['audit_completed_s'],elapsed_s=candidate['elapsed_s'],**candidate['counters']))
                unique.setdefault(canonical(routes),candidate)
            pool=list(unique.values());best=max(r['score']['net_benefit_U'] for r in pool)
            accepted=[];collision=0;unequal=0;ties=0
            for ai,bi in itertools.combinations(range(len(pool)),2):
                a,b=pool[ai],pool[bi]
                if len(a['routes'])!=len(b['routes']):unequal+=1;continue
                du=a['score']['net_benefit_U']-b['score']['net_benefit_U']
                if abs(du)<=EPS:ties+=1;continue
                if symmetric_signature(a['routes'])==symmetric_signature(b['routes']):collision+=1;continue
                margin=float(np.sum((target(a['routes'])-target(b['routes']))*lp)/100)
                oriented=margin if du>0 else -margin
                outcome='tie' if abs(margin)<=1e-9 else ('correct' if oriented>0 else 'wrong')
                near=best-a['score']['net_benefit_U']<=10 and best-b['score']['net_benefit_U']<=10
                entry=dict(context=ci,case=spec['case'],training_step=spec['training_step'],a_pool=ai,b_pool=bi,
                    a_candidate=a['candidate_index'],b_candidate=b['candidate_index'],delta_U=du,score_difference=margin,
                    preferred_score_margin=oriented,near10=near,outcome=outcome)
                accepted.append(entry);pair_rows.append(entry)
            count=Counter(r['outcome'] for r in accepted);N=len(accepted);analysis=raw['analysis']
            assert N==analysis['learnable_pairs'] and bool(N)==analysis['admitted_context']
            assert any(r['near10'] for r in accepted)==analysis['near10_context']
            assert collision==analysis['excluded'].get('symmetric_energy_collision',0)
            if N:
                assert abs(count['correct']/N-analysis['strict_accuracy'])<1e-12
                assert abs(count['tie']/N-analysis['tie_rate'])<1e-12
            summary_rows.append(dict(context=ci,case=spec['case'],training_step=spec['training_step'],valid_candidates=8,unique_candidates=len(pool),
                duplicate_rate=(8-len(pool))/8,learnable_pairs=N,effective_context=bool(N),near10_context=any(r['near10'] for r in accepted),
                excluded_unequal_K=unequal,excluded_amount_tie=ties,excluded_collision=collision,
                strict_accuracy=analysis['strict_accuracy'],tie_rate=analysis['tie_rate'],
                median_abs_delta_U=float(np.median([abs(r['delta_U']) for r in accepted])) if N else None,
                median_preferred_score_margin=float(np.median([r['preferred_score_margin'] for r in accepted])) if N else None))
            contexts.append(raw)
    recorded=read(folder/'admission.json');instance={}
    for c in CASES:
        rs=[r for r in summary_rows if r['case']==c];valid=[r for r in rs if r['effective_context']]
        instance[c]=dict(contexts=len(rs),effective_contexts=len(valid),near10_contexts=sum(r['near10_context'] for r in rs),
            strict_accuracy_context_macro=float(np.mean([r['strict_accuracy'] for r in valid])) if valid else None,
            tie_rate_context_macro=float(np.mean([r['tie_rate'] for r in valid])) if valid else None,
            duplicate_rate_context_macro=float(np.mean([r['duplicate_rate'] for r in rs])),
            collision_excluded_pairs=sum(r['excluded_collision'] for r in rs),
            context_median_abs_delta_U=describe([r['median_abs_delta_U'] for r in valid]),
            context_median_preferred_score_margin=describe([r['median_preferred_score_margin'] for r in valid]))
        for k in ('effective_contexts','near10_contexts'):assert instance[c][k]==recorded['per_case'][c][k]
        assert abs(instance[c]['strict_accuracy_context_macro']-recorded['per_case'][c]['strict_accuracy_macro'])<1e-12
    near=sum(r['near10_contexts'] for r in instance.values());passed=all(r['effective_contexts']>=6 for r in instance.values()) and near>=8
    assert passed==recorded['passed']
    assert sum(r['exact_candidate_requests'] for r in candidate_rows)==completion['requests']['total_exact_candidate_requests']
    assert completion['requests']['cache_hits']+completion['requests']['cache_misses']==completion['requests']['request_categories']['cached_route_request']
    assert sum(completion['requests']['request_categories'].values())==used
    check=dict(status='PASS_READBACK_AUDIT',data_admitted=passed,decision=recorded['decision'],cases=instance,
        near10_contexts=near,learnable_pairs_descriptive_count=len(pair_rows),pair_inference_independent_N=False,
        audited_complete_candidates=len(candidate_rows),input_rebuilds=len(contexts),shortlist_replay_queries=shortlist_queries,
        route_requests_main=used,route_requests_readback_audit=extra,route_requests_combined=used+extra,route_request_limit=1100000,
        original3600s_deadline_respected=time.time()<deadline,verification_s=time.perf_counter()-start,
        strict_accuracy_instance_macro=float(np.mean([r['strict_accuracy_context_macro'] for r in instance.values()])),
        tie_rate_instance_macro=float(np.mean([r['tie_rate_context_macro'] for r in instance.values()])),
        total_unique_context_candidates=sum(r['unique_candidates'] for r in summary_rows),
        max_repair_s=max(r['elapsed_s'] for r in candidate_rows),max_exact_candidate_requests=max(r['exact_candidate_requests'] for r in candidate_rows),
        training_updates=0,model_forwards_added=0,candidate_generation_added=0)
    save(out/'verification.json',check);save(out/'learnable_pairs_not_admitted.json',dict(status=recorded['decision'],pairs=pair_rows))
    csvout(out/'context_summary.csv',summary_rows);csvout(out/'candidate_summary.csv',candidate_rows)
    print(json.dumps(check))


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--remote',required=True);p.add_argument('--plan',required=True);p.add_argument('--out',required=True)
    a=p.parse_args();verify(a.remote,a.plan,a.out)
