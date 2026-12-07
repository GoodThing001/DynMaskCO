"""Fixed five-feature action ranking and instance-held-out ridge calibration."""
from collections import Counter, defaultdict
import numpy as np

CASES = ('r101', 'r201', 'rc101', 'rc201')
ARMS = ('C', 'N', 'A')
EPS = 1e-7
REGULARIZATION = 0.01
TARGET_SCALE_U = 10.0


def partial_inputs(base_features, before_routes, removed):
    """Preserve visible original edges, including gaps around removed clients."""
    features = np.array(base_features, dtype=np.float32, copy=True)
    removed = set(removed)
    adjacency = np.zeros((len(features), len(features)), np.float32)
    features[:, 10] = [float(i == 0 or i not in removed) for i in range(len(features))]
    for route in before_routes:
        for a, b in zip((0,) + tuple(route), tuple(route) + (0,)):
            if a not in removed and b not in removed:
                adjacency[a, b] += 1
                adjacency[b, a] += 1
    timestep = np.array([adjacency[1:].sum() / (100 * 2)], np.float32)
    visible = tuple(part for route in before_routes
                    if (part := tuple(i for i in route if i not in removed)))
    return {'features': features[None], 'adjacency': adjacency[None],
            'timestep': timestep}, visible


def feature_matrix(rows, distances, routes, customer, entries, heat,
                   *, speed, price, rate, distance_cost):
    """Compute only features of archived positions; never evaluate an action."""
    summaries = []
    for route in routes:
        prefix, previous, elapsed = [0.0], 0, 0.0
        for node in route:
            elapsed += distances[previous][node] / speed + rows[node][6]
            prefix.append(elapsed)
            previous = node
        suffix = [0.0] * (len(route) + 1)
        for j in range(len(route) - 1, -1, -1):
            suffix[j] = suffix[j + 1] + rows[route[j]][3]
        summaries.append((prefix, suffix))
    result = []
    demand, service, earliest = rows[customer][3], rows[customer][6], rows[customer][4]
    for rid, pos, a, b in entries:
        route = routes[rid]
        expected = (route[pos - 1] if pos else 0, route[pos] if pos < len(route) else 0)
        if (a, b) != expected:
            raise ValueError('archived position contradicts visible source')
        delta_distance = distances[a][customer] + distances[customer][b] - distances[a][b]
        prefix, suffix = summaries[rid]
        age = prefix[pos] + distances[a][customer] / speed + service
        result.append((heat[a, customer] + heat[customer, b] - heat[a, b],
                       -distance_cost * delta_distance,
                       -price * rate * demand * age,
                       -price * rate * suffix[pos] * (delta_distance / speed + service),
                       -max(0.0, earliest + service + distances[customer][b] / speed - rows[b][5])))
    return np.asarray(result, np.float64).reshape((-1, 5))


def fit_one(groups, target_case, arm):
    if target_case not in CASES or arm not in ARMS:
        raise ValueError('undeclared target or model')
    train = [g for g in groups if g['case'] != target_case]
    train_cases = sorted({g['case'] for g in train})
    if train_cases != sorted(set(CASES) - {target_case}):
        raise ValueError('leave-one-instance training sources incomplete')
    contexts = defaultdict(set)
    counts = Counter((g['case'], g['context']) for g in train)
    for g in train:
        contexts[g['case']].add(g['context'])
    xx, yy, ww = [], [], []
    dimensions = [1, 2, 3, 4] if arm == 'A' else list(range(5))
    for g in train:
        mask = np.asarray([p['feasible'] for p in g['positions']], bool)
        x = np.asarray(g['x'], np.float64)[mask][:, dimensions]
        y = np.asarray([p['delta_U'] for p in g['positions'] if p['feasible']], np.float64)
        if len(y) == 0:
            raise ValueError('training action set lacks feasible archived labels')
        if arm == 'N':
            rng = np.random.default_rng(np.random.SeedSequence([54000, g['context_index'], g['customer']]))
            y = rng.permutation(y)
        x = x - x.mean(axis=0)
        y = (y - y.mean()) / TARGET_SCALE_U
        weight = 1.0 / (3 * len(contexts[g['case']]) * counts[(g['case'], g['context'])] * len(y))
        xx.append(x)
        yy.append(y)
        ww.extend([weight] * len(y))
    x, y, weights = np.concatenate(xx), np.concatenate(yy), np.asarray(ww)
    scale = np.sqrt(np.sum(weights[:, None] * x * x, axis=0))
    scale[scale == 0] = 1.0
    z = x / scale
    lhs = z.T @ (weights[:, None] * z) + REGULARIZATION * np.eye(len(dimensions))
    rhs = z.T @ (weights * y)
    coefficient = np.linalg.solve(lhs, rhs)
    full_w, full_scale = np.zeros(5), np.ones(5)
    full_w[dimensions], full_scale[dimensions] = coefficient, scale
    return dict(arm=arm, target_case=target_case, training_cases=train_cases,
                training_contexts=sorted({g['context'] for g in train}),
                dimensions=dimensions, coefficients=full_w.tolist(), scales=full_scale.tolist(),
                regularization=REGULARIZATION, target_scale_U=TARGET_SCALE_U,
                intercept=False, feasible_training_rows=len(y),
                weighted_training_mse=float(np.sum(weights * (z @ coefficient - y) ** 2)))


