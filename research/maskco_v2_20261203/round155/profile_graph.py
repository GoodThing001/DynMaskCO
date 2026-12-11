"""Measure build, matching, and strict pricing on archived graph parents."""

from argparse import ArgumentParser
from collections import defaultdict
from contextlib import ExitStack
from pathlib import Path
from statistics import median
import sys
from time import perf_counter
from unittest.mock import patch


def inputs(previous, size=500):
    import json

    for path in sorted((previous / 'formal01/blocks').glob('*.json')):
        block = json.loads(path.read_text(encoding='utf-8'))
        if block['N'] == size:
            mid = block['arms']['economic_first']['midpoint']
            def fleet(event):
                return dict(event, routes=tuple(map(tuple, event['routes'])))
            yield dict(case=block['case'], key=block['key'], seed=block['seed'],
                       source=block['source'], N=size,
                       opening=fleet(mid['parent']), graph_parent=fleet(mid['graph_parent']))


def install(bundle):
    research = bundle / 'research/maskco_v2_20261203'
    sys.path[:0] = [str(research / name) for name in ('round154', 'round153', 'round142')]
    sys.path.insert(0, str(bundle / 'C-VRP_Cold-chainVehicleRoutingProblem/scripts/static_profit'))


def measure(previous, output):
    import hierarchical_matching
    import midpoint
    import reuse_hierarchy as reuse
    from native_size import ProjectionTask
    from scale import core, panel
    import v2_arms as base

    records = []
    solve = base.load_split()
    cases = panel()
    for item in inputs(previous):
        task = ProjectionTask(cases[item['case']])
        parent = item['graph_parent']
        indexed = base.core.JitOptions(task)
        raw_exact = base.exact_for(solve, task, indexed)
        core.within(task.evaluate(parent['routes'], audit=True)['net_benefit_U'], parent['U'],
                    'Archived graph parent score differs')
        elapsed = defaultdict(float)

        def timed(name, fn):
            def wrapper(*args, **kwargs):
                started = perf_counter()
                try:
                    return fn(*args, **kwargs)
                finally:
                    elapsed[name] += perf_counter() - started
            return wrapper

        with base.core.operation_scope(task):
            if not records:
                midpoint.graph_candidate(task, parent, raw_exact, perf_counter(), float('inf'))
            task.route.cache_clear()
            with ExitStack() as stack:
                for module in (reuse, hierarchical_matching):
                    stack.enter_context(patch.object(module, 'matching_pairs',
                                                     timed('match', module.matching_pairs)))
                for name in ('fused_edges', 'price_changed_edges', 'exact_terms'):
                    stack.enter_context(patch.object(reuse, name, timed(name, getattr(reuse, name))))
                start = perf_counter()
                result = midpoint.graph_candidate(task, parent, timed('strict', raw_exact), start, float('inf'))
                total = perf_counter() - start
        measured = dict(elapsed)
        measured['build'] = total - measured['match'] - measured['strict']
        records.append(dict(item, routes=len(parent['routes']), total_s=total, stage_s=measured,
                            strict_gain_U=result['U']-parent['U'], candidate=result))
        print(item['key'], round(total, 4), measured, flush=True)
    medians = dict(total=median(r['total_s'] for r in records),
                   **{k: median(r['stage_s'][k] for r in records) for k in records[0]['stage_s']})
    core.write(output, dict(status='PASS', blocks=len(records), median_s=medians, records=records))
    print(medians, flush=True)


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument('--previous', type=Path, required=True)
    parser.add_argument('--bundle', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    install(args.bundle)
    import v2_arms
    measure(args.previous, args.output)


if __name__ == '__main__':
    main()
