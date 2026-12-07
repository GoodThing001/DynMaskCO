"""Compare one and two levels of matching within the same paid strict suffix."""

import argparse
from functools import partial
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / p) for p in ('round125', 'round116')]
from hierarchical_matching import compose, cyclic_family, pack, price
from paid_seams import endpoint, run

MODES = ('one_level', 'cyclic_second')


def construct(task, routes, mode):
    args = pack(task, routes)
    base = float(args[-1].sum())
    families = tuple(cyclic_family(r) for r in routes)
    blocks, values, _ = compose(families, price(args, families, 'economic_screen'), args[-1])
    count = sum(map(len, families))
    if mode == 'cyclic_second':
        args = (*args[:-1], values)
        families = tuple(cyclic_family(r) for r in blocks)
        blocks, values, _ = compose(families, price(args, families, 'economic_screen'), values)
        count += sum(map(len, families))
    return tuple(c for block in blocks for c in block), float(values.sum()) - base, count


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--cpu', type=int, default=7)
    parser.add_argument('--smoke', action='store_true')
    args = parser.parse_args()
    run(args.output, args.cpu, args.smoke, partial(endpoint, construct=construct), MODES)