def scores(model, group):
    if group['case'] != model['target_case'] or group['case'] in model['training_cases']:
        raise ValueError('target-instance mapping rejected')
    return (np.asarray(group['x']) / np.asarray(model['scales'])) @ np.asarray(model['coefficients'])


def metrics(positions, singleton, priority):
    valid = [p for p in positions if p['feasible']]
    best = max((p['delta_U'] for p in valid), default=None)
    single = singleton['delta_U'] if singleton['feasible'] else None
    available = [v for v in (best, single) if v is not None]
    if not available:
        raise ValueError('no archived feasible action')
    order = sorted(range(len(positions)), key=lambda j: (-float(priority[j]), positions[j]['route_id'], positions[j]['position']))
    chosen = [positions[j] for j in order[:8]]
    feasible = [p for p in chosen if p['feasible']]
    shortlisted = max((p['delta_U'] for p in feasible), default=None)
    shortlist_values = [v for v in (shortlisted, single) if v is not None]
    if not shortlist_values:
        raise ValueError('no archived shortlisted feasible action')
    return dict(action_regret_U=max(0.0, max(available) - max(shortlist_values)),
                existing_regret_U=max(0.0, best - shortlisted) if best is not None and shortlisted is not None else None,
                no_feasible_shortlist=not feasible,
                existing_status='NO_FEASIBLE_EXISTING' if best is None else 'NO_FEASIBLE_SHORTLIST' if shortlisted is None else 'OK',
                best_covered=any(best - p['delta_U'] <= EPS for p in feasible) if best is not None else None,
                oracle_action_best_U=max(available), shortlist_action_best_U=max(shortlist_values),
                oracle_existing_best_U=best, shortlist_existing_best_U=shortlisted,
                singleton_delta_U=single, shortlists=[(p['route_id'], p['position']) for p in chosen])


def aggregate(rows):
    result = {}
    for arm in ('H',) + ARMS:
        per_case = {}
        for case in CASES:
            subset = [r for r in rows if r['arm'] == arm and r['case'] == case]
            if not subset:
                raise ValueError('missing declared instance result')
            per_context = defaultdict(list)
            for r in subset:
                per_context[r['context']].append(r)
            mean_regret = float(np.mean([np.mean([r['action_regret_U'] for r in part]) for part in per_context.values()]))
            existing = [r['existing_regret_U'] for r in subset if r['existing_regret_U'] is not None]
            covered = [r['best_covered'] for r in subset if r['best_covered'] is not None]
            per_case[case] = dict(action_regret_U=mean_regret,
                existing_regret_U=float(np.mean(existing)) if existing else None,
                existing_regret_denominator=len(existing),
                best_covered_count=sum(covered), best_covered_denominator=len(covered),
                no_feasible_shortlist=sum(r['no_feasible_shortlist'] for r in subset),
                contexts=len(per_context), action_sets=len(subset))
        result[arm] = dict(per_case=per_case,
            action_regret_U=float(np.mean([r['action_regret_U'] for r in per_case.values()])),
            no_feasible_shortlist=sum(r['no_feasible_shortlist'] for r in per_case.values()))
    h, c = result['H'], result['C']
    decrease = h['action_regret_U'] - c['action_regret_U']
    fraction = decrease / h['action_regret_U'] if h['action_regret_U'] > 0 else None
    improved = sum(c['per_case'][case]['action_regret_U'] < h['per_case'][case]['action_regret_U'] for case in CASES)
    gates = dict(H_regret_above_0_4=h['action_regret_U'] > 0.4,
                 reduction_at_least_20_percent=fraction is not None and fraction >= 0.2,
                 reduction_at_least_0_4_U=decrease >= 0.4,
                 improved_cases_at_least_3=improved >= 3,
                 no_feasible_shortlist_not_increased=c['no_feasible_shortlist'] <= h['no_feasible_shortlist'])
    return dict(arms=result, reduction_U=decrease, reduction_fraction=fraction, improved_cases=improved,
                gates=gates, decision='PASS_T2_ONLY' if all(gates.values()) else 'STOP_ACTION_CALIBRATION_T2_RULE',
                T3_authorized=False, final_deployable_ranker=False)


def require_target(case, reader):
    from experiment_scope import require_case
    require_case(case, 0, 'train')
    if case not in CASES:
        raise ValueError('T2 case not allowed')
    return reader(case)
