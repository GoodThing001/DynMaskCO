"""Score single-customer relocations from the edges and triples they change."""

from pathlib import Path
import sys

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "round02"))
from vector_features import _TaskFeatures


_CHUNK = 4096
_FEATURE_COUNT = 12


class _EdgeFeatures:
    def __init__(self, task):
        data = getattr(task, "_vector_feature_inputs", None)
        if data is None:
            data = task._vector_feature_inputs = _TaskFeatures.prepare(task)
        self.data = data
        time = data.distance / data.speed
        pair_age = data.depot_time[:, None] + data.service[:, None] + time + data.service[None, :]
        slack = data.due[None, :] - np.maximum(
            data.earliest[:, None] + data.service[:, None] + time, data.ready[None, :]
        )
        age_excess = pair_age - data.max_age
        extra_age = np.maximum(0.0, pair_age - data.singleton_age[None, :])
        exposure = data.decay_value[None, :] * extra_age
        self.edge = np.stack((
            data.distance, exposure, np.maximum(0.0, -slack), np.maximum(0.0, age_excess),
            ((slack < 0.0) | (age_excess > 0.0)), exposure / (1.0 + np.maximum(0.0, slack)),
        ), axis=-1)
        self.edge[0, :, 1:] = self.edge[:, 0, 1:] = 0.0
        self.slack = slack
        self.slack[0, :] = self.slack[:, 0] = np.inf
        # The original triple feature subtracts the middle depot time and service separately.
        self.triple_prefix = np.maximum(0.0, pair_age - data.depot_time[None, :] - data.service[None, :])
        self.triple_prefix[0, :] = self.triple_prefix[:, 0] = 0.0


class _RelocationScorer:
    def __init__(self, features, base_order):
        self.features = features
        order = np.asarray(base_order, dtype=np.intp)
        vertices = np.concatenate(([0], order))
        size = len(features.data.ready)
        self.next = np.full(size, -1, dtype=np.intp)
        self.previous = np.full(size, -1, dtype=np.intp)
        successor = np.roll(vertices, -1)
        self.next[vertices] = successor
        self.previous[successor] = vertices
        peaks = features.edge[vertices, successor, 1]
        slacks = features.slack[vertices, successor]
        self.peak_origins = vertices[np.argsort(-peaks, kind="stable")[:4]]
        self.slack_origins = vertices[np.argsort(slacks, kind="stable")[:4]]
        self.original_peak = peaks.max(initial=0.0)
        self.node_slack = features.data.own_slack[order].min()
        self.original_slack = min(self.node_slack, slacks.min(initial=np.inf))

    def _score(self, moves):
        moved, target = moves.T
        prior_moved = self.previous[moved]
        # Remove p→u, u→v, t→w; insert p→v, u→w, t→u.
        origins = np.column_stack((prior_moved, moved, target))
        old_ends = self.next[origins]
        new_ends = old_ends[:, (1, 2, 0)].copy()
        old_edges = self.features.edge[origins, old_ends]
        new_edges = self.features.edge[origins, new_ends]
        distance, exposure, late, age, incompatible, weighted = (new_edges - old_edges).sum(axis=1).T

        centers = np.sort(np.column_stack((origins, old_ends)), axis=1)
        distinct = np.ones_like(centers, dtype=bool)
        distinct[:, 1:] = centers[:, 1:] != centers[:, :-1]
        old_left, old_right = self.previous[centers], self.next[centers]
        new_left, new_right = old_left.copy(), old_right.copy()
        for slot in range(origins.shape[1]):
            np.copyto(new_left, origins[:, slot, None], where=centers == new_ends[:, slot, None])
            np.copyto(new_right, new_ends[:, slot, None], where=centers == origins[:, slot, None])
        prefix = self.features.triple_prefix
        value = self.features.data.decay_value
        old_triples = prefix[old_left, centers] * value[old_right]
        new_triples = prefix[new_left, centers] * value[new_right]
        triple = np.where(distinct, new_triples - old_triples, 0.0).sum(axis=1)

        peak_removed = (self.peak_origins[None, :, None] == origins[:, None, :]).any(axis=2)
        old_peaks = self.features.edge[self.peak_origins, self.next[self.peak_origins], 1]
        other_peak = np.where(peak_removed, 0.0, old_peaks).max(axis=1)
        peak = np.maximum(other_peak, new_edges[..., 1].max(axis=1)) - self.original_peak

        slack_removed = (self.slack_origins[None, :, None] == origins[:, None, :]).any(axis=2)
        old_slacks = self.features.slack[self.slack_origins, self.next[self.slack_origins]]
        other_slack = np.where(slack_removed, np.inf, old_slacks).min(axis=1)
        new_slack = np.minimum(other_slack, self.features.slack[origins, new_ends].min(axis=1))
        slack = np.minimum(self.node_slack, new_slack) - self.original_slack
        introduced = ((origins != 0) & (new_ends != 0) & (new_ends != old_ends)).sum(axis=1)

        data = self.features.data
        return np.column_stack((
            data.distance_price * distance, data.travel_price * distance + exposure,
            distance, exposure, triple, peak, late, slack, age, incompatible, weighted, introduced,
        ))

    def score_moves(self, moves):
        """Return design rows for moves (customer, after_customer), with depot start 0."""
        matrix = np.asarray(moves, dtype=np.intp)
        if not matrix.size:
            return np.empty((0, _FEATURE_COUNT), dtype=np.float64)
        if matrix.ndim != 2 or matrix.shape[1] != 2:
            raise ValueError("Expected one (customer, after_customer) row per move")
        moved, target = matrix.T
        if (np.any(moved <= 0) or np.any(target < 0) or np.any(matrix >= len(self.next))
                or np.any(self.next[matrix] < 0) or np.any(moved == target)
                or np.any(self.previous[moved] == target)):
            raise ValueError("Relocation must move a known customer after a different vertex and change its position")
        output = np.empty((len(matrix), _FEATURE_COUNT), dtype=np.float64)
        for start in range(0, len(matrix), _CHUNK):
            stop = start + _CHUNK
            output[start:stop] = self._score(matrix[start:stop])
        return output


def prepare(task, base_order):
    """Prepare task-local pair tables once and score an arbitrary pool of valid moves."""
    features = getattr(task, "_incremental_edge_features", None)
    if features is None:
        features = task._incremental_edge_features = _EdgeFeatures(task)
    return _RelocationScorer(features, base_order)
