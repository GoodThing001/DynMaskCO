"""Admit all eligible original orders on each of the ten exposed delivery days."""

import argparse
from pathlib import Path
import sys
from time import perf_counter

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'round70'))
from freight200 import core, create, development_entries, new_exact, operation_scope

EPS = 1e-6


def admit(case, entry, panel):
    n = int(entry['eligible_requests'])
    task, _ = create(case,n)
    prefix = core.read(panel/f"{case.removesuffix('100')}200.json")
    identity = task.identity()
    if (identity['mother_geometry']!=prefix['identity']['mother_geometry']
            or identity['source_node_ids'][:201]!=prefix['identity']['source_node_ids']):
        raise ValueError('Established scale projections do not share the original nested request order')
    singleton_errors = {}
    for node in range(1,n+1):
        strict = task.route((node,))
        if not strict.feasible:
            singleton_errors[node]=strict.reason
    record = dict(case=case,N=n,country=entry['country'],identity=identity,singleton_errors=singleton_errors)
    if singleton_errors:
        return dict(record,status='INADMISSIBLE')
    with operation_scope(task):
        initial = task.initial()
        audit = task.evaluate(initial,audit=True)
        order = tuple(c for route in initial for c in route)
        split = new_exact()(task,order)
    if not audit['independently_audited'] or split['strict_U'] < audit['net_benefit_U']-EPS:
        raise ValueError('Full-order starting partition failed the original strict audit')
    return dict(record,status='ADMITTED',initial=initial,initial_U=audit['net_benefit_U'],
                initial_audit=audit,split_U=split['strict_U'],split_error_U=split['audit_error_U'])


def run(output,cpu):
    core.psutil.Process().cpu_affinity([cpu])
    t=perf_counter()
    output.mkdir(parents=True,exist_ok=False)
    panel=ROOT/'round70/admission01'
    rows=[]
    for case,entry in sorted(development_entries().items()):
        row=admit(case,entry,panel)
        core.write(output/f'{case}.json',row)
        rows.append(row)
        print(case,row['N'],row['status'],row.get('split_error_U'),flush=True)
    counts=[r['N'] for r in rows]
    result=dict(status='COMPLETE',admitted=sum(r['status']=='ADMITTED' for r in rows),
                mothers=len(rows),counts={r['case']:r['N'] for r in rows},min_N=min(counts),max_N=max(counts),
                singletons_tested=sum(counts),max_error_U=max(r.get('split_error_U',0.) for r in rows),
                confirmation_days_used=0,wall_s=perf_counter()-t,cpu=cpu)
    core.write(output/'summary.json',result)


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--output',type=Path,required=True)
    p.add_argument('--cpu',type=int,default=3)
    a=p.parse_args()
    run(a.output,a.cpu)
