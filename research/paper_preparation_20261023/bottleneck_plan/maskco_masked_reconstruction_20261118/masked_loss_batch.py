"""Reweight the two parts of the archived MASKCO customer-row training objective."""
import numpy as np


def balance_reconstruction_targets(batch):
    """For mask-20 training, assign half of the positive target mass to hidden edges."""
    targets = batch["targets"]
    row_weights = batch["row_weights"]
    visible = batch["adjacency"] > 0
    mass = targets * row_weights[..., None]
    visible_mass = np.sum(mass * visible, axis=(-2, -1), keepdims=True)
    hidden_mass = np.sum(mass * ~visible, axis=(-2, -1), keepdims=True)
    if np.any(visible_mass <= 0) or np.any(hidden_mass <= 0):
        raise ValueError("The paired loss requires both visible and hidden teacher edges")

    half = (visible_mass + hidden_mass) / 2
    scaled = targets * np.where(visible, half / visible_mass, half / hidden_mass)
    # The existing Trainer takes a row-normalised target and a separate row weight.
    row_total = scaled.sum(axis=-1)
    normalized = np.divide(scaled, row_total[..., None], out=targets.copy(),
                           where=row_total[..., None] > 0)
    return dict(batch, targets=normalized, row_weights=row_weights * row_total)
