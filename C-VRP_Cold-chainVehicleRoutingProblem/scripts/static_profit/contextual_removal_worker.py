"""Finite two-version contextual removal campaign with frozen B reconstruction."""
import argparse
from contextlib import ExitStack
import csv
import datetime as dt
import json
import math
import os
from pathlib import Path
import subprocess
import sys
import time
import traceback
import threading
import signal
from unittest.mock import patch
import numpy as np

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from project_paths import EXTENSION_ROOT,validate_layout
from contextual_removal_features import source_features,candidates,topology
from contextual_removal_model import fit,ensemble,probabilities
from action_calibration_search import Meter,audited_offer
from action_calibration_mechanism_v2 import Provider
from economic_shortlist_phaseB import save,protection,bind_cpu,resource_probe,resource_admitted,Telemetry
from economic_destroy_worker import load_frozen

CASES=('r101','r201','rc101','rc201')
EPS=1e-7
def read(p):return json.loads(Path(p).read_text(encoding='utf-8-sig'))
def routes_key(r):return tuple(sorted(tuple(x) for x in r))
def jsonl(p,row):
    with Path(p).open('a',encoding='utf-8') as f:f.write(json.dumps(row,allow_nan=False)+'\n');f.flush()

class CapacityGuard:
    def __init__(self,out,deadline):
        self.out,self.deadline=out,deadline;self.gpu_start=None;self.stop=threading.Event();self.failure=None
        self.thread=threading.Thread(target=self.watch,daemon=True)
    def watch(self):
        import psutil
        process=psutil.Process();tick=0
        try:
            while not self.stop.is_set():
                members=[process]+process.children(recursive=True);rss=0;affinities=[];pids=[]
                for member in members:
                    try:
                        rss+=member.memory_info().rss;affinities.append(member.cpu_affinity());pids.append(member.pid)
                    except psutil.NoSuchProcess:pass
                if rss>4*2**30:raise MemoryError('4GiB owned tree working-set protection')
                if any(a!=process.cpu_affinity() for a in affinities):raise RuntimeError('owned CPU affinity changed')
                if time.perf_counter()>self.deadline:raise TimeoutError('8h end-to-end protection')
                if self.gpu_start is not None and time.perf_counter()-self.gpu_start>14400:raise TimeoutError('4h GPU allocation protection')
                if tick%6==0 and sum(p.stat().st_size for p in self.out.rglob('*') if p.is_file())>10*2**30:raise RuntimeError('10GiB output protection')
                jsonl(self.out/'capacity.jsonl',dict(utc=dt.datetime.now(dt.timezone.utc).isoformat(),rss_bytes=rss,processes=pids))
                tick+=1;self.stop.wait(5)
        except BaseException as exc:
            self.failure=type(exc).__name__+': '+str(exc);jsonl(self.out/'capacity_failure.jsonl',dict(error=self.failure))
            os.kill(os.getpid(),signal.SIGUSR1)
    def close(self):self.stop.set();self.thread.join(timeout=6)

class Quota:
    def __init__(self,ledger):
        self.ledger=ledger;self.phase='setup';self.cell_id=None;self.cell_active=False
        self.cell_requests=0;self.core=0;self.post_requests=0;self.independent=0;self.forwards=0;self.first_failure=None
    def record_failure(self,s):
        if self.first_failure is None:self.first_failure=str(s)
    def route(self,n=1):
        if self.first_failure:raise RuntimeError(self.first_failure)
        if self.cell_active and self.cell_requests+n>3000000:raise RuntimeError('unit request cap')
        if self.phase in ('post','closing'):
            if self.post_requests+n>2000000:raise RuntimeError('strict closing/post pool')
            self.post_requests+=n
        else:
            if self.core+n>180000000:raise RuntimeError('strict core pool')
            self.core+=n
        if self.cell_active:self.cell_requests+=n
        self.check_total()
    def independent_route(self,n=1):
        if self.independent+n>2000000:raise RuntimeError('independent recomputation pool')
        if self.cell_active and self.cell_requests+n>3000000:raise RuntimeError('unit including audit cap')
        self.independent+=n
        if self.cell_active:self.cell_requests+=n
        self.check_total()
    def check_total(self):
        if self.core+self.post_requests+self.independent>184000000:raise RuntimeError('all request cap')
    def forward(self):
        if self.forwards>=200000:raise RuntimeError('forward cap')
        self.forwards+=1;self.ledger['maskco_forwards']=self.forwards
    def require_core(self):
        if self.phase!='core' or self.first_failure:raise RuntimeError('no core work in closing/post')
    def begin_cell(self,cid):
        if self.cell_active or self.first_failure:raise RuntimeError('active or failed unit')
        self.cell_id=cid;self.cell_active=True;self.cell_requests=0;self.phase='core'
    def end_cell(self):self.cell_active=False;self.phase='between'
    def snapshot(self):return dict(core_strict=self.core,post_closing_strict=self.post_requests,
        independent=self.independent,total=self.core+self.post_requests+self.independent,
        forward_attempts=self.forwards,cell_id=self.cell_id,cell_requests=self.cell_requests,phase=self.phase,first_failure=self.first_failure)

