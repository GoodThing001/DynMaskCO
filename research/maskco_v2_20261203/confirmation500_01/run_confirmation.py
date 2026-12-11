"""Run the frozen three arms on independently admitted 500-customer mothers."""

from argparse import ArgumentParser
from pathlib import Path
from random import Random
import sys
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent/'round155'))
import run_fast
from native_size import ProjectionTask, stage

trial, core = run_fast.trial, run_fast.core
SEEDS = (73011, 73012)
STRATA = ('XLTW1000','XLTW2000')


class ConfirmTask(ProjectionTask):
    def __init__(self, row):
        super().__init__(row)
        if row['original']['role'] == 'independent_confirmation':
            self.role = 'independent_confirmation'


def confirmed_graph(connection, row):
    import compact_graph
    import native_size

    with patch.object(native_size, 'ProjectionTask', ConfirmTask):
        compact_graph.graph_worker(connection, row)


def panel():
    return {r['case']: r for r in core.read(HERE/'panel.json')}


def smoke_panel():
    return trial.scale.panel()


def tasks(cpus, smoke):
    blocks = []
    if smoke:
        archive = core.read(HERE.parent/'round155/parents.json')
        cases = [next(r for r in archive if r['source'] == source) for source in ('GH', 'XTW')]
        for i, row in enumerate(cases):
            blocks.append(dict(row, cpu=cpus[i % len(cpus)],
                               arm_order=Random(73013+i).sample(run_fast.REPLAY_ARMS, 2)))
        arms = run_fast.REPLAY_ARMS
    else:
        arms = trial.ARMS
        no = 0
        for seed in SEEDS:
            for case, row in panel().items():
                blocks.append(dict(case=case, source=row['source'], N=500, seed=seed, seconds=60,
                                   key=f'{case}_{seed}', cpu=cpus[no % len(cpus)],
                                   arm_order=Random(73013+no).sample(arms, 3)))
                no += 1
    return dict(blocks=blocks, cpus=cpus, smoke=smoke, arms=list(arms),
                panel='development_smoke' if smoke else 'frozen_independent_500')


def main():
    import native_size

    parser = ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--cpus', type=int, nargs='+')
    parser.add_argument('--worker', type=int)
    parser.add_argument('--audit', type=Path)
    parser.add_argument('--smoke', action='store_true')
    args = parser.parse_args()
    trial.SEEDS = SEEDS
    trial.scale.SIZES, trial.scale.SOURCES = (500,), STRATA
    run_fast.worker_override = confirmed_graph
    if args.worker is None and args.audit is None:
        if not args.smoke:
            stage(args.output.with_name(args.output.name+'_native'), (500,))
        core.__file__, core.tasks = sys.argv[0], tasks
        core.batch(args.output, args.cpus, args.smoke)
        return

    smoke = core.read(args.output/'plan.json')['smoke']
    with (patch.object(trial, 'panel', smoke_panel if smoke else panel),
          patch.object(trial, 'tasks', tasks), patch.object(run_fast, 'tasks', tasks),
          patch.object(native_size, 'ProjectionTask', ConfirmTask)):
        if args.worker is not None:
            run_fast.work(args.output, args.worker)
        elif smoke:
            run_fast.audit_replay(args.output, args.audit)
        else:
            trial.audit(args.output, args.audit)


if __name__ == '__main__':
    main()
