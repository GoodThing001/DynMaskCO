"""Fixed fold-0 validation baselines; the formal outer-test gate stays closed."""
from __future__ import annotations

import argparse
import importlib.metadata as md
import json
import math
import os
from pathlib import Path
import platform
import sys
import time


def dump(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False)+'\n', encoding='utf-8')


def enrich(task, routes, score):
    results = [task.route(tuple(r)) for r in routes]
    return dict(score, waiting_min=sum(s['wait'] for r in results for s in r.stops),
                vehicle_time_min=sum(r.returned-r.departure for r in results),
                nominal_value_U=task.model.price*sum(r[3] for r in task.ins['nodes']))


def pyvrp_011_solve(ins, seconds, seed):
    """Public 0.11.3 modelling API; preserve its native distance objective."""
    from pyvrp import Model
    from pyvrp.stop import MaxRuntime
    if md.version('pyvrp') != '0.11.3':
        raise ValueError('This compatibility adapter is pinned to PyVRP 0.11.3')
    scale=1000000
    model=Model();nodes=ins['nodes']
    locations=[model.add_depot(int(nodes[0][1]),int(nodes[0][2]),
               tw_early=round(nodes[0][4]*scale),tw_late=round(nodes[0][5]*scale))]
    for i,r in enumerate(nodes[1:],1):
        locations.append(model.add_client(int(r[1]),int(r[2]),delivery=int(r[3]),
            service_duration=round(r[6]*scale),tw_early=round(r[4]*scale),
            tw_late=round(r[5]*scale),required=True,name=str(i)))
    model.add_vehicle_type(num_available=100,capacity=20000,fixed_cost=0,
        tw_early=round(nodes[0][4]*scale),tw_late=round(nodes[0][5]*scale))
    for i in range(101):
        for j in range(101):
            model.add_edge(locations[i],locations[j],distance=round(ins['d'][i][j]*scale),
                           duration=math.ceil(ins['d'][i][j]*scale))
    result=model.solve(MaxRuntime(seconds),seed=seed,display=False,collect_stats=False)
    routes=[[int(i) for i in r.visits()] for r in result.best.routes()]
    return routes,dict(solver_feasible=result.best.is_feasible(),seed=seed,
                       iterations=result.num_iterations,package_version='0.11.3',
                       interface='public Model coordinate API; Route.visits global client indices',
                       integer_scale=scale,fixed_cost=0,quality_enforced=False)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--group', choices=['main', 'controls'], required=True)
    p.add_argument('--out', type=Path, required=True)
    p.add_argument('--seconds', type=float, default=60)
    p.add_argument('--methods', nargs='+', choices=['alns', 'vns', 'ortools', 'pyvrp'])
    args = p.parse_args()
    for name in ('OMP_NUM_THREADS', 'OPENBLAS_NUM_THREADS', 'MKL_NUM_THREADS'):
        os.environ[name] = '1'
    os.environ['JAX_PLATFORMS'] = 'cpu'
    from profit_core import ProfitTask, verify_research_freeze, fold_definition, EXTENSION_ROOT, digest
    from timed_search import classical_search, single_cpu_guard
    affinity = single_cpu_guard()
    freeze = verify_research_freeze()
    args.out.mkdir(parents=True, exist_ok=False)
    cases = fold_definition(0)['validation']
    assert cases == ['c205', 'c206', 'c207', 'c208']
    versions = {}
    for name in ('numpy', 'ortools', 'pyvrp'):
        try: versions[name] = md.version(name)
        except md.PackageNotFoundError: versions[name] = None
    identity = dict(fold=0, role='validation', cases=cases, seed=1000,
                    seconds=args.seconds, group=args.group, cpu_affinity=affinity,
                    cpu=platform.processor(), python=platform.python_version(), versions=versions,
                    scientific_freeze=freeze, formal_experiment=False, outer_test_cases_used=0,
                    configuration='fixed existing operators; no tuning sweep',
                    native_sources={f.name:digest(f) for f in Path(__file__).parent.glob('*.py')})
    dump(args.out/'identity.json', identity)
    if args.group == 'controls':
        sys.path.insert(0, str(EXTENSION_ROOT/'comparisons/static_coldchain/adapters'))
        from solomon_preliminary import ortools_solve, pyvrp_solve
        py_solver=pyvrp_011_solve if md.version('pyvrp')=='0.11.3' else pyvrp_solve
        solvers = [('ortools', ortools_solve), ('pyvrp', py_solver)]
    else:
        solvers = [('alns', None), ('vns', None)]
    if args.methods:
        allowed = {name for name, _ in solvers}
        if not set(args.methods) <= allowed:
            raise ValueError('method does not belong to the requested group')
        solvers = [(name, solver) for name, solver in solvers if name in args.methods]
    rows = []
    for case in cases:
        for method, solver in solvers:
            task = ProfitTask(case, fold=0, role='validation')
            row = dict(case=case, method=method, task=task.identity(), seed=1000,
                       formal_experiment=False, outer_test_cases_used=0)
            start = time.perf_counter()
            try:
                if args.group == 'main':
                    result = classical_search(task, method, seconds=args.seconds, iterations=1000000, seed=1000)
                    row.update(result)
                    if result['final'] is not None:
                        row['final'] = enrich(task, result['routes'], result['final'])
                    row['eligible_primary_result'] = bool(result['selected_incumbent_in_budget']) and not result['failure']
                    row['objective'] = 'maximize frozen full net benefit; all hard constraints'
                    row['timing_scope'] = 'validated incumbents by wall deadline; initializer, search and acceptance audit included'
                else:
                    # No hierarchical fleet coefficient or optional clients are added.
                    ins = dict(nodes=task.ins['nodes'], d=task.ins['distance'], vehicles=100,
                               capacity=20000, vehicle_scalar=0)
                    routes, meta = solver(ins, args.seconds, 1000)
                    row.update(routes=routes, solver=meta, solver_budget_s=args.seconds,
                               solver_and_build_elapsed_s=time.perf_counter()-start,
                               objective='minimize distance only; NOT full-objective comparator',
                               quality_enforced_inside_native_search=False, eligible_primary_result=False,
                               native_binary_identity='installed package version in identity.json; not a build of pinned source commit',
                               timing_scope='native optimizer limit; model build and independent final audit reported separately')
                    if not routes:
                        row.update(status='NO_NATIVE_SOLUTION', final=None)
                    else:
                        invalid = [dict(route=list(r), reason=task.route(tuple(r)).reason)
                                   for r in routes if not task.route(tuple(r)).feasible]
                        row['invalid_routes'] = invalid
                        try:
                            score = task.evaluate(routes, audit=True)
                            row.update(status='VALID_DISTANCE_CONTROL', final=enrich(task, routes, score))
                        except ValueError as e:
                            row.update(status='INVALID_FOR_FROZEN_PROBLEM', final=None, audit_error=str(e))
                row['total_elapsed_s'] = time.perf_counter()-start
            except Exception as e:
                row.update(status='FAILED', failure=type(e).__name__+': '+str(e), final=None,
                           eligible_primary_result=False, total_elapsed_s=time.perf_counter()-start)
            dump(args.out/(case+'_'+method+'.json'), row)
            rows.append(row)
            print(json.dumps(dict(case=case, method=method, status=row['status'], final=row['final'])), flush=True)
    dump(args.out/'results.json', dict(identity=identity, rows=rows,
         expected_runs=len(cases)*len(solvers), actual_runs=len(rows),
         scientific_freeze_after=verify_research_freeze()))


if __name__ == '__main__':
    main()