def instrument(task,quota,meter,stack):
    import profit_core as core
    cached,direct,evaluate,audit=task.route,task.model.route,task.evaluate,core.independent_audit
    task.last_evaluation=None
    def route(r,*a,**kw):
        quota.route();meter.count['route_requests']+=1;before=cached.cache_info().misses
        with meter.timing('route_oracle_inclusive_s'):result=cached(r,*a,**kw)
        meter.count['cache_miss' if cached.cache_info().misses>before else 'cache_hit']+=1
        return result
    def direct_route(*a,**kw):
        quota.route();meter.count['direct_model_requests']+=1
        with meter.timing('direct_model_s'):return direct(*a,**kw)
    def evaluation(r,*,audit=False):
        with meter.timing('evaluation_with_audit_s' if audit else 'evaluation_s'):result=evaluate(r,audit=audit)
        task.last_evaluation=result;return result
    def independent(model,scores,*a,**kw):
        quota.independent_route(len(scores));meter.count['online_independent_routes']+=len(scores)
        with meter.timing('online_independent_audit_s'):return audit(model,scores,*a,**kw)
    stack.enter_context(patch.object(task,'route',route));stack.enter_context(patch.object(task.model,'route',direct_route))
    stack.enter_context(patch.object(task,'evaluate',evaluation));stack.enter_context(patch.object(core,'independent_audit',independent))
    return cached

def matrix(version,confirmation=False):
    arms=('B','C','ALNS') if confirmation else ('B','Q','C','ALNS')
    seeds=(4200,4201) if confirmation else (4100,4101)
    cells=[]
    for block,(case,seed) in enumerate((c,s) for c in CASES for s in seeds):
        shift=block%len(arms)
        for arm in arms[shift:]+arms[:shift]:
            cells.append(dict(id=f'{version}_{case}_{seed}_{arm}',case=case,seed=seed,arm=arm,version=version,regime='wall60',seconds=60,iterations=1000000,block=block))
    return cells

def uniform_pool(rng):
    pool=[];seen=set()
    while len(pool)<8:
        draw=tuple(int(i) for i in rng.choice(np.arange(1,101),10,replace=False));key=tuple(sorted(draw))
        if key not in seen:seen.add(key);pool.append(draw)
    return pool

class Removal:
    def __init__(self,cell,task,holder,models,meter,emit):
        self.cell,self.task,self.holder,self.models,self.meter,self.emit=cell,task,holder,models,meter,emit
        self.rng=np.random.default_rng(cell['seed']);self.choose=np.random.default_rng(cell['seed']+100000)
        self.source_key=None;self.source=None;self.records=0
    def choice(self,a,size,replace):
        from profit_search import check_time
        clock=self.holder['clock'];check_time(clock.deadline);start=time.perf_counter()
        if self.cell['arm']=='B':return self.rng.choice(a,size=size,replace=replace)
        with self.meter.timing('pool_feature_score_select_s'):
            pool=uniform_pool(self.rng);routes=self.holder['routes'];key=tuple(tuple(r) for r in routes)
            if key!=self.source_key:
                with self.meter.timing('source_features_s'):self.source=source_features(self.task,routes)
                self.source_key=key;self.meter.count['source_refreshes']+=1
            x,z=candidates(self.source,routes,pool)
            with self.meter.timing('small_model_inference_s'):score=ensemble(self.models,x,z)
            if self.cell['arm']=='Q':index=int(self.choose.integers(8));exploration=True
            else:
                exploration=bool(self.choose.random()<.25)
                index=int(self.choose.integers(8)) if exploration else int(self.choose.choice(np.flatnonzero(score==score.max())))
        self.records+=1;self.meter.count['scored_sets']+=8
        self.emit(dict(iteration=self.records,source_routes=routes,pool=pool,scores=score.tolist(),selected=index,
            exploration=exploration,selection_s=time.perf_counter()-start,completed_s=clock.elapsed()))
        check_time(clock.deadline);return np.asarray(pool[index],dtype=int)

