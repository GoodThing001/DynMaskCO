"""Vectorized directional features for the frozen Split candidate rankers."""

from dataclasses import dataclass

import numpy as np


@dataclass
class _TaskFeatures:
    distance: np.ndarray
    ready: np.ndarray
    due: np.ndarray
    service: np.ndarray
    depot_time: np.ndarray
    own_slack: np.ndarray
    singleton_age: np.ndarray
    earliest: np.ndarray
    decay_value: np.ndarray
    speed: float
    max_age: float
    distance_price: float
    travel_price: float

    @classmethod
    def prepare(cls, task):
        nodes = np.asarray(task.ins["nodes"], dtype=np.float64)
        distance = np.asarray(task.ins["distance"], dtype=np.float64)
        model = task.model
        speed = model.c["routing"]["speed_km_per_min"]
        distance_price = model.c["money"]["distance_U_per_km"]
        _, _, _, mass, ready, due, service = nodes.T
        depot_time = distance[0] / speed
        return cls(distance, ready, due, service, depot_time, due - ready, depot_time + service,
                   np.maximum(ready[0] + depot_time, ready), (model.price * model.rate) * mass,
                   speed, model.max_age, distance_price, distance_price + model.cold / speed)

    def metrics(self, orders):
        left = orders[..., :-1]
        right = orders[..., 1:]
        link_distance = self.distance[left, right]
        link_time = link_distance / self.speed
        distance = (self.distance[0, orders[..., 0]] + self.distance[orders[..., -1], 0]
                    + link_distance.sum(axis=-1))

        pair_age = self.depot_time[left] + self.service[left] + link_time + self.service[right]
        exposure = self.decay_value[right] * np.maximum(0.0, pair_age - self.singleton_age[right])
        excess_triple_age = pair_age[..., :-1] - self.depot_time[left[..., 1:]] - self.service[left[..., 1:]]
        triple = self.decay_value[right[..., 1:]] * np.maximum(0.0, excess_triple_age)

        earliest_right = np.maximum(self.earliest[left] + self.service[left] + link_time, self.ready[right])
        slack = self.due[right] - earliest_right
        minimum_slack = np.minimum(self.own_slack[orders].min(axis=-1), slack.min(axis=-1, initial=np.inf))
        excess_age = pair_age - self.max_age
        return np.stack((
            distance, exposure.sum(axis=-1), triple.sum(axis=-1), exposure.max(axis=-1, initial=0.0),
            np.maximum(0.0, -slack).sum(axis=-1), minimum_slack,
            np.maximum(0.0, excess_age).sum(axis=-1), ((slack < 0.0) | (excess_age > 0.0)).sum(axis=-1),
            (exposure / (1.0 + np.maximum(0.0, slack))).sum(axis=-1),
        ), axis=-1)


class _BundleScorer:
    def __init__(self, prepared, base_order):
        self.prepared = prepared
        order = np.asarray(base_order, dtype=np.intp)
        self.base = prepared.metrics(order)
        # Each customer appears once in a giant tour or its selected bundle.
        self.base_successor = np.full(len(prepared.ready), -1, dtype=np.intp)
        self.base_successor[order[:-1]] = order[1:]

    def _score(self, orders):
        changes = self.prepared.metrics(orders) - self.base
        introduced = (self.base_successor[orders[..., :-1]] != orders[..., 1:]).sum(axis=-1)
        distance = self.prepared.distance_price * changes[..., 0]
        economy = self.prepared.travel_price * changes[..., 0] + changes[..., 1]
        features = np.concatenate((changes, introduced[..., None]), axis=-1)
        return distance, economy, features

    def __call__(self, order):
        distance, economy, features = self._score(np.asarray(order, dtype=np.intp))
        return float(distance), float(economy), tuple(features.tolist())

    def score_many(self, orders):
        """Apply the same definitions to equal-length orders from the same pool."""
        if len(orders) == 0:
            return []
        distances, economies, features = self._score(np.asarray(orders, dtype=np.intp))
        return [(distance, economy, tuple(row))
                for distance, economy, row in zip(distances.tolist(), economies.tolist(), features.tolist())]


def prepare_features(task, base_order):
    """Return a callable with the reference feature interface for one base order."""
    prepared = getattr(task, "_vector_feature_inputs", None)
    if prepared is None:
        prepared = task._vector_feature_inputs = _TaskFeatures.prepare(task)
    return _BundleScorer(prepared, base_order)
