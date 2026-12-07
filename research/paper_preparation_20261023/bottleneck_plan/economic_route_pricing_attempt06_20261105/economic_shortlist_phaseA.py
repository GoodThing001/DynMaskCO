"""Fixed-state, single-insertion economic shortlist diagnostic."""
import argparse
from collections import Counter,defaultdict
from contextlib import contextmanager
import csv
import datetime
import json
import math
from pathlib import Path
import sys
import time

EPS=1e-7
CASES=('r101','r201','rc101','rc201')
ARMS=('H','D','E')


def save(path,data):
    with Path(path).open('x',encoding='utf-8') as f:json.dump(data,f,ensure_ascii=False,indent=2,allow_nan=False)


class Limits:
    def __init__(self,now=time.perf_counter):
        self.now=now;self.start=now();self.count=Counter();self.seconds=defaultdict(float)
    def check(self):
        if self.now()-self.start>1800:raise TimeoutError('phaseA complete-process limit 1800 seconds')
    def request(self,name):
        self.check()
        limits={'forwards':16,'positions':28800,'singletons':160,'route_requests':70000}
        if name in limits and self.count[name]>=limits[name]:raise RuntimeError('request limit: '+name)
        self.count[name]+=1
    @contextmanager
    def timing(self,name):
        start=self.now()
        try:yield
        finally:self.seconds[name]+=self.now()-start


def candidate_index(routes,demands,customer):
    entries=[];before=0
    for rid,route in enumerate(routes):
        edges=list(zip((0,)+route,route+(0,)));before+=len(edges)
        if int(sum(demands[j] for j in route))+demands[customer]<=20000:
            entries.extend((rid,pos,a,b) for pos,(a,b) in enumerate(edges))
    return entries,before


def rank(entries,scores):
    if not all(math.isfinite(float(s)) for s in scores):raise ValueError('nonfinite ranking priority')
    return sorted(range(len(entries)),key=lambda i:(-float(scores[i]),entries[i][0],entries[i][1]))


def propagate_fixed_departure(route,customer,pos,base,rows,dist,speed,price,rate,cold,cd):
    """Keep baseline departure and prefix; propagate every visible suffix stop."""
    depart=base.departure;old=base.stops
    previous=route[pos-1] if pos else 0
    now=old[pos-1]['completion'] if pos else depart
    tail=(customer,)+route[pos:];completed={}
    for node in tail:
        now=max(now+dist[previous][node]/speed,rows[node][4])+rows[node][6]
        completed[node]=now;previous=node
    returned=now+dist[previous][0]/speed
    a=route[pos-1] if pos else 0;b=route[pos] if pos<len(route) else 0
    delta_distance=dist[a][customer]+dist[customer][b]-dist[a][b]
    added=price*rows[customer][3]*(1-rate*(completed[customer]-depart))
    suffix=price*rate*math.fsum(rows[node][3]*(completed[node]-old[j]['completion']) for j,node in enumerate(route) if j>=pos)
    return added-suffix-cd*delta_distance-cold*(returned-base.returned)