def solve_neural(cell,predictor,models,quota,out):
    import profit_core as core
    import profit_search as search
    import timed_search as timed
    from economic_destroy_selection import numpy_removal_interface
    task=core.ProfitTask(cell['case'],fold=0,role='train');meter=Meter();provider=Provider(cell['arm'],predictor,quota,meter)
    oldclock,oldrepair=timed.SearchClock,timed.repair;holder={};quota.begin_cell(cell['id'])
    candidate_path=out/'candidates'/(cell['id']+'.jsonl');selection_path=out/'selections'/(cell['id']+'.jsonl')
    def emit(row):jsonl(candidate_path,dict(cell=cell['id'],case=cell['case'],**row))
    with ExitStack() as stack:
        cached=instrument(task,quota,meter,stack)
        class Clock(oldclock):
            def __init__(self,*a,**kw):super().__init__(*a,**kw);holder['clock']=self
            def offer(self,routes,iteration):
                accepted=audited_offer(self,routes,iteration,emit)
                if accepted:holder['routes']=tuple(tuple(r) for r in routes)
                return accepted
            def finish(self,method,iterations,**extra):
                save(out/'diagnostics'/(cell['id']+'_core.json'),dict(history=self.events,elapsed_s=self.elapsed(),quota=quota.snapshot(),failure=self.failure))
                quota.phase='closing'
                return super().finish(method,iterations,**extra)
        def repair(*a,**kw):
            quota.require_core()
            with meter.timing('repair_inclusive_s'):routes=oldrepair(*a,**kw)
            meter.count['complete_reconstructions_returned']+=1
            emit(dict(kind='candidate',routes=routes,score=task.last_evaluation,completed_before_output_s=holder['clock'].elapsed()))
            if holder['clock'].elapsed()<=60:meter.count['complete_reconstructions_in_budget']+=1
            return routes
        stack.enter_context(patch.object(timed,'SearchClock',Clock));stack.enter_context(patch.object(timed,'repair',repair))
        adapter=Removal(cell,task,holder,models,meter,lambda r:jsonl(selection_path,r))
        stack.enter_context(patch.object(timed,'np',numpy_removal_interface(adapter)))
        try:result=timed.guided_search(task,provider,'maskco_base',seconds=60,iterations=1000000,seed=cell['seed'],remove_count=10,topk=8)
        except BaseException as exc:
            clock=holder.get('clock')
            save(out/'diagnostics'/(cell['id']+'_failure.json'),dict(error=type(exc).__name__+': '+str(exc),
                history=clock.events if clock is not None else [],counts=dict(meter.count),quota=quota.snapshot()))
            raise
    result['removal_stream']=dict(seed=cell['seed'],pool_size=1 if cell['arm']=='B' else 8,
        choice_seed=None if cell['arm']=='B' else cell['seed']+100000,
        policy='original uniform B' if cell['arm']=='B' else 'uniform pool; independent choice; adaptive trajectories may diverge')
    result.update(cell,counts=dict(meter.count),phase_seconds=dict(meter.seconds),cache_info=cached.cache_info()._asdict(),quota=quota.snapshot())
    if result['failure'] or not result['selected_incumbent_in_budget']:raise RuntimeError('failed neural unit '+cell['id']+': '+str(result['failure']))
    quota.end_cell();save(out/'cells'/(cell['id']+'.json'),result);return result

def solve_classical(cell,quota,out):
    from profit_core import ProfitTask
    import timed_search as timed
    task=ProfitTask(cell['case'],fold=0,role='train');meter=Meter();quota.begin_cell(cell['id'])
    old=timed.SearchClock
    with ExitStack() as stack:
        cached=instrument(task,quota,meter,stack)
        class Clock(old):
            def finish(self,*a,**kw):quota.phase='closing';return super().finish(*a,**kw)
        stack.enter_context(patch.object(timed,'SearchClock',Clock))
        result=timed.classical_search(task,'alns',seconds=60,iterations=1000000,seed=cell['seed'])
    result.update(cell,counts=dict(meter.count),phase_seconds=dict(meter.seconds),cache_info=cached.cache_info()._asdict(),quota=quota.snapshot())
    if result['failure'] or not result['selected_incumbent_in_budget']:raise RuntimeError('failed ALNS unit '+cell['id'])
    quota.end_cell();save(out/'cells'/(cell['id']+'.json'),result);return result

