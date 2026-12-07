"""Qualify nested 200/500-customer projections from the five already exposed GH mothers."""

import argparse
from hashlib import sha256
import json
from pathlib import Path
import sys
from time import perf_counter

HERE = Path(__file__).resolve().parent
V2 = HERE.parent
sys.path[:0] = [str(V2 / p) for p in ('round70', 'data')]
from freight200 import core, load_size_adapter, new_exact, operation_scope
from exposed_external import ExposedExternalTask, SOURCE, exposed_cases

sys.path.insert(0, str(SOURCE.parent / 'maskco_heatmap_calibration_20261119'))
from prepare_holdouts import coordinates, gh

SIZES = (200,500)


def enrollment():
    mothers = {}
    for case, row in sorted(exposed_cases().items()):
        if row['dataset']=='GH-p100':
            mothers.setdefault(row['geometry'],case)
    if len(mothers)!=5:
        raise ValueError('Expected the five admitted GH mother geometries')
    return list(mothers.values())


def create(case, size):
    if case not in enrollment() or size not in SIZES:
        raise ValueError('Only the declared, already exposed GH geometry/size is admitted')
    entry = exposed_cases()[case]
    prefix = ExposedExternalTask(case)
    title = case.removeprefix('gh_').removesuffix('_p100').upper()
    path = SOURCE / 'source_external' / f'{title}.TXT'
    raw = path.read_bytes()
    capacity, original = gh(raw)
    if raw.decode('ascii').split()[0].upper()!=title or len(original)!=601 or [x[0] for x in original]!=list(range(601)):
        raise ValueError('The original GH600 identity or customer membership differs')
    mother = sha256(json.dumps(coordinates(original),separators=(',',':')).encode()).hexdigest()
    scale = 1440/original[0][5]
    nodes = [[i,r[1]*scale,r[2]*scale,r[3]*20000/capacity,r[4]*scale,r[5]*scale,r[6]*scale]
             for i,r in enumerate(original[:size+1])]
    if mother!=entry['geometry'] or nodes[:101]!=prefix.ins['nodes']:
        raise ValueError('Full mother geometry or nested original 100-customer projection differs')
    name = case.removesuffix('100')+str(size)

    def old(requested, *, fold, role):
        if requested!=name or fold!=0 or role not in ('external_test','exposed_development'):
            raise ValueError('Request is outside the enrolled GH development scope')
        return prefix

    sized, _ = load_size_adapter()(None, old, dict(case=name,N=size,nodes=nodes))
    task = sized(name,fold=0,role='exposed_development')
    task.ins.update(name=name,path=str(path),geometry_sha256=mother)
    task.identity = lambda: dict(case=name,source_case=case,N=size,role=task.role,source='GH',
         original_author_file=path.name,original_reference=entry['source_original_reference'],
         mother_geometry=mother,condition=task.condition)
    return task


def run(output,cpu):
    core.psutil.Process().cpu_affinity([cpu])
    output.mkdir(parents=True,exist_ok=False)
    t = perf_counter()
    rows = []
    for case in enrollment():
        for n in SIZES:
            task = create(case,n)
            failed = {}
            for node in range(1,n+1):
                route = task.route((node,))
                if not route.feasible:
                    failed[node] = route.reason
            row = dict(identity=task.identity(),failed_singletons=failed)
            if failed:
                row['status']='INADMISSIBLE'
            else:
                with operation_scope(task):
                    initial = task.initial()
                    independent = task.evaluate(initial,audit=True)
                    split = new_exact()(task, tuple(k for r in initial for k in r))
                if not independent['independently_audited'] or split['strict_U']+1e-6<independent['net_benefit_U']:
                    raise ValueError('Common initializer differs under strict original projection audit')
                row.update(status='ADMITTED',initial=initial,initial_audit=independent,
                           split_U=split['strict_U'],split_error_U=split['audit_error_U'])
            core.write(output/f'{task.ins["name"]}.json',row)
            rows.append(row)
    summary = dict(status='COMPLETE',cpu=cpu,mother_count=5,rows=rows,wall_s=perf_counter()-t,
                    admitted={n:sum(r['identity']['N']==n and r['status']=='ADMITTED' for r in rows) for n in SIZES})
    core.write(output/'summary.json',summary)
    print(summary['admitted'], [(r['identity']['case'],len(r['failed_singletons'])) for r in rows],flush=True)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output',type=Path,required=True)
    parser.add_argument('--cpu',type=int,default=1)
    args=parser.parse_args()
    run(args.output,args.cpu)
