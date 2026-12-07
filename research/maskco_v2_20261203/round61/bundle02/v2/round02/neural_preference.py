"""Compact action utility for ranking within a fixed economic Split candidate pool."""

from dataclasses import dataclass

import numpy as np


@dataclass(frozen=True)
class PreferenceModel:
    """Score the action rows in the round01 replay design. Higher is better."""

    mean: np.ndarray
    scale: np.ndarray
    hidden_weights: np.ndarray
    hidden_bias: np.ndarray
    output_weights: np.ndarray

    def predict(self, X):
        standardized = (np.asarray(X, dtype=np.float64) - self.mean) / self.scale
        return np.tanh(standardized @ self.hidden_weights + self.hidden_bias) @ self.output_weights

    def save(self, path):
        np.savez(
            path, mean=self.mean, scale=self.scale, hidden_weights=self.hidden_weights,
            hidden_bias=self.hidden_bias, output_weights=self.output_weights,
        )

    @classmethod
    def load(cls, path):
        with np.load(path, allow_pickle=False) as weights:
            return cls(**{name: weights[name] for name in weights.files})