def independent_route(task,route,score,limits,out,tag):
    """Backward latest-start calculation, then an independent forward schedule."""
    limits.request('route_requests');limits.count['independent_route_recomputations']+=1
    with limits.timing('independent_route_recomputation_s'):
        rows=task.ins['nodes'];config=task.c;speed=config['routing']['speed_km_per_min']
        q=config['quality'];k=q['profiles'][task.model.profile]
        rate=60*k['k_ref_per_s']*math.exp(-k['Ea_J_per_mol']/q['R_J_per_mol_K']*(1/q['T_cabin_K']-1/q['T_ref_K']))
        price=config['money']['reference_value_U_per_kg'];cold=config['money']['refrigeration']['cost_U_per_vehicle_min'];cd=config['money']['distance_U_per_km']
        def distance(a,b):return math.dist(rows[a][1:3],rows[b][1:3])
        assert route and len(set(route))==len(route) and all(type(i) is int and 1<=i<=100 for i in route)
        assert math.fsum(rows[i][3] for i in route)<=config['routing']['capacity_kg']+EPS
        latest=rows[0][5];nextnode=0
        for node in reversed(route):
            latest=min(rows[node][5],latest-distance(node,nextnode)/speed-rows[node][6]);nextnode=node
        departure=min(rows[0][5],latest-distance(0,route[0])/speed)
        assert departure>=rows[0][4]-EPS
        clock=departure;prev=0;stops=[];arcs=[];revenues=[]
        for node in route:
            arc=distance(prev,node);arcs.append(arc);arrival=clock+arc/speed;start=max(arrival,rows[node][4]);clock=start+rows[node][6]
            quality=1-rate*(clock-departure)
            assert start<=rows[node][5]+EPS and quality>=task.model.minimum-EPS
            stops.append(dict(customer=node,arrival=arrival,start=start,completion=clock,quality=quality,wait=start-arrival))
            revenues.append(price*rows[node][3]*quality);prev=node
        arc=distance(prev,0);arcs.append(arc);returned=clock+arc/speed;assert returned<=rows[0][5]+EPS
        revenue=math.fsum(revenues);d=math.fsum(arcs);refrigeration=cold*(returned-departure)
        quality_loss=price*math.fsum(rows[i][3] for i in route)-revenue
        actual=dict(departure=departure,returned=returned,distance=d,revenue=revenue,refrigeration_cost=refrigeration,
            quality_loss_value=quality_loss,net_benefit=revenue-cd*d-refrigeration,min_quality=min(s['quality'] for s in stops))
        errors=[abs(getattr(score,key)-value) for key,value in actual.items()]
        for a,b in zip(stops,score.stops):
            assert a['customer']==b['customer']
            errors.extend(abs(a[key]-b[key]) for key in ('arrival','start','completion','quality','wait'))
        assert len(stops)==len(score.stops)
        if max(errors)>EPS:raise ValueError('independent route mismatch exceeds 1e-7 U/time: '+str(tag))
    with limits.timing('export_s'):
        out.write(json.dumps(dict(tag=tag,route=route,**actual,stops=stops,max_absolute_error=max(errors)),allow_nan=False)+'\n')
    return actual,max(errors)


def action_metrics(positions,single,orders):
    feasible=[p for p in positions if p['feasible']]
    best=max((p['delta_U'] for p in feasible),default=None)
    singleton=single['delta_U'] if single['feasible'] else None
    all_values=[x for x in (best,singleton) if x is not None]
    if not all_values:raise ValueError('no feasible action including singleton')
    oracle=max(all_values);result=[]
    for arm in ARMS:
        chosen=[positions[i] for i in orders[arm][:8]];valid=[p for p in chosen if p['feasible']]
        short_best=max((p['delta_U'] for p in valid),default=None)
        available=[x for x in (short_best,singleton) if x is not None]
        if not available:raise ValueError('no feasible shortlisted action including singleton')
        regret=max(0.,oracle-max(available))
        opportunity=best is not None and singleton is not None and best>singleton+EPS and (short_best is None or singleton>short_best+EPS)
        result.append(dict(arm=arm,oracle_existing_best_U=best,singleton_delta_U=singleton,shortlist_existing_best_U=short_best,
            oracle_action_best_U=oracle,shortlist_action_best_U=max(available),action_regret_U=regret,
            existing_regret_U=max(0.,best-short_best) if best is not None and short_best is not None else None,
            existing_status='NO_FEASIBLE_EXISTING' if best is None else 'NO_FEASIBLE_SHORTLIST' if short_best is None else 'OK',
            no_feasible_shortlist=not valid,full_positions=len(positions),full_feasible=len(feasible),shortlist_positions=len(chosen),shortlist_feasible=len(valid),
            best_covered=any(best-p['delta_U']<=EPS for p in valid) if best is not None else None,
            near_1U_covered=any(best-p['delta_U']<=1.+EPS for p in valid) if best is not None else None,
            singleton_missed_existing=opportunity,missed_existing_gain_U=best-singleton if opportunity else None,
            full_reasons=dict(Counter(p['reason'] for p in positions)),shortlist_reasons=dict(Counter(p['reason'] for p in chosen))))
    return result