def audit_states(states,quota,out,name):
    from profit_core import ProfitTask
    from economic_shortlist_phaseA import independent_route
    previous=quota.phase;quota.phase='post';meter=Meter();maximum=0.;routes_count=0
    def request(_):quota.independent_route()
    meter.request=request;tasks={};unique={}
    for s in states:
        key=(s['case'],tuple(tuple(r) for r in s['routes']))
        if key in unique:
            if abs(unique[key]['score']['net_benefit_U']-s['score']['net_benefit_U'])>EPS:raise ValueError('duplicate state inconsistent')
        else:unique[key]=s
    with (out/(name+'_routes.jsonl')).open('x',encoding='utf-8') as log:
        for j,s in enumerate(unique.values()):
            task=tasks.setdefault(s['case'],ProfitTask(s['case'],fold=0,role='train')) if s['case'] not in tasks else tasks[s['case']]
            routes=s['routes']
            if sorted(i for r in routes for i in r)!=list(range(1,101)):raise ValueError('audit coverage')
            records=[]
            for rid,r in enumerate(routes):
                quota.route();score=task.route(tuple(r))
                if not score.feasible:raise ValueError('audit infeasible')
                actual,error=independent_route(task,tuple(r),score,meter,log,dict(state=j,case=s['case'],route=rid))
                maximum=max(maximum,error);records.append(actual);routes_count+=1
            sums=dict(net_benefit_U=math.fsum(r['net_benefit'] for r in records),quality_loss_value_U=math.fsum(r['quality_loss_value'] for r in records),
                distance_km=math.fsum(r['distance'] for r in records),refrigeration_cost_U=math.fsum(r['refrigeration_cost'] for r in records))
            if len(routes)!=s['score']['used_vehicles']:raise ValueError('audit vehicles')
            for k,v in sums.items():
                maximum=max(maximum,abs(v-s['score'][k]))
                if abs(v-s['score'][k])>EPS:raise ValueError('audit amount '+k)
    quota.phase=previous
    proof=dict(status='PASS_REQUIRED_STATES',states=len(unique),routes=routes_count,max_absolute_error=maximum)
    save(out/(name+'.json'),proof);return proof

def prepare_groups(raw,quota,out):
    from profit_core import ProfitTask
    tasks={};groups=[];meter=Meter();quota.phase='core'
    with ExitStack() as stack:
        for case in CASES:
            tasks[case]=ProfitTask(case,fold=0,role='train');instrument(tasks[case],quota,meter,stack)
        for g in raw:
            source=source_features(tasks[g['case']],g['routes'])
            x,z=candidates(source,g['routes'],[r['removed'] for r in g['candidates']])
            for r,topo in zip(g['candidates'],z[:,:4]):
                if 'x' in r and not np.array_equal(topo,np.asarray(r['x'])):raise ValueError('original topology mismatch')
            labels=np.asarray([r['labels'] for r in g['candidates']],np.float64);y=labels[:,0];a=np.where(y>EPS,y,0.)
            groups.append(dict(g,x=x,z=z,labels=labels,a=a))
    quota.phase='between';save(out/'source_feature_counts.json',dict(meter.count));return groups

def filter_training(groups,holdout,inventory):
    old_ids=set(next(s['training_group_ids'] for s in inventory['split_scale_permutation_references'] if s['heldout_case']==holdout))
    held=[g for g in groups if g['case']==holdout]
    source_keys={routes_key(g['routes']) for g in held}
    candidate_keys={routes_key(r['endpoint']) for g in held for r in g['candidates'] if 'endpoint' in r}
    selected=[];excluded=[]
    for g in groups:
        if g['case']==holdout:continue
        if (g['origin']=='old' and g['id'] not in old_ids) or routes_key(g['routes']) in source_keys or any(routes_key(r['endpoint']) in candidate_keys for r in g['candidates'] if 'endpoint' in r):excluded.append(g['id'])
        else:selected.append(g)
    return selected,excluded

