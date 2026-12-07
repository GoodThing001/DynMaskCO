"""Endpoint accounting and independent audit for complete archived route covers."""
from collections import Counter,defaultdict
from contextlib import contextmanager
from dataclasses import asdict
import datetime
import json
import math
import os
from pathlib import Path
import time
from unittest.mock import patch


def save(path,data):
    path=Path(path);temporary=path.with_name(path.name+'.tmp')
    with temporary.open('w',encoding='utf-8') as stream:
        json.dump(data,stream,ensure_ascii=False,indent=2,allow_nan=False);stream.flush()
    os.replace(temporary,path)


def read(path):return json.loads(Path(path).read_text(encoding='utf-8'))


class Phase:
    def __init__(self,now=time.perf_counter):
        self.now=now;self.name='startup';self.start=now();self.cap=120
    def check(self):
        if self.now()-self.start>=self.cap:raise TimeoutError(self.name+' phase deadline')


class Ledger:
    CAPS=dict(strict=800,independent=800,solver_calls=8,states_started=8,states_complete=8)
    def __init__(self,output=None,now=time.perf_counter):
        self.output=output;self.now=now;self.phase=Phase(now)
        self.count=Counter({name:0 for name in self.CAPS});self.completed_phases=defaultdict(float)
        self.timing=defaultdict(float)
    def begin(self,name,cap):
        self.completed_phases[self.phase.name]+=self.now()-self.phase.start
        self.phase.name=name;self.phase.cap=cap;self.phase.start=self.now()
    def take(self,name,amount=1):
        self.phase.check()
        if amount<0 or self.count[name]+amount>self.CAPS[name]:raise RuntimeError('quota '+name)
        self.count[name]+=amount
        if self.output:save(self.output/'counts.json',dict(self.count))


def progress(out,ledger,ident=None,**fields):
    record=dict(utc=datetime.datetime.now(datetime.timezone.utc).isoformat(),monotonic=time.perf_counter(),
        phase=ledger.phase.name,phase_started=ledger.phase.start,phase_cap_s=ledger.phase.cap,
        id=ident,counts=dict(ledger.count),completed_phase_seconds=dict(ledger.completed_phases),**fields)
    save(out/'current_stage.json',record)
    with (out/'progress.jsonl').open('a',encoding='utf-8') as stream:
        stream.write(json.dumps(record,ensure_ascii=False,allow_nan=False)+'\n');stream.flush()
    print(json.dumps(record,ensure_ascii=False),flush=True)


class AuditMeter:
    def __init__(self,ledger):self.ledger=ledger;self.count=Counter()
    def request(self,name):
        if name!='route_requests':raise ValueError('unexpected independent request')
        self.ledger.take('independent')
    @contextmanager
    def timing(self,name):
        start=time.perf_counter()
        try:yield
        finally:self.ledger.timing[name]+=time.perf_counter()-start


def audit_endpoint(task,routes,ledger,directory):
    from route_pool import exact_cover
    from economic_shortlist_phaseA import independent_route
    exact_cover(routes,100)
    ledger.take('states_started')
    original=task.model.route
    def counted(route,*args,**kwargs):
        ledger.take('strict');return original(route,*args,**kwargs)
    with patch.object(task.model,'route',counted):
        results=task.model.solution(routes,enforce_quality=True)
    score=dict(net_benefit_U=math.fsum(r.net_benefit for r in results),
        quality_loss_value_U=math.fsum(r.quality_loss_value for r in results),
        distance_cost_U=task.c['money']['distance_U_per_km']*math.fsum(r.distance for r in results),
        distance_km=math.fsum(r.distance for r in results),
        refrigeration_cost_U=math.fsum(r.refrigeration_cost for r in results),
        used_vehicles=len(routes),minimum_quality=min(r.min_quality for r in results))
    score['equivalent_loss_cost_U']=math.fsum(score[k] for k in ('quality_loss_value_U','distance_cost_U','refrigeration_cost_U'))
    record=dict(routes=[list(r) for r in routes],route_results=[asdict(r) for r in results],strict_score=score,
                status='STRICT_SCORED_INDEPENDENT_PENDING')
    save(directory/'endpoint.json',record)
    values=[];maximum=0.;meter=AuditMeter(ledger)
    with (directory/'endpoint_independent_routes.jsonl').open('x',encoding='utf-8') as stream:
        for route,result in zip(routes,results):
            actual,error=independent_route(task,tuple(route),result,meter,stream,'endpoint')
            values.append(actual);maximum=max(maximum,error)
    independent=math.fsum(r['net_benefit'] for r in values)
    difference=abs(independent-score['net_benefit_U'])
    if difference>1e-7:raise ValueError('independent complete amount mismatch')
    record.update(status='PASS_STRICT_AND_INDEPENDENT',independent_net_benefit_U=independent,
        maximum_route_field_error=maximum,complete_amount_error=difference)
    save(directory/'endpoint.json',record);ledger.take('states_complete')
    return record


def aggregate(records,ids):
    full=len(records)==len(ids)==8 and [r['id'] for r in records]==ids
    cases=('r101','r201','rc101','rc201');case_results={}
    for case in cases:
        rows=[r for r in records if r['case']==case]
        case_results[case]=dict(completed=len(rows),mean_R30_minus_B60_U=(math.fsum(r['R30_minus_B60_U'] for r in rows)/2 if len(rows)==2 else None))
    mean=math.fsum(v['mean_R30_minus_B60_U'] for v in case_results.values())/4 if full else None
    positive=sum(v['mean_R30_minus_B60_U']>1 for v in case_results.values()) if full else None
    not_worse=all(r['R30_minus_B30_U']>=-1e-7 for r in records) if full else None
    passed=full and not_worse and mean>0 and positive>=3
    return dict(status='COMPLETE' if full else 'NOT_COMPLETE',decision=('ELIGIBLE_TO_REQUEST_P2_ONLY' if passed else 'STOP_FIXED_30S_ROUTE_POOL_RULE') if full else 'NOT_COMPLETE',
        primary_mean_R30_minus_B60_U=mean,cases_above_1U=positive,all_not_worse_B30=not_worse,
        case_results=case_results,P2_authorized=False)
