"""Frozen-embedding Q/K readout and WM-source action supervision primitives."""
from collections import defaultdict

import jax
import jax.numpy as jnp
import numpy as np

from action_utility_calibration import partial_inputs, metrics


CASE_GROUP = {'r101': 'R', 'r201': 'R', 'rc101': 'RC', 'rc201': 'RC'}
ORDER_SEED = {'R': 61000, 'RC': 61001}
SHUFFLE_SEED = {'R': 62000, 'RC': 62001}
EPS_U = 1e-7


def identity_parameters(width=256):
    return {'query': {'kernel': jnp.eye(width, dtype=jnp.float32)},
            'key': {'kernel': jnp.eye(width, dtype=jnp.float32)}}


def frozen_embedding(features, adjacency, timestep, *, embed_once, final_norm):
    """One encode/decode call; the inherited final normalization is frozen too."""
    if features.shape[-1] != 16:
        raise ValueError('the unchanged 16-channel input is required')
    return jax.lax.stop_gradient(final_norm(embed_once(features, adjacency, timestep)))


def logits_from_cache(normalized_embeddings, parameters, *, logit_scale=16 / 256):
    """Use the base float32 readout scale and base diagonal masking convention."""
    if set(parameters) != {'query', 'key'}:
        raise ValueError('only independent query/key parameters belong to the head')
    z = jax.lax.stop_gradient(normalized_embeddings)
    query = z @ parameters['query']['kernel']
    key = z @ parameters['key']['kernel']
    logits = (query @ key.swapaxes(-1, -2)).astype(jnp.float32)
    logits = logits * logit_scale
    index = jnp.arange(logits.shape[-1])
    return logits.at[..., index, index].set(0.5 * jnp.finfo(logits.dtype).min)


def online_logits(features, adjacency, timestep, *, embed_once, final_norm, parameters,
                  logit_scale=16 / 256):
    z = frozen_embedding(features, adjacency, timestep, embed_once=embed_once, final_norm=final_norm)
    return logits_from_cache(z, parameters, logit_scale=logit_scale)


def wm_ce_targets(before_routes, token_count=101):
    """Undirected source-solution CE anchors, with the depot row excluded."""
    targets = np.zeros((token_count, token_count), dtype=np.float32)
    for route in before_routes:
        for a, b in zip((0,) + tuple(route), tuple(route) + (0,)):
            targets[a, b] += 1
            targets[b, a] += 1
    targets /= np.maximum(targets.sum(axis=-1, keepdims=True), 1)
    weights = np.ones(token_count, dtype=np.float32)
    weights[0] = 0
    return targets, weights


def label_split(contexts, train_group):
    """Split head labels by source geometry; do not split related windows."""
    if train_group not in ORDER_SEED:
        raise ValueError('head label group must be R or RC')
    train, heldout = [], []
    for context in contexts:
        if context.get('fold', 0) != 0 or context.get('role', 'train') != 'train':
            raise ValueError('only fold0/train archived contexts are allowed')
        group = CASE_GROUP[context['case']]
        (train if group == train_group else heldout).append(context)
    return train, heldout


def context_schedule(context_ids, train_group):
    ids = sorted(context_ids)
    if len(ids) != 8 or len(set(ids)) != 8:
        raise ValueError('exactly eight distinct training contexts are required')
    rng = np.random.default_rng(ORDER_SEED[train_group])
    return tuple(ids[int(i)] for _ in range(75) for i in rng.permutation(8))


def build_pair_targets(records, *, context_index, shuffle_group=None):
    """Prepare best-versus-lower feasible positions; no oracle or label filling."""
    grouped = defaultdict(list)
    context_ids = {row['context'] for row in records if 'context' in row}
    if len(context_ids) > 1:
        raise ValueError('one archived visible context per target batch')
    missing = 0
    for row in records:
        if row['kind'] != 'existing':
            continue
        feasible = row['feasible'] in (True, 'True')
        value = row.get('delta_U')
        if not feasible or value in (None, ''):
            missing += 1
            continue
        value = float(value)
        if not np.isfinite(value):
            raise ValueError('a feasible label must be finite')
        grouped[int(row['customer'])].append((int(row['route_id']), int(row['position']),
            int(row['a']), int(row['b']), value))
    winners, others, coefficients, metadata = [], [], [], []
    active_groups = 0
    for customer in sorted(grouped):
        rows = sorted(grouped[customer], key=lambda row: row[:2])
        labels = np.asarray([r[4] for r in rows], dtype=np.float64)
        if shuffle_group is not None:
            rng = np.random.default_rng(np.random.SeedSequence(
                [SHUFFLE_SEED[shuffle_group], int(context_index), customer]))
            labels = labels[rng.permutation(len(labels))]
        metadata.extend((customer, r[0], r[1], float(value)) for r, value in zip(rows, labels))
        best = min(range(len(rows)), key=lambda j: (-labels[j], rows[j][0], rows[j][1]))
        lower = [j for j in range(len(rows)) if labels[best] - labels[j] > EPS_U]
        if not lower:
            continue
        active_groups += 1
        weights = [min(float(labels[best] - labels[j]) / 10., 10.) for j in lower]
        normalizer = sum(weights)
        for j, weight in zip(lower, weights):
            winners.append((rows[best][2], customer, rows[best][3]))
            others.append((rows[j][2], customer, rows[j][3]))
            coefficients.append(weight / normalizer)
    coeff = np.asarray(coefficients, dtype=np.float32) / max(active_groups, 1)
    return dict(winner=np.asarray(winners, dtype=np.int32).reshape(-1, 3),
                other=np.asarray(others, dtype=np.int32).reshape(-1, 3), coefficient=coeff,
                active_groups=active_groups, excluded_existing_rows=missing,
                assigned_labels=tuple(metadata))


def action_loss(logits, pairs):
    heat = jax.nn.log_softmax(logits, axis=-1)
    # Each cached context contains one graph, matching the original batch size.
    if heat.ndim == 3:
        heat = heat[0]
    def priority(triplets):
        a, i, b = jnp.asarray(triplets).T
        return heat[a, i] + heat[i, b] - heat[a, b]
    margin = priority(pairs['winner']) - priority(pairs['other'])
    return jnp.sum(jnp.asarray(pairs['coefficient']) * jax.nn.softplus(-margin))


def head_loss(parameters, normalized_embeddings, ce_targets, row_weights, pairs, *, arm,
              logit_scale=16 / 256):
    if arm not in ('Q', 'T', 'S'):
        raise ValueError('only the three declared head-training arms are defined')
    logits = logits_from_cache(normalized_embeddings, parameters, logit_scale=logit_scale)
    if logits.ndim == 3:
        logits = logits[0]
    ce_rows = -(jnp.asarray(ce_targets) * jax.nn.log_softmax(logits, axis=-1)).sum(axis=-1)
    weights = jnp.asarray(row_weights)
    ce = (ce_rows * weights).sum() / weights.sum()
    width = parameters['query']['kernel'].shape[0]
    identity = jnp.eye(width, dtype=jnp.float32)
    regularizer = sum(jnp.sum((parameters[name]['kernel'] - identity) ** 2)
                      for name in ('query', 'key')) / (2 * width)
    economic = action_loss(logits, pairs) if arm != 'Q' else jnp.asarray(0., dtype=jnp.float32)
    total = ce + 0.01 * regularizer + (0.1 * economic if arm != 'Q' else 0.)
    return total, dict(CE=ce, action=economic, R_identity=regularizer)