def offline(groups,inventory,version,out,ledger,progress,deadline):
    folder=out/version;folder.mkdir();(folder/'models').mkdir();deployed={};fit_records=[];group_rows=[]
    for case in CASES:
        train,excluded=filter_training(groups,case,inventory);test=[g for g in groups if g['case']==case and g['origin']=='old']
        save(folder/(case+'_split.json'),dict(training=[g['id'] for g in train],evaluation=[g['id'] for g in test],excluded=excluded))
        predictions={}
        for arm in ('C','N','S'):
            models=[]
            for seed in (6100,6101):
                p,record=fit(train,case,arm,seed,version,progress,ledger,deadline)
                record['excluded_group_ids']=excluded;models.append((p,record['scale']));fit_records.append(record)
                np.savez(folder/'models'/f'{case}_{arm}_{seed}.npz',**p)
            predictions[arm]=[ensemble(models,g['x'],g['z'],arm) for g in test]
            if arm=='C':deployed[case]=models
        for j,g in enumerate(test):
            values={};n=len(g['a']);orig=g['labels'];accept=(orig[:,0]>EPS)
            for arm in ('R','C','N','S'):
                prob=np.full(n,1/n) if arm=='R' else probabilities(predictions[arm][j])
                values[arm]=dict(accept_U=float(prob@g['a']),delta_U=float(prob@orig[:,0]),regret_U=float(orig[:,0].max()-prob@orig[:,0]),
                    quality_gain_U=float(prob@(orig[:,1]*accept)),distance_gain_U=float(prob@(orig[:,2]*accept)),
                    refrigeration_gain_U=float(prob@(orig[:,3]*accept)),vehicles=float(prob@np.asarray([r['vehicles'] for r in g['candidates']])))
            row=dict(version=version,id=g['id'],case=case,candidates=n,metrics=values,
                audit_levels=sorted({o['audit_level'] for r in g['candidates'] for o in r.get('observations',[])}))
            group_rows.append(row);jsonl(folder/'offline_groups.jsonl',row)
    per={case:{arm:{key:float(np.mean([g['metrics'][arm][key] for g in group_rows if g['case']==case]))
        for key in ('accept_U','delta_U','regret_U','quality_gain_U','distance_gain_U','refrigeration_gain_U','vehicles')} for arm in ('R','C','N','S')} for case in CASES}
    differences={pair:float(np.mean([per[c]['C']['accept_U']-per[c][other]['accept_U'] for c in CASES]))
        for pair,other in (('C_R','R'),('C_N','N'),('C_S','S'))}
    positive=sum(per[c]['C']['accept_U']>per[c]['R']['accept_U'] for c in CASES)
    gates=dict(C_R_gt1=differences['C_R']>1,three_positive=positive>=3,C_N_positive=differences['C_N']>0,C_S_positive=differences['C_S']>0)
    report=dict(version=version,status='COMPLETE',passed=all(gates.values()),gates=gates,differences=differences,positive_cases=positive,per_case=per,
        evaluation='original146 groups only; historical visited candidates; not online benefits')
    save(folder/'fits.json',fit_records);save(folder/'offline_summary.json',report)
    progress('version_offline_complete',**report);return report,deployed

def collect_labels(raw,source_rows,predictor,quota,out,ledger,deadline,progress):
    from profit_core import ProfitTask
    from profit_search import repair,remove_customers,BudgetExpired
    begin=time.perf_counter();new=[];rngs={c:np.random.default_rng(5100+j) for j,c in enumerate(CASES)}
    existing={(g['case'],routes_key(g['routes']),tuple(sorted(r['removed']))):r for g in raw for r in g['candidates']}
    for source in source_rows:
        g=dict(source,candidates=[]);case=g['case'];pool=uniform_pool(rngs[case]);task=ProfitTask(case,fold=0,role='train');meter=Meter()
        for index,removed in enumerate(pool):
            if time.perf_counter()-begin>1800:raise TimeoutError('label stage')
            old=existing.get((case,routes_key(g['routes']),tuple(sorted(removed))))
            if old is not None:
                g['candidates'].append(dict(old,reused=True));continue
            cid=g['id']+f'_{index}';quota.begin_cell(cid);ledger['new_label_rebuilds']+=1
            if ledger['new_label_rebuilds']>512:raise RuntimeError('label cap')
            started=time.perf_counter();record=dict(id=cid,case=case,source=g['id'],removed=removed,status=None)
            try:
                with protection(2,deadline),ExitStack() as stack:
                    instrument(task,quota,meter,stack);provider=Provider('B',predictor,quota,meter)
                    source_score=task.evaluate(g['routes'],audit=True)
                    heat=provider.heatmap(task,g['routes'],removed,'maskco_base',0)
                    endpoint=repair(task,remove_customers(g['routes'],removed),removed,heatmap=heat,topk=8,regret=True,
                        deadline=started+2,implementation='vectorized',fallback=False)
                    result=task.evaluate(endpoint,audit=True)
                    if time.perf_counter()>started+2:raise BudgetExpired()
                    label=[result['net_benefit_U']-source_score['net_benefit_U'],
                        source_score['quality_loss_value_U']-result['quality_loss_value_U'],source_score['distance_km']-result['distance_km'],
                        source_score['refrigeration_cost_U']-result['refrigeration_cost_U']]
                    item=dict(removed=list(removed),labels=label,vehicles=result['used_vehicles'],endpoint=endpoint,
                        source_vehicles=source_score['used_vehicles'],observations=[dict(audit_level='NEW_STRICT_AND_INDEPENDENT_COMPLETE',source_record=g['source_reference'])])
                    g['candidates'].append(item);record.update(status='COMPLETE',endpoint=endpoint,score=result,labels=label)
            except (BudgetExpired,TimeoutError):record['status']='INCOMPLETE_2S_NO_RETRY'
            finally:
                record.update(seconds=time.perf_counter()-started,quota=quota.snapshot(),counts=dict(meter.count));jsonl(out/'labels.jsonl',record);quota.end_cell()
        if len(g['candidates'])<2:raise RuntimeError('insufficient completed candidates in new fixed source '+g['id'])
        new.append(g);progress('label_source_complete',id=g['id'],complete=len(g['candidates']),attempted=ledger['new_label_rebuilds'])
    save(out/'new_groups.json',new)
    states=[dict(case=r['case'],routes=r['endpoint'],score=r['score']) for r in (json.loads(s) for s in (out/'labels.jsonl').read_text().splitlines()) if r['status']=='COMPLETE']
    audit_states(states,quota,out,'label_independent_verification');ledger['label_seconds']=time.perf_counter()-begin
    return new

