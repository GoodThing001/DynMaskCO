"""Observable route context and a compact utility for directed customer relocations."""

from dataclasses import dataclass
from math import fsum

import numpy as np


def parent_context(task, routes):
    """Compute a customer's six normalized features on its current route."""
    rows = task.ins["nodes"]
    capacity = task.model.c["routing"]["capacity_kg"]
    horizon = rows[0][5] - rows[0][4]
    allowed_quality_loss = 1.0 - task.model.minimum
    features = np.zeros((len(rows), 6), dtype=np.float64)
    for route in routes:
        route = tuple(route)
        score = task.route(route)
        if not score.feasible:
            raise ValueError("Node context requires feasible current routes")
        load = fsum(rows[customer][3] for customer in route) / capacity
        later_wait = later_mass = 0.0
        for customer, stop in reversed(tuple(zip(route, score.stops))):
            features[customer] = (
                (stop["completion"] - score.departure) / task.model.max_age,
                (stop["quality"] - task.model.minimum) / allowed_quality_loss,
                (rows[customer][5] - stop["start"]) / horizon,
                load, later_mass / capacity, later_wait / horizon,
            )
            later_mass += rows[customer][3]
            later_wait += stop["wait"]
    return features


def incident_vertices(base, moves):
    """Return previous, moved, next, insertion predecessor, insertion successor."""
    successor = {a: b for a, b in zip((0, *base), (*base, 0))}
    predecessor = {b: a for a, b in successor.items()}
    return np.asarray(
        [(predecessor[moved], moved, successor[moved], after, successor[after])
         for moved, after in moves],
        dtype=np.intp,
    ).reshape(-1, 5)


def move_node_context(task, routes, base, moves):
    """Build model context directly from the online search's original move descriptors."""
    return parent_context(task, routes)[incident_vertices(base, moves)]


def input_features(delta, nodes, encoder, encoder_bias, mode):
    if mode == "delta":
        return delta, None
    if mode == "flat":
        return np.concatenate((delta, nodes.reshape(len(delta), 30)), axis=1), None
    encoded = np.tanh(nodes @ encoder + encoder_bias)
    return np.concatenate((delta, encoded.reshape(len(delta), 40)), axis=1), encoded


@dataclass(frozen=True)
class RouteUtility:
    mode: str
    delta_mean: np.ndarray
    delta_scale: np.ndarray
    node_mean: np.ndarray
    node_scale: np.ndarray
    hidden_weights: np.ndarray
    hidden_bias: np.ndarray
    output_weights: np.ndarray
    encoder: np.ndarray
    encoder_bias: np.ndarray

    def predict(self, delta, node_context):
        """Return higher-is-better scores for aligned Nx12 and Nx5x6 inputs."""
        delta = (np.asarray(delta, dtype=np.float64) - self.delta_mean) / self.delta_scale
        nodes = (np.asarray(node_context, dtype=np.float64) - self.node_mean) / self.node_scale
        X, _ = input_features(delta, nodes, self.encoder, self.encoder_bias, self.mode)
        return np.tanh(X @ self.hidden_weights + self.hidden_bias) @ self.output_weights

    def save(self, path):
        np.savez(path, **vars(self))

    @classmethod
    def load(cls, path):
        with np.load(path, allow_pickle=False) as saved:
            values = {key: saved[key] for key in saved}
        values["mode"] = str(values["mode"].item())
        return cls(**values)
