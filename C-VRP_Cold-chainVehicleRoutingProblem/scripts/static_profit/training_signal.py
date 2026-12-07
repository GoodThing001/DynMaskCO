"""Read-only supervision diagnostics for the fixed base MASKCO checkpoint."""
import numpy as np
from profit_core import partial_batch

INPUTS = ('features', 'adjacency', 'timestep')
GROUPS = ('masked', 'visible_boundary', 'visible_internal')


def diagnostic_batch(task, routes, removed):
    batch, _ = partial_batch(task, routes, removed, 'maskco_base')
    inputs = {k: batch[k] for k in INPUTS}
    targets = batch['targets'][0]
    weights = batch['row_weights'][0]
    masked = np.zeros(len(targets), bool)
    masked[list(removed)] = True
    boundary = (~masked) & ((targets[:, masked] > 0).any(axis=1))
    boundary[0] = False
    internal = (~masked) & (~boundary)
    internal[0] = False
    groups = dict(masked=masked, visible_boundary=boundary, visible_internal=internal)
    assert all(not g[0] for g in groups.values())
    assert np.all(sum(g.astype(int) for g in groups.values())[1:] == 1)
    assert weights[0] == 0 and np.all(weights[1:] == 1)
    # Base inputs contain static problem features and retained visible edges only.
    assert np.all(inputs['features'][0, :, 11:] == 0)
    assert np.all(inputs['features'][0, list(removed), 10] == 0)
    assert np.all(inputs['adjacency'][0, masked, :] == 0)
    assert np.all(inputs['adjacency'][0, :, masked] == 0)
    return inputs, targets, weights, groups


def metrics(logits, targets, weights, groups):
    """Float64 CE decomposition; stable column-index ties for recall@2/@8."""
    logits = np.asarray(logits, dtype=np.float64)
    shifted = logits - logits.max(axis=1, keepdims=True)
    logp = shifted - np.log(np.exp(shifted).sum(axis=1, keepdims=True))
    ce = -(targets * logp).sum(axis=1)
    weighted = ce * weights
    denom = weights.sum()
    total = weighted.sum() / denom
    order = np.argsort(-logits, axis=1, kind='stable')
    positive = targets > 0
    degree = positive.sum(axis=1)
    recall = {k: np.take_along_axis(positive, order[:, :k], axis=1).sum(axis=1) / np.maximum(degree, 1)
              for k in (2, 8)}
    out = []
    for name, selected in groups.items():
        count = int(selected.sum())
        contribution = weighted[selected].sum() / denom
        out.append(dict(group=name, rows=count, ce_sum=float(ce[selected].sum()),
                        mean_ce=float(ce[selected].mean()) if count else None,
                        total_loss_contribution=float(contribution),
                        loss_share=float(contribution / total) if total else 0.,
                        recall_at2_sum=float(recall[2][selected].sum()),
                        recall_at8_sum=float(recall[8][selected].sum()),
                        recall_at2=float(recall[2][selected].mean()) if count else None,
                        recall_at8=float(recall[8][selected].mean()) if count else None))
    assert abs(sum(r['total_loss_contribution'] for r in out) - total) < 1e-10
    return dict(total_loss=float(total), groups=out, row_ce=ce.tolist())