def online(models,version,plan,quota,out,ledger,deadline,progress,confirmation=False):
    folder=out/(version+('_confirmation' if confirmation else '_development'));folder.mkdir()
    for sub in ('cells','candidates','selections','diagnostics'):(folder/sub).mkdir()
    cells=matrix(version,confirmation);save(folder/'matrix_locked.json',cells);results=[]
    for cell in cells:
        ledger['search_units']+=1
        if ledger['search_units']>88:raise RuntimeError('search cap')
        progress('cell_begin',id=cell['id'],confirmation=confirmation)
        with protection(75,deadline):
            if cell['arm']=='ALNS':
                request=folder/(cell['id']+'_request.json');save(request,dict(cell=cell,quota=quota.snapshot()))
                env=dict(os.environ,CUDA_VISIBLE_DEVICES='',JAX_PLATFORMS='cpu')
                cmd=[sys.executable,'-B',str(Path(__file__).resolve()),'--alns',str(request),'--out',str(folder)]
                completed=subprocess.run(cmd,env=env,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,timeout=74)
                (folder/(cell['id']+'_child.log')).write_bytes(completed.stdout)
                if completed.returncode:raise RuntimeError('ALNS child failed '+cell['id'])
                result=read(folder/'cells'/(cell['id']+'.json'));child=result.pop('child_usage')
                quota.core+=child['core_strict'];quota.post_requests+=child['post_closing_strict'];quota.independent+=child['independent'];quota.check_total()
            else:result=solve_neural(cell,GLOBAL_PREDICTOR,models[cell['case']],quota,folder)
        results.append(result);progress('cell_complete',id=cell['id'],U=result['final']['net_benefit_U'])
    for case in CASES:
        for seed in ((4200,4201) if confirmation else (4100,4101)):
            pairs=[r for r in results if r['case']==case and r['seed']==seed]
            if any(r['history'][0]['routes']!=pairs[0]['history'][0]['routes'] for r in pairs):raise ValueError('initial solution differs')
    states=[dict(case=r['case'],routes=e['routes'],score=e['score']) for r in results for e in r['history']]
    states += [dict(case=r['case'],routes=r['routes'],score=r['final']) for r in results]
    with protection(3600-ledger['post_seconds'],deadline):
        start=time.perf_counter();proof=audit_states(states,quota,folder,'independent_verification');ledger['post_seconds']+=time.perf_counter()-start
    arms=('B','C','ALNS') if confirmation else ('B','Q','C','ALNS')
    keys=('net_benefit_U','quality_loss_value_U','distance_km','refrigeration_cost_U','used_vehicles')
    per={c:{a:{k:float(np.mean([r['final'][k] for r in results if r['case']==c and r['arm']==a])) for k in keys} for a in arms} for c in CASES}
    diff={c:per[c]['C']['net_benefit_U']-per[c]['B']['net_benefit_U'] for c in CASES}
    mean=float(np.mean(list(diff.values())));gates=dict(complete=len(results)==len(cells),audit=proof['status']=='PASS_REQUIRED_STATES',mean_C_B_ge25=mean>=25,
        three_positive=sum(x>0 for x in diff.values())>=3,worst_ge_minus25=min(diff.values())>=-25)
    if not confirmation:gates['C_Q_positive']=np.mean([per[c]['C']['net_benefit_U']-per[c]['Q']['net_benefit_U'] for c in CASES])>0
    report=dict(status='COMPLETE',passed=all(gates.values()),gates={k:bool(v) for k,v in gates.items()},per_case=per,C_B=diff,mean_C_B=mean,
        mean_C_ALNS=float(np.mean([per[c]['C']['net_benefit_U']-per[c]['ALNS']['net_benefit_U'] for c in CASES])),audit=proof)
    save(folder/'summary.json',report);return report

