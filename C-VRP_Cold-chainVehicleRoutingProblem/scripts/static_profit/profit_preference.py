"""Fixed-row heatmap energy and same-context net-benefit preferences."""
import math
import numpy as np

EPS = 1e-7


def canonical(routes):
    return tuple(sorted(tuple(r) for r in routes if r))


def partial(routes, removed):
    missing = set(removed)
    return canonical(tuple(i for i in r if i not in missing) for r in routes)


def visible_edges(routes, removed):
    missing = set(removed)
    edges = []
    for r in routes:
        for a, b in zip((0,) + tuple(r), tuple(r) + (0,)):
            if a not in missing and b not in missing:
                edges.extend(((a, b), (b, a)))
    return tuple(sorted(edges))


def context_key(case, condition, before, removed):
    """Include the actual unbridged base input, not only compact partial routes."""
    return (case, tuple(sorted(condition.items())), partial(before, removed),
            tuple(sorted(removed)), visible_edges(before, removed))


def target(routes, n=101):
    out = np.zeros((n, n), np.float64)
    for r in routes:
        for a, b in zip((0,) + tuple(r), tuple(r) + (0,)):
            out[a, b] += 1
            out[b, a] += 1
    out /= np.maximum(out.sum(axis=1, keepdims=True), 1)
    out[0] = 0
    return out


def symmetric_signature(routes, n=101):
    # Customer degree is exactly two, including a doubled singleton depot edge.
    t = target(routes, n)
    return tuple((2 * (t + t.T)).astype(np.int16).ravel())


def candidate_score(logits, candidate_target):
    """Negative customer-row CE, a compatibility energy, not route probability."""
    import jax.numpy as jnp
    from jax.nn import log_softmax
    n = logits.shape[-1]
    diagonal = jnp.eye(n, dtype=bool)
    z = jnp.where(diagonal, -1e9, logits)
    return jnp.sum(jnp.asarray(candidate_target) * log_softmax(z, axis=-1)) / (n - 1)


def preference_loss(logits, preferred_target, other_target):
    import jax.numpy as jnp
    margin = candidate_score(logits, preferred_target) - candidate_score(logits, other_target)
    return jnp.logaddexp(0., -margin)


def combined_loss(ce_logits, ce_targets, row_weights, pair_logits, preferred_target, other_target, *, preference_enabled):
    """The original CE plus one unweighted preference term, with no new head."""
    import jax.numpy as jnp
    from jax.nn import log_softmax
    ce = -jnp.sum(ce_targets * log_softmax(ce_logits, axis=-1), axis=-1)
    ce = jnp.sum(ce * row_weights) / jnp.sum(row_weights)
    if not preference_enabled:
        return ce
    return ce + preference_loss(pair_logits, preferred_target, other_target)


def pool_pair(context, a_index, b_index):
    rows = context['candidates']
    def row(i):
        r = rows[i]
        return dict(context=context['context'], routes=r['routes'],
                    U=r['score']['net_benefit_U'], audited=r['score']['independently_audited'])
    result = pair_record(context['context'], row(a_index), row(b_index))
    for routes in (result['preferred'], result['other']):
        if partial(routes, context['removed']) != canonical(context['partial_routes']):
            raise ValueError('pool routes do not complete their declared context')
    return result


def pair_record(context, a, b):
    """Already audited pool rows; ties and unequal route counts are ineligible."""
    if a['context'] != context or b['context'] != context:
        raise ValueError('different visible reconstruction contexts')
    if not a['audited'] or not b['audited']:
        raise ValueError('independent audit required')
    if len(a['routes']) != len(b['routes']):
        raise ValueError('route-count matched preference pairs required')
    if canonical(a['routes']) == canonical(b['routes']):
        raise ValueError('duplicate completion')
    delta = a['U'] - b['U']
    if not math.isfinite(delta) or abs(delta) <= EPS:
        raise ValueError('tie or nonfinite preference')
    winner, loser = (a, b) if delta > 0 else (b, a)
    return dict(preferred=winner['routes'], other=loser['routes'], gap_U=abs(delta))


def pair_batch(task, context, preferred, other):
    """One shared visible input; complete routes are used only as output targets."""
    from experiment_scope import require_case
    require_case(context['case'], 0, 'train')
    if task.fold != 0 or task.role != 'train' or task.ins['name'] != context['case']:
        raise ValueError('task does not match preference context')
    if task.condition != context['condition']:
        raise ValueError('quality/price condition mismatch')
    for routes in (preferred, other):
        if partial(routes, context['removed']) != canonical(context['partial_routes']):
            raise ValueError('candidate changes visible route structure')
        task.evaluate(routes, audit=True)
    if len(preferred) != len(other):
        raise ValueError('route counts must match')
    from profit_core import partial_batch
    batch, _ = partial_batch(task, context['before_routes'], context['removed'], 'maskco_base')
    return dict(inputs={k:batch[k] for k in ('features', 'adjacency', 'timestep')},
                preferred_target=target(preferred), other_target=target(other))
