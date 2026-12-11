"""Check exact graph feasibility and live 150 ms return on archived parents."""

from argparse import ArgumentParser
from pathlib import Path
from statistics import median
from time import perf_counter

from profile_graph import inputs, install


def main():
    p = ArgumentParser(description=__doc__)
    p.add_argument('--previous', type=Path, required=True)
    p.add_argument('--bundle', type=Path, required=True)
    p.add_argument('--output', type=Path, required=True)
    p.add_argument('--compact', action='store_true')
    a = p.parse_args()
    install(a.bundle)
    import fast_graph
    import v2_arms as base
    from native_size import ProjectionTask
    from scale import core, panel

    if a.compact:
        from compact_graph import configure
        configure()

    split = base.load_split()
    cases = panel()
    records = []
    for row in inputs(a.previous):
        task = ProjectionTask(cases[row['case']])
        parent = row['graph_parent']
        indexed = base.core.JitOptions(task)
        exact = base.exact_for(split, task, indexed)
        with base.core.operation_scope(task):
            if not records:
                fast_graph.candidate(task, parent, exact, perf_counter(), float('inf'), indexed)
            task.route.cache_clear()
            started = perf_counter()
            candidate = fast_graph.candidate(task, parent, exact, started, started+.15, indexed)
            duration = perf_counter()-started
        if candidate is not None:
            strict = task.evaluate(candidate['routes'], audit=True)['net_benefit_U']
            core.within(strict, candidate['U'], 'Independent original-objective pricing differs')
        records.append(dict(key=row['key'], source=row['source'], parent_U=parent['U'],
                            elapsed_s=duration, timely=candidate is not None and duration <= .15,
                            gain_U=candidate['U']-parent['U'] if candidate else None, candidate=candidate))
        print(row['key'], round(duration, 4), records[-1]['gain_U'], flush=True)
    summary = dict(status='PASS', parents=len(records), median_s=median(r['elapsed_s'] for r in records),
                   max_s=max(r['elapsed_s'] for r in records), timely=sum(r['timely'] for r in records),
                   positive=sum(r['timely'] and r['gain_U']>core.EPS for r in records), records=records)
    core.write(a.output, summary)
    print({k:v for k,v in summary.items() if k!='records'}, flush=True)


if __name__ == '__main__':
    main()