GLOBAL_PREDICTOR=None
def run(plan,out):
    global GLOBAL_PREDICTOR
    from experiment_scope import Scope,restricted_scope
    begin=time.perf_counter();deadline=begin+max(0,(dt.datetime.fromisoformat(plan['deadline_utc'])-dt.datetime.now(dt.timezone.utc)).total_seconds())
    ledger=dict(fits=0,gradient_updates=0,new_label_rebuilds=0,search_units=0,maskco_forwards=0,
        fit_seconds=0.,label_seconds=0.,post_seconds=0.,load_seconds=0.,resource_wait_seconds=0.)
    quota=Quota(ledger);telemetry=None;stage='admission';gpu_start=None;capacity=CapacityGuard(out,deadline)
    def capacity_failure(*_):raise RuntimeError(capacity.failure or 'capacity protection')
    signal.signal(signal.SIGUSR1,capacity_failure);capacity.thread.start()
    def progress(phase,**data):
        row=dict(phase=phase,elapsed_s=time.perf_counter()-begin,utc=dt.datetime.now(dt.timezone.utc).isoformat(),ledger=ledger.copy(),quota=quota.snapshot(),**data)
        jsonl(out/'progress.jsonl',row);print(json.dumps(row),flush=True)
    try:
        with protection(deadline-begin,deadline):
            wait=time.perf_counter()
            while True:
                resource=resource_probe(plan['runtime']['cpu'],plan['runtime']['gpu_index'],out)
                jsonl(out/'admission_attempts.jsonl',resource)
                if resource_admitted(resource) and resource['gpu_uuid']==plan['runtime']['gpu_uuid']:break
                if time.perf_counter()-wait>=1800:raise RuntimeError('WAITING_RESOURCE_LIMIT')
                time.sleep(min(60,1800-(time.perf_counter()-wait)))
            ledger['resource_wait_seconds']=time.perf_counter()-wait
            telemetry=Telemetry(plan['runtime']['cpu'],plan['runtime']['gpu_index'],out);telemetry.thread.start()
            with restricted_scope(Scope.from_dict(read(Path(plan['workspace'])/'scope.json'))):
                raw=read(Path(plan['workspace'])/'archive_groups.json');inventory=read(Path(plan['workspace'])/'inherited_split_inventory.json')
                for v in ('V1','V2'):
                    telemetry.check();stage=v+'_features';progress(stage)
                    if v=='V2':
                        if GLOBAL_PREDICTOR is None:
                            stage='load';start=time.perf_counter();gpu_start=start;capacity.gpu_start=start
                            with protection(1800-ledger['load_seconds'],deadline):
                                import jax
                                from profit_neural import CompiledPredictor,predict
                                from profit_core import ProfitTask,partial_batch
                                jax.config.update('jax_default_matmul_precision','highest')
                                loadfolder=out/'frozen';loadfolder.mkdir();model,digest=load_frozen(plan,loadfolder);GLOBAL_PREDICTOR=CompiledPredictor(model)
                                warm=plan['warmup_context'];task=ProfitTask(warm['case'],fold=0,role='train');meter=Meter()
                                with ExitStack() as stack:
                                    instrument(task,quota,meter,stack);batch,_=partial_batch(task,warm['before_routes'],warm['removed'],'maskco_base');quota.forward();predict(GLOBAL_PREDICTOR,batch)
                            ledger['load_seconds']+=time.perf_counter()-start
                            save(out/'neural_loading.json',dict(seconds=ledger['load_seconds'],warmup_forwards=1,digest=digest,backend=jax.default_backend()))
                        stage='V2_labels';raw=raw+collect_labels(raw,read(Path(plan['workspace'])/'v2_locked_sources.json'),GLOBAL_PREDICTOR,quota,out,ledger,deadline,progress)
                    featurefolder=out/(v+'_features');featurefolder.mkdir();groups=prepare_groups(raw,quota,featurefolder)
                    stage=v+'_fits';report,models=offline(groups,inventory,v,out,ledger,progress,deadline)
                    if not report['passed']:progress('version_complete',version=v,decision='OFFLINE_GATE_FAIL',offline=report);continue
                    if GLOBAL_PREDICTOR is None:
                        # Same fixed loading/warmup path is entered for an offline V1 pass.
                        start=time.perf_counter();gpu_start=start;capacity.gpu_start=start
                        with protection(1800-ledger['load_seconds'],deadline):
                            import jax
                            from profit_neural import CompiledPredictor,predict
                            from profit_core import ProfitTask,partial_batch
                            jax.config.update('jax_default_matmul_precision','highest');loadfolder=out/'frozen';loadfolder.mkdir()
                            model,digest=load_frozen(plan,loadfolder);GLOBAL_PREDICTOR=CompiledPredictor(model)
                            warm=plan['warmup_context'];task=ProfitTask(warm['case'],fold=0,role='train');meter=Meter()
                            with ExitStack() as stack:
                                instrument(task,quota,meter,stack);batch,_=partial_batch(task,warm['before_routes'],warm['removed'],'maskco_base');quota.forward();predict(GLOBAL_PREDICTOR,batch)
                        ledger['load_seconds']+=time.perf_counter()-start
                        save(out/'neural_loading.json',dict(seconds=ledger['load_seconds'],warmup_forwards=1,digest=digest,backend=jax.default_backend()))
                    stage=v+'_development';development=online(models,v,plan,quota,out,ledger,deadline,progress)
                    progress('version_complete',version=v,decision='LOCK_FOR_CONFIRMATION' if development['passed'] else 'ONLINE_GATE_FAIL',development=development)
                    if development['passed']:
                        save(out/'locked_version.json',dict(version=v,model_files=sorted(p.relative_to(out).as_posix() for p in (out/v/'models').glob('*.npz')),selection='first passing version'))
                        stage='confirmation';confirmation=online(models,v,plan,quota,out,ledger,deadline,progress,True)
                        decision='CONFIRMED_TRAIN_PANEL_CANDIDATE' if confirmation['passed'] else 'STOP_CONFIRMATION_RULE';break
                    if gpu_start is not None and time.perf_counter()-gpu_start>14400:raise TimeoutError('GPU cumulative allocation protection')
                else:decision='STOP_CONTEXTUAL_REMOVAL_TWO_VERSION_RULE'
                if GLOBAL_PREDICTOR is not None:
                    from profit_neural import parameter_digest
                    if parameter_digest(model)!=digest:raise ValueError('frozen MASKCO changed')
                telemetry.close();telemetry=None
                ledger['worker_wall_seconds']=time.perf_counter()-begin;ledger['gpu_allocation_seconds']=None if gpu_start is None else time.perf_counter()-gpu_start
                save(out/'completion.json',dict(status='COMPLETE',decision=decision,ledger=ledger,quota=quota.snapshot(),base_budget=[16,5,4,4],validation_added=0))
                progress('complete',decision=decision)
    except BaseException as exc:
        (out/'failure.log').write_text(traceback.format_exc(),encoding='utf-8')
        save(out/'completion.json',dict(status='NOT_COMPLETE',phase=stage,error=type(exc).__name__+': '+str(exc),ledger=ledger,quota=quota.snapshot(),elapsed_s=time.perf_counter()-begin))
        raise
    finally:
        capacity.close()
        if telemetry is not None:telemetry.close()

def main():
    parser=argparse.ArgumentParser();parser.add_argument('--plan',type=Path);parser.add_argument('--out',type=Path,required=True);parser.add_argument('--alns',type=Path)
    args=parser.parse_args()
    if args.alns:
        request=read(args.alns);quota=Quota({});args.out.mkdir(exist_ok=True)
        result=solve_classical(request['cell'],quota,args.out)
        # The ordinary cell is preserved; the parent reads a separate completed envelope.
        path=args.out/'cells'/(request['cell']['id']+'.json');result['child_usage']=quota.snapshot();path.write_text(json.dumps(result),encoding='utf-8');return
    plan=read(args.plan);bind_cpu(plan['runtime']['cpu']);args.out.mkdir(exist_ok=False,parents=True);run(plan,args.out)

if __name__=='__main__':main()
