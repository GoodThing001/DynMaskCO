"""Keep exact Split for every proposal and independently verify every potential winner."""

import argparse
from collections import defaultdict
import ctypes
from pathlib import Path
from statistics import fmean
import sys
from time import perf_counter

HERE=Path(__file__).resolve().parent
V2=HERE.parent
sys.path.insert(0,str(V2/'round92'))
from late_cycle_labels import bank, core, np
from switch_certificate import audit, cycles
from sized_split import F64, I32, I64, evaluate

EPS=1e-6
AUDIT_TOL=1e-6


class SplitEvaluator:
    def __init__(self, task):
        self.task=task
        self.library=ctypes.CDLL(str(V2/'round47/size01/sized_split.dll'))
        self.fn=self.library.split_order_sized
        self.fn.argtypes=[F64,F64,F64,I32,ctypes.c_int,ctypes.c_int,ctypes.c_int,I32,I64]
        self.fn.restype=ctypes.c_double
        self.args=None
        self.calls=self.audits=0

    def candidate(self, order, floor=None):
        if self.args is None:
            jit=core.JitOptions(self.task)
            self.args=(jit.nodes,jit.distances,jit.params)
        result=evaluate(self.fn,self.args,order,1)
        self.calls+=1
        if floor is not None and result['U']+AUDIT_TOL < floor+EPS:
            return None
        observed=self.task.evaluate(result['routes'],audit=True)
        self.audits+=1
        if not observed['independently_audited'] or abs(result['U']-observed['net_benefit_U'])>AUDIT_TOL:
            raise ValueError('Potential acceptance disagrees with the original strict audit')
        return observed['net_benefit_U'],result['routes']


def fixed_blocks(task, parent, orders, shortlist):
    task.route.cache_clear()
    exact=SplitEvaluator(task)
    started=perf_counter()
    chosen=[]
    for offset in range(0,len(orders),16):
        best=parent['U']
        selected=None
        for i in range(offset,min(len(orders),offset+16)):
            row=exact.candidate(orders[i],best if shortlist else None)
            if row is not None and row[0]>best+EPS:
                best, routes=row
                selected=(i,best,routes)
        chosen.append(selected)
    return dict(chosen=chosen,calls=exact.calls,audits=exact.audits,wall_s=perf_counter()-started)


def timed(task, parent, shortlist, seconds):
    task.route.cache_clear()
    exact=SplitEvaluator(task)
    start=perf_counter()
    return search(task,parent,shortlist,start,start+seconds,cycles,exact)


def search(task, parent, shortlist, start, deadline, frontier, exact):
    state=parent
    history=[]
    late=0
    while perf_counter()<deadline:
        candidates=frontier(task,tuple(map(tuple,state['routes'])),'tail_economic')
        while perf_counter()<deadline:
            best=None
            last=None
            for _ in range(16):
                last=next(candidates,None)
                if last is None or perf_counter()>=deadline:
                    break
                floor=state['U'] if best is None else best['U']
                row=exact.candidate(last,floor if shortlist else None)
                now=perf_counter()
                if now>deadline:
                    late+=1
                    break
                if row is not None and row[0]>floor+EPS:
                    best=dict(U=row[0],routes=row[1],global_elapsed_s=now-start)
            if best is not None:
                history.append(best)
                state=best
                break
            if last is None:
                return receipt(start,state,history,exact,late,parent)
    return receipt(start,state,history,exact,late,parent)


def receipt(start,state,history,exact,late,parent):
    return dict(wall_s=perf_counter()-start,gain_U=state['U']-parent['U'],history=history,
                best=state,calls=exact.calls,audits=exact.audits,late=late)


def calculate(output, labels, cpu, seconds):
    core.psutil.Process().cpu_affinity([cpu])
    if core.read(labels/'summary.json')['strict_audits']<3000:
        raise ValueError('Expected completed strict candidate label bank')
    output.mkdir(parents=True,exist_ok=False)
    started=perf_counter()
    rows=[]
    for k,(r,_) in enumerate(bank()):
        panel,case,parent=(r[n] for n in ('panel','case','base'))
        task,_,_=panel.task(case,500)
        key=f'{case}_{r["seed"]}'
        archived=core.read(labels/f'{key}.json')
        if archived['parent']['U']!=parent['U'] or tuple(map(tuple,archived['parent']['routes']))!=parent['routes']:
            raise ValueError('Strict fixed-count label source and timed state differ')
        orders=[tuple(a['order']) for a in archived['candidates']]
        with core.operation_scope(task):
            if k==0:
                t=perf_counter()
                next(cycles(task,parent['routes'],'tail_economic'),None)
                warm_s=perf_counter()-t
            variants=np.random.default_rng([72437,k]).permutation(2).tolist()
            checks={i:fixed_blocks(task,parent,orders,bool(i)) for i in variants}
            if checks[0]['chosen']!=checks[1]['chosen']:
                raise ValueError('A strict fixed-batch winner changed')
            current={i:timed(task,parent,bool(i),seconds) for i in reversed(variants)}
        verifier,_,_=panel.task(case,500)
        independent=audit(verifier,[parent])+sum(audit(verifier,[*a['history'],a['best']],seconds) for a in current.values())
        row=dict(case=case,seed=r['seed'],source=r['source'],fixed=checks,timed=current,proof_audits=independent)
        core.write(output/f'{key}.json',row)
        rows.append(row)
    fixed={}
    sums={}
    for i in (0,1):
        fixed[i]={m:sum(r['fixed'][i][m] for r in rows) for m in ('calls','audits','wall_s')}
        sums[i]={m:sum(r['timed'][i][m] for r in rows) for m in ('calls','audits','late','wall_s')}
    groups=defaultdict(list)
    for r in rows:
        groups[r['source'],r['case']].append(r['timed'][1]['gain_U']-r['timed'][0]['gain_U'])
    values={k:fmean(v) for k,v in groups.items()}
    saved=1-fixed[1]['audits']/fixed[0]['audits']
    report=dict(status='COMPLETE',gate=saved>=.3,seconds=seconds,parents=len(rows),strict_audits=sum(r['proof_audits'] for r in rows),
        fixed=fixed,timed=sums,fixed_audit_reduction=saved,timed_mean_difference_U=fmean(values.values()),
        by_mother={f'{s}/{c}':v for (s,c),v in values.items()},wall_s=perf_counter()-started,warm_s=warm_s,cpu=cpu)
    core.write(output/'summary.json',report)
    print(report,flush=True)


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--output',type=Path,required=True)
    p.add_argument('--labels',type=Path,default=V2/'round92/labels01')
    p.add_argument('--seconds',type=float,default=.8)
    p.add_argument('--cpu',type=int,default=1)
    a=p.parse_args()
    calculate(a.output,a.labels,a.cpu,a.seconds)
