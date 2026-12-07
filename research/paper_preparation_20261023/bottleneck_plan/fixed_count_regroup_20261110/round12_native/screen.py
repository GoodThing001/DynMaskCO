"""Native bounded group generation with frozen Python strict acceptance."""
from collections import Counter
from contextlib import ExitStack
import ctypes as ct
from itertools import combinations,zip_longest
import json
import math
from pathlib import Path
import sys
import time
import traceback

import numpy as np

from kernel import EPS,save
from round02_kernel import disjoint_pack
from tail_kernel import Quota,STRICT_LIMIT,splice

ARMS=('PAIR','TRIPLE','LABELLED')
PREFIX_CAP=500_000


class Native:
    def __init__(self,path,dist,nodes,params):
        f=ct.CDLL(str(path)).regroup
        fp=ct.POINTER(ct.c_double)
        ip=ct.POINTER(ct.c_int)
        f.argtypes=[fp,fp,fp,ip,ip,fp,*[ct.c_int]*6,ct.c_double,ip,ip]
        f.restype=ct.c_double
        self.call=f
        self.fp,self.ip=fp,ip
        self.dist=np.ascontiguousarray(dist,dtype=np.float64)
        self.nodes=np.ascontiguousarray(nodes,dtype=np.float64)
        self.params=np.ascontiguousarray(params,dtype=np.float64)

    def solve(self,pair,values,cap,dominance,seconds):
        flat=np.asarray([c for r in pair for c in r],dtype=np.int32)
        lengths=np.asarray(list(map(len,pair)),dtype=np.int32)
        score=np.asarray(values,dtype=np.float64)
        k=len(pair)
        out=np.zeros(18,dtype=np.int32)
        work=np.zeros(4,dtype=np.int32)
        value=self.call(self.dist.ctypes.data_as(self.fp),self.nodes.ctypes.data_as(self.fp),
            self.params.ctypes.data_as(self.fp),flat.ctypes.data_as(self.ip),lengths.ctypes.data_as(self.ip),
            score.ctypes.data_as(self.fp),k,len(flat),k-1,k+1,cap,int(dominance),seconds,
            out.ctypes.data_as(self.ip),work.ctypes.data_as(self.ip))
        routes=[]
        i=1
        for _ in range(int(out[0])):
            n=int(out[i])
            routes.append(tuple(map(int,out[i+1:i+1+n])))
            i+=1+n
        return tuple(routes),value,dict(zip(('native_prefixes','native_pruned','native_dominated','native_truncated'),
                                            map(int,work),strict=True))


def qualify(workspace):
    dist=np.ones((101,101))
    np.fill_diagonal(dist,0)
    nodes=np.tile([1.,0.,100.,0.],(101,1))
    model=Native(workspace/'regroup.so',dist,nodes,[1.,.01,.8,10.,1.,.1,20.])
    for labelled in (False,True):
        routes,v,counts=model.solve(((1,2),(3,)),(16.4,7.7),2000,labelled,.25)
        if len(routes)!=1 or sorted(routes[0])!=[1,2,3] or abs(v-25.)>EPS or not counts['native_prefixes']:
            raise ValueError('native actual ABI and coverage test')
        routes,v,_=model.solve(((1,2),(3,4),(5,6)),(16.4,16.4,16.4),8000,labelled,.25)
        if len(routes)!=2 or sorted(c for r in routes for c in r)!=list(range(1,7)) or abs(v-50.)>EPS:
            raise ValueError('native three-source cover differs from full symmetric optimum')
    save(workspace/'outputs/native_qualification.json',dict(status='PASS',abi=True,symmetric_coverage=4,
          compiler='/usr/bin/g++',flags=['-std=c++17','-O3','-ffp-contract=off','-shared','-fPIC']))


def groups(task,routes,triples,deadline):
    distance=task.ins['distance']
    near={}
    for i,j in combinations(range(len(routes)),2):
        if time.perf_counter()>=deadline:
            return []
        near[i,j]=min(distance[a][b] for a in routes[i] for b in routes[j])
    pairs,three={},{}
    for i in range(len(routes)):
        neighbors=sorted((near[min(i,j),max(i,j)],j) for j in range(len(routes)) if i!=j)[:4]
        for d,j in neighbors:
            if len(routes[i])+len(routes[j])<=13:
                pairs[tuple(sorted((i,j)))]=d
        if triples:
            for (da,j),(db,k) in combinations(neighbors,2):
                group=tuple(sorted((i,j,k)))
                if sum(len(routes[x]) for x in group)<=13:
                    three[group]=min(three.get(group,math.inf),da+db)
    return [g for pair in zip_longest(sorted(pairs,key=lambda g:(pairs[g],g)),
                                    sorted(three,key=lambda g:(three[g],g))) for g in pair if g is not None]


