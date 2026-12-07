"""Visible parent-route features on changed directed arcs of arbitrary orders."""

from dataclasses import dataclass

import numpy as np
from scipy.sparse import csr_matrix


@dataclass(frozen=True)
class Pool:
    delta: np.ndarray
    edge: np.ndarray
    inserted: csr_matrix
    removed: csr_matrix


def arcs(order):
    return set(zip((0, *order), (*order, 0)))


def edge_inputs(task, edge, known_nodes):
    if not len(edge):
        return np.empty((0, 16), dtype=np.float64)
    left, right = np.asarray(edge, dtype=np.intp).T
    distance = np.asarray(task.ins["distance"], dtype=np.float64)
    rows = np.asarray(task.ins["nodes"], dtype=np.float64)
    horizon = rows[0, 5] - rows[0, 4]
    max_age = task.model.max_age
    speed = task.c["routing"]["speed_km_per_min"]
    travel = distance[left, right] / speed
    depot_time = distance[0] / speed
    earliest_left = np.maximum(rows[0, 4] + depot_time[left], rows[left, 4])
    earliest_right = np.maximum(earliest_left + rows[left, 6] + travel, rows[right, 4])
    window_slack = (rows[right, 5] - earliest_right) / horizon
    detour_age = np.maximum(0.0, depot_time[left] + rows[left, 6] + travel - depot_time[right])
    return np.column_stack((known_nodes[left], known_nodes[right], travel / max_age, travel / horizon,
                            window_slack, detour_age / max_age))


def incidence(edits, index):
    cols, weights, ptr = [], [], [0]
    for row in edits:
        if row:
            positions = sorted(index[e] for e in row)
            cols.extend(positions)
            weights.extend([1.0 / np.sqrt(len(row))] * len(row))
        ptr.append(len(cols))
    return csr_matrix((weights, cols, ptr), shape=(len(edits), len(index)), dtype=np.float64)


def build_pool(task, base, orders, known_nodes, delta):
    """Represent each changed arc once for both signed aggregates of the pool."""
    original = arcs(tuple(map(int, base)))
    inserted, removed, unique = [], [], set()
    for order in orders:
        current = arcs(tuple(map(int, order)))
        plus, minus = current - original, original - current
        inserted.append(plus)
        removed.append(minus)
        unique.update(plus)
        unique.update(minus)
    edges = sorted(unique)
    index = {edge: i for i, edge in enumerate(edges)}
    values = edge_inputs(task, edges, known_nodes)
    X = np.asarray(delta, dtype=np.float64)
    if len(X) != len(inserted) or X.shape[1] != 12 or not np.isfinite(X).all() or not np.isfinite(values).all():
        raise ValueError("Invalid raw deltas or visible directed edge features")
    return Pool(X, values, incidence(inserted, index), incidence(removed, index))


def score_features(delta, edge, inserted, removed, encoder, encoder_bias, mode):
    if mode == "delta":
        return delta, None
    encoded = np.tanh(edge @ encoder + encoder_bias)
    return np.concatenate((delta, inserted @ encoded, removed @ encoded), axis=1), encoded


@dataclass(frozen=True)
class EdgeUtility:
    mode: str
    mean: np.ndarray
    scale: np.ndarray
    weights: np.ndarray
    bias: np.ndarray
    output: np.ndarray
    encoder: np.ndarray
    encoder_bias: np.ndarray

    def predict(self, pool):
        """Return higher-is-better scores on the prepared candidate pool."""
        D = (pool.delta - self.mean) / self.scale
        X, _ = score_features(D, pool.edge, pool.inserted, pool.removed, self.encoder, self.encoder_bias, self.mode)
        return np.tanh(X @ self.weights + self.bias) @ self.output

    def save(self, path):
        np.savez(path, **vars(self))

    @classmethod
    def load(cls, path):
        with np.load(path, allow_pickle=False) as model:
            values = {name: model[name] for name in model.files}
        values["mode"] = str(values["mode"].item())
        return cls(**values)
