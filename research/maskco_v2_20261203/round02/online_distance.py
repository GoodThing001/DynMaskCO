"""Run the distance control using the ordering already computed during proposals."""

import numpy as np

import online


def distance_ranking(model, task, base, candidates, arm):
    # The candidate pool contains the eight shortest orders first, sorted by
    # tour length, followed by a sample from the remaining longer orders.
    # Only the first four are evaluated, so no feature computation is needed.
    return np.arange(len(candidates))


if __name__ == "__main__":
    online.ARMS = ("distance",)
    online.ranked = distance_ranking
    online.main()
