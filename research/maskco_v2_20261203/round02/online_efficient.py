"""Use incremental economic Split and boundary-arc proposal generation."""

import numpy as np

import online
from incremental_split import split
from route_pool import pool


original_ranking = online.ranked


def ranked(model, task, base, candidates, arm):
    if arm == "distance":
        return np.arange(len(candidates))
    return original_ranking(model, task, base, candidates, arm)


if __name__ == "__main__":
    online.pool = pool
    online.exact_split = split
    online.ranked = ranked
    online.main()