def run(plan,out,limits):
    import importlib.metadata as md
    import numpy as np
    import jax
    from profit_core import ProfitTask,partial_batch,digest
    from profit_neural import load_checkpoint,CompiledPredictor,predict
    from experiment_scope import Scope,restricted_scope,require_operation
    from timed_search import single_cpu_guard
    jax.config.update('jax_default_matmul_precision','highest');affinity=single_cpu_guard()
    scope=Scope.from_dict(plan['scope'])
    context_rows=[];customer_rows=[];max_audit_error=0.
    with restricted_scope(scope):
        with limits.timing('checkpoint_load_sync_s'):
            trainer,meta=load_checkpoint(Path(plan['checkpoint']['path']))
            if trainer.steps!=1440 or meta['model']['variant']!='maskco_base':raise ValueError('wrong WM checkpoint')
            predictor=CompiledPredictor(trainer.model);predictor.state=jax.block_until_ready(predictor.state)
        save(out/'identity.json',dict(checkpoint=plan['checkpoint'],scope=plan['scope'],steps=trainer.steps,optimizer_updates=0,
            model=meta['model'],backend=[str(d) for d in jax.devices()],cpu_affinity=affinity,
            versions={n:md.version(n) for n in ('jax','jaxlib','numpy','flax','optax')},
            inference_precision='highest',extra_warmup_forwards=0,formal_test=False,validation_added=0))
        with (out/'positions.csv').open('x',encoding='utf-8-sig',newline='') as posfile,(out/'independent_routes.jsonl').open('x',encoding='utf-8') as audits,(out/'shortlists.jsonl').open('x',encoding='utf-8') as lists:
            writer=None
            for ctx in plan['contexts']:
                limits.check();cid=ctx['id'];before=tuple(tuple(r) for r in ctx['before_routes']);removed=tuple(ctx['removed'])
                if ctx['case'] not in CASES or len(removed)!=10 or len(set(removed))!=10:raise ValueError('context restriction')
                if sorted(i for r in before for i in r)!=list(range(1,101)):raise ValueError('source coverage')
                task=ProfitTask(ctx['case'],fold=0,role='train');cache=task.route
                def oracle(route):
                    limits.request('route_requests');old=cache.cache_info();start=time.perf_counter()
                    score=cache(tuple(route));elapsed=time.perf_counter()-start
                    hit=cache.cache_info().hits>old.hits
                    limits.count['oracle_hits' if hit else 'oracle_misses']+=1
                    limits.seconds['oracle_hit_envelope_s' if hit else 'oracle_miss_envelope_s']+=elapsed
                    return score
                task.route=oracle
                with limits.timing('features_inclusive_s'):
                    batch,partial=partial_batch(task,before,removed,'maskco_base')
                    inputs={k:batch[k] for k in ('features','adjacency','timestep')}
                    mask=np.asarray(removed)
                    if np.any(inputs['adjacency'][0,mask,:]) or np.any(inputs['adjacency'][0,:,mask]):raise ValueError('hidden masked adjacency')
                    if np.any(inputs['features'][0,mask,10]):raise ValueError('incorrect visibility flags')
                require_operation('infer');limits.request('forwards');start=time.perf_counter()
                with limits.timing('forward_sync_transfer_inclusive_s'):logits=predict(predictor,inputs)
                forward_s=time.perf_counter()-start
                with limits.timing('heatmap_logprob_s'):
                    logits=logits-logits.max(axis=1,keepdims=True);heat=logits-np.log(np.exp(logits).sum(axis=1,keepdims=True))
                bases=[];independent_bases=[]
                with limits.timing('visible_baselines_and_E_summaries_inclusive_s'):
                    for rid,route in enumerate(partial):
                        score=oracle(route)
                        if not score.feasible:raise ValueError('infeasible visible baseline: '+score.reason)
                        actual,err=independent_route(task,route,score,limits,audits,[cid,'baseline',rid])
                        max_audit_error=max(max_audit_error,err);bases.append(score);independent_bases.append(actual)
                nodes=task.ins['nodes'];demands=[r[3] for r in nodes];dist=task.ins['distance'];model=task.model
                for customer in sorted(removed):
                    with limits.timing('capacity_index_s'):entries,capacity_before=candidate_index(partial,demands,customer)
                    priorities={};orders={}
                    with limits.timing('H_score_sort_s'):
                        priorities['H']=[float(heat[a,customer]+heat[customer,b]-heat[a,b]) for rid,pos,a,b in entries];orders['H']=rank(entries,priorities['H'])
                    with limits.timing('D_score_sort_s'):
                        priorities['D']=[-(dist[a][customer]+dist[customer][b]-dist[a][b]) for rid,pos,a,b in entries];orders['D']=rank(entries,priorities['D'])
                    with limits.timing('E_score_sort_inclusive_s'):
                        with limits.timing('E_suffix_propagation_nested_s'):
                            priorities['E']=[propagate_fixed_departure(partial[rid],customer,pos,bases[rid],nodes,dist,
                                task.c['routing']['speed_km_per_min'],model.price,model.rate,model.cold,task.c['money']['distance_U_per_km']) for rid,pos,a,b in entries]
                        orders['E']=rank(entries,priorities['E'])
                    reverse={arm:{index:j+1 for j,index in enumerate(orders[arm])} for arm in ARMS}
                    positions=[]
                    for index,(rid,pos,a,b) in enumerate(entries):
                        limits.request('positions');route=partial[rid];candidate=route[:pos]+(customer,)+route[pos:]
                        score=oracle(candidate);baseline=bases[rid]
                        row=dict(context=cid,case=ctx['case'],seed=ctx['seed'],stage_s=ctx['stage_s'],customer=customer,kind='existing',route_id=rid,position=pos,a=a,b=b,
                            capacity_before=capacity_before,capacity_after=len(entries),feasible=score.feasible,reason=score.reason,
                            delta_U=None,delta_quality_loss_U=None,delta_distance_cost_U=None,delta_refrigeration_U=None,
                            departure=None,returned=None,min_quality=None,audit_max_error=None,
                            **{arm+'_priority':priorities[arm][index] for arm in ARMS},**{arm+'_rank':reverse[arm][index] for arm in ARMS})
                        if score.feasible:
                            actual,err=independent_route(task,candidate,score,limits,audits,[cid,customer,rid,pos]);prior=independent_bases[rid]
                            delta=score.net_benefit-baseline.net_benefit
                            quality=score.quality_loss_value-baseline.quality_loss_value
                            distance=(score.distance-baseline.distance)*task.c['money']['distance_U_per_km']
                            cold=score.refrigeration_cost-baseline.refrigeration_cost
                            check=[abs(delta-(actual['net_benefit']-prior['net_benefit'])),
                                abs(quality-(actual['quality_loss_value']-prior['quality_loss_value'])),
                                abs(distance-(actual['distance']-prior['distance'])*task.c['money']['distance_U_per_km']),
                                abs(cold-(actual['refrigeration_cost']-prior['refrigeration_cost'])),
                                abs(delta-(model.price*demands[customer]-quality-distance-cold))]
                            if max(check)>EPS:raise ValueError('delta component mismatch >1e-7')
                            max_audit_error=max(max_audit_error,err,*check)
                            row.update(delta_U=delta,delta_quality_loss_U=quality,delta_distance_cost_U=distance,delta_refrigeration_U=cold,
                                departure=score.departure,returned=score.returned,min_quality=score.min_quality,audit_max_error=max(err,*check))
                        positions.append(row)
                    limits.request('singletons');single=oracle((customer,));single_row=dict(positions[0]) if positions else dict(context=cid,case=ctx['case'],seed=ctx['seed'],stage_s=ctx['stage_s'],customer=customer,capacity_before=capacity_before,capacity_after=0)
                    single_row.update(kind='singleton',route_id=len(partial),position=0,a=0,b=0,feasible=single.feasible,reason=single.reason,
                        delta_U=single.net_benefit if single.feasible else None,delta_quality_loss_U=single.quality_loss_value if single.feasible else None,
                        delta_distance_cost_U=single.distance*task.c['money']['distance_U_per_km'] if single.feasible else None,
                        delta_refrigeration_U=single.refrigeration_cost if single.feasible else None,departure=single.departure if single.feasible else None,
                        returned=single.returned if single.feasible else None,min_quality=single.min_quality if single.feasible else None,audit_max_error=None,
                        **{arm+'_priority':None for arm in ARMS},**{arm+'_rank':None for arm in ARMS})
                    if single.feasible:
                        actual,err=independent_route(task,(customer,),single,limits,audits,[cid,customer,'singleton']);max_audit_error=max(max_audit_error,err);single_row['audit_max_error']=err
                    results=action_metrics(positions,single_row,orders)
                    for result in results:customer_rows.append(dict(context=cid,case=ctx['case'],seed=ctx['seed'],stage_s=ctx['stage_s'],customer=customer,**result))
                    with limits.timing('export_s'):
                        if writer is None:writer=csv.DictWriter(posfile,fieldnames=list(single_row));writer.writeheader()
                        writer.writerows(positions+[single_row]);posfile.flush()
                        lists.write(json.dumps(dict(context=cid,customer=customer,shortlists={arm:[dict(route_id=entries[i][0],position=entries[i][1],priority=priorities[arm][i]) for i in orders[arm][:8]] for arm in ARMS}),allow_nan=False)+'\n');lists.flush()
                context_rows.append(dict(id=cid,case=ctx['case'],seed=ctx['seed'],stage_s=ctx['stage_s'],source_iteration=ctx['source_iteration'],
                    source_started_s=ctx['source_started_s'],before_route_count=len(before),visible_route_count=len(partial),pending=len(removed),
                    forward_s_includes_transfer_sync=forward_s,first_forward_includes_JIT=len(context_rows)==0,timestep=float(inputs['timestep'][0]),
                    actual_forward_number=limits.count['forwards'],route_requests_so_far=limits.count['route_requests']))
                save(out/f'context_{cid}_complete.json',dict(context=context_rows[-1],counts=dict(limits.count),seconds=dict(limits.seconds)))
                print(json.dumps(dict(context=cid,contexts_complete=len(context_rows),counts=dict(limits.count))),flush=True)
        with limits.timing('export_s'):
            save(out/'contexts.json',context_rows);save(out/'customer_metrics.json',customer_rows)
            fields=list(customer_rows[0])
            with (out/'customer_metrics.csv').open('x',encoding='utf-8-sig',newline='') as f:
                writer=csv.DictWriter(f,fieldnames=fields);writer.writeheader();writer.writerows(customer_rows)
            aggregates={};per_case=[]
            for arm in ARMS:
                group=[r for r in customer_rows if r['arm']==arm]
                values=[]
                for case in CASES:
                    contexts=[]
                    for seed in (1000,1001):
                        for stage in (10,50):
                            context=[r for r in group if r['case']==case and r['seed']==seed and r['stage_s']==stage]
                            assert len(context)==10;contexts.append(math.fsum(r['action_regret_U'] for r in context)/10)
                    value=math.fsum(contexts)/4;values.append(value);per_case.append(dict(case=case,arm=arm,mean_R_U=value))
                valid=[r for r in group if r['best_covered'] is not None]
                existing_regrets=[r['existing_regret_U'] for r in group if r['existing_regret_U'] is not None]
                aggregates[arm]=dict(mean_R_U=math.fsum(values)/4,mean_existing_regret_U=math.fsum(existing_regrets)/len(existing_regrets) if existing_regrets else None,
                    best_covered=sum(r['best_covered'] for r in valid),near_1U_covered=sum(r['near_1U_covered'] for r in valid),coverage_denominator=len(valid),
                    no_feasible_existing=sum(r['oracle_existing_best_U'] is None for r in group),NO_FEASIBLE_SHORTLIST=sum(r['no_feasible_shortlist'] for r in group),
                    full_positions=sum(r['full_positions'] for r in group),full_feasible=sum(r['full_feasible'] for r in group),
                    shortlist_positions=sum(r['shortlist_positions'] for r in group),shortlist_feasible=sum(r['shortlist_feasible'] for r in group),
                    singleton_missed_existing=sum(r['singleton_missed_existing'] for r in group),
                    missed_existing_gain_sum_U=math.fsum(r['missed_existing_gain_U'] for r in group if r['missed_existing_gain_U'] is not None))
            h,e,d=[aggregates[a]['mean_R_U'] for a in ('H','E','D')]
            improved=sum(next(r['mean_R_U'] for r in per_case if r['case']==case and r['arm']=='E')<next(r['mean_R_U'] for r in per_case if r['case']==case and r['arm']=='H') for case in CASES)
            gates=dict(complete_audited=len(context_rows)==16 and limits.count['forwards']==16 and len(customer_rows)==480,
                H_R_gt_1=h>1,E_reduction_fraction_ge_20pct=h>0 and (h-e)/h>=.2,E_reduction_U_ge_1=h-e>=1,
                improved_cases_ge_3=improved>=3,E_NO_FEASIBLE_SHORTLIST_not_more=aggregates['E']['NO_FEASIBLE_SHORTLIST']<=aggregates['H']['NO_FEASIBLE_SHORTLIST'],E_R_less_than_D=e<d)
            result=dict(status='COMPLETE_FIXED_STATE_DIAGNOSTIC',decision='WORTH_PROPOSING_STAGE_B' if all(gates.values()) else 'STOP_ECONOMIC_RULE_PHASE_A',
                stage_B_authorized=False,stage_B_started=False,contexts=16,customer_action_sets=160,aggregates=aggregates,per_case=per_case,gates=gates,
                H_minus_E_U=h-e,E_relative_reduction=(h-e)/h if h else None,improved_cases=improved,max_absolute_audit_error=max_audit_error,
                counts=dict(limits.count),seconds=dict(limits.seconds),wall_s=limits.now()-limits.start,training_updates=0,validation_added=0,
                budget=[16,5,4,4],formal_test=False,whole_solution_coverage_audits=0,route_level_audits_only=True,
                timing_notes='E suffix nested in E scoring; baseline+audit+export nested in visible summaries; feature includes full-source feasibility oracle calls; predict includes transfer/JIT/synchronization; pure device/transfer separation unknown')
            save(out/'RESULTS.json',result)
        limits.check();save(out/'completion.json',dict(status='COMPLETE',wall_s=limits.now()-limits.start,counts=dict(limits.count),seconds=dict(limits.seconds)))


def main():
    parser=argparse.ArgumentParser();parser.add_argument('--plan',type=Path,required=True);parser.add_argument('--out',type=Path,required=True);parser.add_argument('--extension',type=Path,required=True);args=parser.parse_args()
    limits=Limits();args.out.mkdir(parents=True,exist_ok=False)
    try:
        sys.path[:0]=[str(args.extension/'scripts'),str(args.extension/'scripts/static_profit')]
        from project_paths import EXTENSION_ROOT
        assert EXTENSION_ROOT.resolve()==args.extension.resolve()
        plan=json.loads(args.plan.read_text(encoding='utf-8'))
        assert plan['status']=='ACTIVE_PHASE_A_ONLY' and len(plan['contexts'])==16
        run(plan,args.out,limits)
    except Exception as exc:
        save(args.out/'failure.json',dict(status='STOP_NO_RETRY_NOT_COMPLETE',error=type(exc).__name__+': '+str(exc),counts=dict(limits.count),seconds=dict(limits.seconds),wall_s=limits.now()-limits.start));raise


if __name__=='__main__':main()
