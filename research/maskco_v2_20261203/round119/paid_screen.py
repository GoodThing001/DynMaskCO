"""Run the full fixed-time cyclic comparison with certified economic screening."""

import argparse
from functools import partial
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / name) for name in ('round116', 'round118')]
from economic_screen import price
from paid_seams import MODES, endpoint, graph_order, run


def screened_price(args, families, _):
    return price(args, families, 'economic_screen')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--cpu', type=int, default=1)
    parser.add_argument('--smoke', action='store_true')
    a = parser.parse_args()
    timed = partial(endpoint, construct=partial(graph_order, pricer=screened_price))
    run(a.output, a.cpu, a.smoke, timed, MODES)
