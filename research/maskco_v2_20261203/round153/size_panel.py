"""Export the original scale projections and their registered common starts."""

from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parent / name) for name in ('round79', 'round07', 'round142')]
from runner import fleet, write
from gh_sizes import create, enrollment, operation_scope
from jit_sized import ExposedP10, MOTHERS


def projections():
    panel = ExposedP10()
    for n in (200, 500):
        for source, cases in (('GH', enrollment()), ('XTW', MOTHERS)):
            for mother in cases:
                if source == 'GH':
                    task = create(mother, n)
                    with operation_scope(task):
                        initial = fleet(task.initial())
                    score = task.evaluate(initial, audit=True)
                else:
                    task, initial, score = panel.task(mother, n)
                case = f'{mother.removesuffix("_p100")}_p{n}'
                yield dict(case=case, mother=mother, source=source, N=n,
                           config=task.c, condition=task.condition, nodes=task.ins['nodes'],
                           original=task.identity(), initial_routes=initial,
                           initial_U=score['net_benefit_U']), task


if __name__ == '__main__':
    panel = [row for row, _ in projections()]
    write(HERE / 'panel.json', panel)
    print([(r['case'], len(r['initial_routes'])) for r in panel])