def arm_run(task,native,cached,routes,value,arm,quota,native_counts):
    t0=time.perf_counter()
    deadline=t0+5
    before=quota.operations.copy()
    quota.strict_cap=min(STRICT_LIMIT,before['strict_requests']+400_000)
    cached.cache_clear()
    memo={}
    start=value
    history=[]
    for _ in range(8):
        if time.perf_counter()>=deadline-.06 or native_counts['native_prefixes']>=PREFIX_CAP:
            break
        candidates=groups(task,routes,arm!='PAIR',deadline-.055)
        moves=[]
        for group in candidates[:192]:
            available=deadline-time.perf_counter()-.045
            remain=PREFIX_CAP-native_counts['native_prefixes']
            if available<=.002 or not remain:
                break
            source=tuple(sorted(routes[i] for i in group))
            if source not in memo:
                values=[task.route(r).net_benefit for r in source]
                old=math.fsum(values)
                out,score,ops=native.solve(source,values,min(remain,30000),arm=='LABELLED',min(available,.04))
                native_counts.update(ops)
                if native_counts['native_prefixes']>PREFIX_CAP:
                    raise RuntimeError('native prefix protection')
                native_counts['native_groups']+=1
                gain=0.
                if score>old+EPS and time.perf_counter()<deadline-.03:
                    rows=[task.route(r) for r in out]
                    if not all(r.feasible for r in rows):
                        raise ValueError('native proposes infeasible route')
                    if sorted(c for r in out for c in r)!=sorted(c for r in source for c in r):
                        raise ValueError('native customer coverage')
                    strict=math.fsum(r.net_benefit for r in rows)
                    if abs(strict-score)>EPS:
                        raise ValueError('strict and native score disagree')
                    gain=strict-old
                memo[source]=out,gain
            else:
                native_counts['group_cache_hits']+=1
            out,gain=memo[source]
            if gain>EPS:
                kept=set(source)&set(out)
                moves.append((sum(1<<i for i in group if routes[i] not in kept),gain,
                              tuple(r for r in out if r not in kept)))
        selected,_,_=disjoint_pack(moves,single=False,deadline=min(deadline-.023,time.perf_counter()+.02))
        if not selected or time.perf_counter()>=deadline-.016:
            break
        candidate=splice(routes,selected)
        score=task.evaluate(candidate,audit=True)
        at=time.perf_counter()
        expected=math.fsum((value,*(g for _,g,_ in selected)))
        if abs(score['net_benefit_U']-expected)>EPS:
            raise ValueError('native packed candidate audit mismatch')
        if at>deadline:
            native_counts['late']+=1
            break
        routes,value=candidate,score['net_benefit_U']
        history.append(dict(score=score,routes=routes,elapsed_s=at-t0,selected=len(selected)))
    quota.strict_cap=STRICT_LIMIT
    return dict(arm=arm,gain_U=value-start,elapsed_s=time.perf_counter()-t0,
                counts=dict(quota.operations-before),native=dict(native_counts),history=history)


def main(workspace,out):
    start=time.perf_counter()
    quota=Quota()
    native_total=Counter()
    running_native=None
    completed,active=0,None
    try:
        plan=json.loads((workspace/'plan.json').read_text())
        sys.path.insert(0,str(Path(plan['frozen_root'])/'C-VRP_Cold-chainVehicleRoutingProblem/scripts/static_profit'))
        from action_calibration_search import Meter
        from experiment_scope import Scope,require_operation,restricted_scope
        from ofs_accounting import instrument
        from profit_core import ProfitTask

        scope=Scope.from_dict(json.loads((workspace/'scope.json').read_text()))
        with restricted_scope(scope),(out/'records.jsonl').open('x',encoding='utf8') as stream:
            require_operation('search')
            for row in plan['sources']:
                active=row['id']
                task=ProfitTask(row['case'],fold=0,role='train')
                identity=task.identity()
                if any(identity[k]!=v for k,v in row['task'].items()):
                    raise ValueError('source identity')
                m=task.model
                config=task.c
                native=Native(workspace/'regroup.so',task.ins['distance'],
                    np.asarray(task.ins['nodes'])[:,3:7],
                    [config['routing']['speed_km_per_min'],m.rate,m.minimum,m.price,
                     config['money']['distance_U_per_km'],m.cold,config['routing']['capacity_kg']])
                routes=tuple(map(tuple,row['routes']))
                before=quota.operations.copy()
                with ExitStack() as stack:
                    cached=instrument(task,quota,Meter(),stack)
                    value=task.evaluate(routes,audit=True)['net_benefit_U']
                    if abs(value-row['u55'])>EPS:
                        raise ValueError('source score')
                    setup=dict(quota.operations-before)
                    results=[]
                    for a in ARMS[completed%3:]+ARMS[:completed%3]:
                        running_native=Counter()
                        r=arm_run(task,native,cached,routes,value,a,quota,running_native)
                        native_total.update(running_native)
                        running_native=None
                        if native_total['native_prefixes']>114_000_000:
                            raise RuntimeError('global native prefix protection')
                        results.append(r)
                stream.write(json.dumps(dict(id=active,case=row['case'],seed=row['seed'],geometry=row['geometry'],
                    c60=row['c60'],u55=value,setup=setup,results=results,cumulative=dict(quota.operations)),
                    allow_nan=False)+'\n')
                stream.flush()
                completed+=1
        save(out/'completion.json',dict(status='COMPLETE',sources=completed,strict=dict(quota.operations),
            native=dict(native_total),elapsed_s=time.perf_counter()-start))
    except BaseException:
        save(out/'failure.json',dict(status='NOT_COMPLETE',source=active,completed=completed,
            strict=dict(quota.operations),native=dict(native_total+(running_native or Counter())),
            error=traceback.format_exc()))
        raise


if __name__=='__main__':
    main(Path(sys.argv[1]),Path(sys.argv[2]))
