"""Use batched physical features with the same frozen economic action models."""

import online
from incremental_split import split
from route_pool import pool
from vector_features import prepare_features

import numpy as np


def ranked(model, task, base, candidates, arm):
    if arm == "distance":
        return np.arange(len(candidates))
    scorer = prepare_features(task, base)
    scored = scorer.score_many(candidates)
    method = "learned_proxy" if arm == "learned_proxy" else "learned"
    matrix = np.asarray([online.design(dict(distance=d, economy=e, features=f), method)
                         for d, e, f in scored])
    if arm in ("neural", "neural_rank"):
        return np.argsort(-model.predict(matrix), kind="stable")
    delta = matrix[:, None, :] - matrix[None, :, :]
    probability = model.predict_proba(delta.reshape(-1, matrix.shape[-1]))[:, 1].reshape(len(matrix), len(matrix))
    preference = (probability + 1.0 - probability.T) / 2.0
    return np.argsort(-preference.sum(axis=1), kind="stable")


if __name__ == "__main__":
    online.pool = pool
    online.exact_split = split
    online.ranked = ranked
    online.main()
