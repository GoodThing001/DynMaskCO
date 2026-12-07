"""Archive screen separating gains from two-parent mixing and subsequent repair."""
from contextlib import ExitStack
import json
import math
from pathlib import Path
import sys
import time
import traceback

from kernel import EPS, save
import tail_kernel
from tail_kernel import Quota, polish
from two_parent_overlap import best_route_mix

ARMS = ('BEST_REPAIR', 'MIX_REPAIR')


def arm_run(task, cached, parents, scores, arm, quota):
    begin = time.perf_counter()
    deadline = begin+5
    before = quota.operations.copy()
    cached.cache_clear()
    index = int(scores[1] > scores[0])
    routes, value = parents[index], scores[index]
    components = []
    if arm == 'MIX_REPAIR':
        candidate, predicted, components = best_route_mix(*parents, lambda r: task.route(r).net_benefit)
        if predicted > value+EPS and time.perf_counter() < deadline-0.02:
            actual = task.evaluate(candidate, audit=True)['net_benefit_U']
            if not math.isclose(predicted, actual, rel_tol=0, abs_tol=EPS):
                raise ValueError('strict score differs from overlap cover')
            if time.perf_counter() <= deadline:
                routes, value = candidate, actual
    repaired = polish(task, routes, value, 'ORDERED', quota, cached, start=begin, deadline=deadline)
    return dict(arm=arm, initial_U=value, terminal_U=value+repaired['gain_U'], components=components,
                tail=repaired, counts=dict(quota.operations-before))


def main(workspace, out):
    start = time.perf_counter()
    tail_kernel.STRICT_LIMIT = 62_000_000
    quota = Quota()
    completed, active = 0, None
    try:
        plan = json.loads((workspace/'plan.json').read_text())
        sys.path.insert(0, str(Path(plan['frozen_root'])/'C-VRP_Cold-chainVehicleRoutingProblem/scripts/static_profit'))
        from action_calibration_search import Meter
        from experiment_scope import Scope, require_operation, restricted_scope
        from ofs_accounting import instrument
        from profit_core import ProfitTask

        scope = Scope.from_dict(json.loads((workspace/'scope.json').read_text()))
        with restricted_scope(scope), (out/'records.jsonl').open('x', encoding='utf8') as stream:
            require_operation('search')
            for row in plan['sources']:
                active = row['id']
                task = ProfitTask(row['case'], fold=0, role='train')
                identity = task.identity()
                if any(identity[k] != v for k,v in row['task'].items()):
                    raise ValueError('frozen source identity mismatch')
                parents = tuple(tuple(map(tuple, row[k]['routes'])) for k in ('first','second'))
                before = quota.operations.copy()
                with ExitStack() as stack:
                    cached = instrument(task, quota, Meter(), stack)
                    values = tuple(task.evaluate(r, audit=True)['net_benefit_U'] for r in parents)
                    if any(abs(v-row[k]['score']['net_benefit_U']) > EPS
                           for v,k in zip(values, ('first','second'), strict=True)):
                        raise ValueError('archived parent amount mismatch')
                    base_counts = dict(quota.operations-before)
                    order = ARMS if completed%2 == 0 else ARMS[::-1]
                    arms = [arm_run(task, cached, parents, values, name, quota) for name in order]
                stream.write(json.dumps(dict(id=active, case=row['case'], seed=row['seed'], geometry=row['geometry'],
                           c60=row['c60'], parents_U=values, results=arms, base_counts=base_counts,
                           cumulative=dict(quota.operations)), allow_nan=False)+'\n')
                stream.flush()
                completed += 1
        save(out/'completion.json', dict(status='COMPLETE', sources=completed, counts=dict(quota.operations),
                                           elapsed_s=time.perf_counter()-start))
    except BaseException:
        save(out/'failure.json', dict(status='NOT_COMPLETE', source=active, completed=completed,
                                       counts=dict(quota.operations), traceback=traceback.format_exc()))
        raise


if __name__ == '__main__':
    main(Path(sys.argv[1]), Path(sys.argv[2]))
