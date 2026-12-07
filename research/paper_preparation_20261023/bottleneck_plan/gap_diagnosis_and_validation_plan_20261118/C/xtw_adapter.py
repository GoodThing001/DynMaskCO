"""Preregistered 100-customer projections under the frozen economic model."""
from functools import lru_cache
from pathlib import Path
import hashlib
import json
import math
import time
import traceback

_installed=False

def mapped_source(path):
    fields,sections,active={},{},None
    for line in Path(path).read_text(encoding='utf-8').splitlines():
        line=line.strip()
        if not line:continue
        if line.endswith('_SECTION'):
            active=line;sections[active]=[]
        elif line in ('EOF','-1'):continue
        elif active:sections[active].append(line.split())
        elif ':' in line:
            key,value=line.split(':',1);fields[key.strip()]=value.strip()
    dimension=int(fields['DIMENSION'])
    if fields['NAME']!=f'XTW-n{dimension}' or dimension not in [204, 209, 214, 219, 223, 228, 233, 237, 242, 247]:raise ValueError('preregistered XTW size domain')
    coordinates={int(r[0]):tuple(map(float,r[1:])) for r in sections['NODE_COORD_SECTION']}
    demand={int(r[0]):float(r[1]) for r in sections['DEMAND_SECTION']}
    service={int(r[0]):float(r[1]) for r in sections['SERVICE_TIME_SECTION']}
    windows={int(r[0]):tuple(map(float,r[1:])) for r in sections['TIME_WINDOW_SECTION']}
    if any(set(x)!=set(range(1,dimension+1)) for x in (coordinates,demand,service,windows)):raise ValueError('source fields or IDs incomplete')
    q,h=float(fields['CAPACITY']),windows[1][1]
    if q<=0 or h<=0 or windows[1][0]!=0 or demand[1]!=0 or service[1]!=0:raise ValueError('source capacity/horizon/depot')
    alpha,beta=20000/q,1440/h
    selected=list(range(1,102))
    nodes=[[i-1,coordinates[i][0]*beta,coordinates[i][1]*beta,demand[i]*alpha,
            windows[i][0]*beta,windows[i][1]*beta,service[i]*beta] for i in selected]
    if any(not math.isfinite(v) for row in nodes for v in row):raise ValueError('finite source mapping required')
    if any(r[3]<=0 or r[6]<0 or r[5]<r[4] for r in nodes[1:]):raise ValueError('invalid mandatory source customer')
    return dict(case=f'xtw_n{dimension}_p100',source_name=fields['NAME'],source_dimension=dimension,
                selected_source_ids=selected,selection='depot1 and first100 customer IDs2..101',nodes=nodes,
                source_capacity=q,source_horizon=h,demand_scale=alpha,time_coordinate_scale=beta,
                mapping='mass=20000/Q; time,service,coordinates=1440/H; exact Euclidean',
                source_sha256=hashlib.sha256(Path(path).read_bytes()).hexdigest())

def install(plan):
    global _installed
    if _installed:return
    import experiment_scope as scope
    import profit_core as core
    from publication_model_v1_strict import PublicationModel,load_config
    original_identity,original_task=scope.identity,core.ProfitTask
    entries=plan['derived_instances']
    def identity(case,fold,role):
        if case in entries and type(fold) is int and fold==0 and role=='validation':return fold,role,case
        return original_identity(case,fold,role)
    scope.identity=identity
    class ExternalTask(original_task):
        def __init__(self,case,*,fold,role,profile='main_Product1',minimum_quality=.8,value_multiplier=1):
            scope.require_case(case,fold,role)
            if case not in entries or (fold,role,profile,minimum_quality,value_multiplier)!=(0,'validation','main_Product1',.8,1):raise ValueError('only preregistered external conditions authorized')
            entry=entries[case];path=Path(plan['paths']['workspace'])/entry['file'];raw=path.read_bytes()
            if hashlib.sha256(raw).hexdigest()!=entry['sha256']:raise ValueError('derived task identity differs')
            data=json.loads(raw);rows=data['nodes']
            if data['case']!=case or len(rows)!=101 or [r[0] for r in rows]!=list(range(101)):raise ValueError('declared 100-customer projection required')
            ins=dict(name=case,path=str(path),nodes=rows,sha256=entry['sha256'],geometry_sha256=entry['geometry_sha256'],distance=[[math.dist(a[1:3],b[1:3]) for b in rows] for a in rows])
            self.c=load_config();self.model=PublicationModel(ins,self.c,profile,minimum_quality)
            self.ins,self.fold,self.role=ins,fold,role
            self.condition=dict(profile=profile,minimum_quality=minimum_quality,value_multiplier=value_multiplier)
            self.route=lru_cache(maxsize=30000)(self.model.route)
    def task(case,**kwargs):return ExternalTask(case,**kwargs) if case in entries else original_task(case,**kwargs)
    core.ProfitTask=task;_installed=True

def admit(plan,quota,out):
    from contextlib import ExitStack
    from canonical_split_entry import meter_new,produce
    from canonical_split_runtime import write
    from ofs_accounting import instrument
    from profit_core import ProfitTask
    for case in plan['derived_instances']:
        before,start,meter=quota.snapshot(),time.perf_counter(),meter_new()
        error,result=None,None
        identity='data_admission_'+case
        quota.begin(identity,domain='prep',limits=dict(prep_strict=200,independent=100,forward_attempts=0))
        try:
            task=ProfitTask(case,fold=0,role='validation');routes=tuple((i,) for i in range(1,101))
            with ExitStack() as stack:
                instrument(task,quota,meter,stack);result=task.evaluate(routes,audit=True)
            write(out/(identity+'.json'),dict(status='PASS',task=task.identity(),witness='100 mandatory singleton routes',routes=routes,score=result,elapsed_s=time.perf_counter()-start),new=True)
        except BaseException:
            error=traceback.format_exc();raise
        finally:
            try:produce(out,'load',identity,before,quota,meter,status='PASS' if result is not None else 'FAILED',error=error,extra=dict(elapsed_s=time.perf_counter()-start,data_role='external_transfer'))
            finally:quota.end()
