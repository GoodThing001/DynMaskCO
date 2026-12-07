"""Fit and cross-replay a strict economic preference for two budgeted operators."""

import argparse
from collections import defaultdict
import json
import os
from pathlib import Path
from statistics import fmean
from time import perf_counter

for name in ('OMP_NUM_THREADS', 'MKL_NUM_THREADS', 'OPENBLAS_NUM_THREADS'):
    os.environ[name] = '1'

import numpy as np

HERE = Path(__file__).resolve().parent
KEYS = ('routes_per_100', 'route_load_mean', 'route_load_std', 'route_length_mean',
        'route_length_std', 'route_length_max', 'mean_quality_margin',
        'recent_gain_per_customer', 'recent_acceptance_count', 'prior_frontier_exhausted')
FEATURES = ('terminal', 'horizon_s', 'N', *KEYS)
CONTROL = ('relocation', 'macro', 'stage', 'coarse', 'random_matched', 'linear')
HORIZONS = (.3, 1.2)
EPS = 1e-6


def read_input(path):
    evidence = json.loads((path / 'summary.json').read_text(encoding='utf-8'))
    if evidence['status'] not in ('PASS', 'COMPLETE'):
        raise ValueError('Complete strict paired label audit is required')
    with (path / 'labels.jsonl').open(encoding='utf-8') as stream:
        rows = list(map(json.loads, stream))
    groups = defaultdict(set)
    sizes = defaultdict(set)
    for row in rows:
        if row['phase'] not in ('handoff', 'terminal') or row['budget_s'] not in HORIZONS:
            raise ValueError('Unknown phase or budget')
        groups[row['parent_id']].add(row['budget_s'])
        sizes[row['geometry']].add(row['N'])
        if any(row[arm]['gain_U'] < -EPS for arm in ('relocation', 'macro')):
            raise ValueError('A paired action lost its protected parent')
        row['x'] = [float(row['phase'] == 'terminal'), row['budget_s'], row['N'],
                    *[float(row['features'][key]) for key in KEYS]]
        row['delta'] = row['macro']['gain_U'] - row['relocation']['gain_U']
        if abs(row['delta'] - row['macro_minus_relocation_U']) > EPS or not np.isfinite(row['x']).all():
            raise ValueError('Invalid paired utility or nonfinite feature')
    if len(rows) != 172 or len(groups) != 86 or any(b != set(HORIZONS) for b in groups.values()):
        raise ValueError('The 86 paired parents at both horizons are required')
    if len(sizes) != 33 or sum(s == {200, 500} for s in sizes.values()) != 3:
        raise ValueError('Expected 33 mother groups with the three P10 size pairs grouped together')
    return rows


def predict(model, x):
    z = (np.asarray(x, dtype=float) - model['center']) / model['scale']
    if 'hidden' in model:
        z = np.tanh(z @ model['hidden'] + model['hidden_bias'])
    return z @ model['output'] + model['bias']


def fit(rows, nonlinear):
    x = np.asarray([r['x'] for r in rows], dtype=float)
    center, scale = x.mean(0), x.std(0)
    scale[scale == 0] = 1.
    x = (x - center) / scale
    label = np.asarray([r['delta'] > EPS for r in rows], dtype=float)
    raw = np.asarray([abs(r['delta']) / max(abs(r['parent_U']), 1.) if abs(r['delta']) > EPS else 0. for r in rows])
    if not np.any(raw):
        raise ValueError('No informative action comparison in this training fold')
    raw = np.minimum(raw, np.quantile(raw[raw > 0], .9))
    weight_sums = defaultdict(float)
    for row, value in zip(rows, raw):
        weight_sums[row['geometry']] += value
    weights = np.array([value / weight_sums[row['geometry']] if value else 0. for row, value in zip(rows, raw)])
    weights /= weights.sum()
    rng = np.random.default_rng(72381)
    if nonlinear:
        matrices = [rng.normal(0, 1 / np.sqrt(x.shape[1]), (x.shape[1], 8)), np.zeros(8),
                    rng.normal(0, 1 / np.sqrt(8), 8), np.zeros(1)]
    else:
        matrices = [np.zeros(x.shape[1]), np.zeros(1)]
    first = [np.zeros_like(p) for p in matrices]
    second = [np.zeros_like(p) for p in matrices]
    for step in range(1, 301):
        out, bias = matrices[-2:]
        h = np.tanh(x @ matrices[0] + matrices[1]) if nonlinear else x
        err = (np.exp(-np.logaddexp(0., -(h @ out + bias))) - label) * weights
        gradients = [h.T @ err + .001 * out, np.array([err.sum()])]
        if nonlinear:
            back = err[:, None] * out * (1 - h**2)
            gradients = [x.T @ back + .001 * matrices[0], back.sum(0), *gradients]
        for p, g, m, v in zip(matrices, gradients, first, second):
            m[:] = .9*m + .1*g
            v[:] = .999*v + .001*g*g
            p -= .01 * (m / (1-.9**step)) / (np.sqrt(v / (1-.999**step)) + 1e-8)
    weights_out = dict(center=center, scale=scale, output=matrices[-2], bias=matrices[-1])
    if nonlinear:
        weights_out.update(hidden=matrices[0], hidden_bias=matrices[1])
    return weights_out


def by_mother_delta(rows):
    groups = defaultdict(list)
    for r in rows:
        groups[r['geometry']].append(r['delta'])
    return fmean(fmean(v) for v in groups.values())


def table(rows):
    actions = {}
    for horizon in HORIZONS:
        budgets = [r for r in rows if r['budget_s'] == horizon]
        for phase in ('handoff', 'terminal'):
            phase_rows = [r for r in budgets if r['phase'] == phase]
            for large in (False, True):
                cell = [r for r in phase_rows if (r['N'] > 100) == large]
                actions[horizon, phase, large] = 'macro' if by_mother_delta(cell or phase_rows or budgets) > EPS else 'relocation'
    return actions


def evaluate_folds(rows, group, output):
    scores, folds = [], []
    for index, hold in enumerate(sorted({r[group] for r in rows})):
        train = [r for r in rows if r[group] != hold]
        test = [r for r in rows if r[group] == hold]
        if {r['geometry'] for r in train} & {r['geometry'] for r in test}:
            raise ValueError('A mother geometry crossed the training boundary')
        started = perf_counter()
        neural, linear = fit(train, True), fit(train, False)
        trained_s = perf_counter() - started
        fixed = table(train)
        paths = {}
        for name, params in [('neural', neural), ('linear', linear)]:
            paths[name] = output / f'{group}_{index:02}_{name}.npz'
            np.savez(paths[name], **params)
            with np.load(paths[name], allow_pickle=False) as saved:
                x = [r['x'] for r in test]
                if not np.array_equal(predict(params, x), predict(saved, x)):
                    raise ValueError('Reloaded model score differs')
        measured = 0.
        for row in test:
            began = perf_counter()
            score = float(predict(neural, row['x'])[0])
            measured += perf_counter() - began
            choices = dict(neural='macro' if score > 0 else 'relocation',
                linear='macro' if predict(linear, row['x'])[0] > 0 else 'relocation',
                stage='macro' if row['phase'] == 'terminal' else 'relocation',
                coarse=fixed[row['budget_s'], row['phase'], row['N'] > 100])
            outcomes = {arm: row[arm]['gain_U'] for arm in ('macro', 'relocation')}
            outcomes.update({kind: outcomes[action] for kind, action in choices.items()})
            outcomes['oracle'] = max(outcomes['macro'], outcomes['relocation'])
            scores.append(dict(**{k: row[k] for k in ('parent_id', 'parent_U', 'case', 'geometry', 'source', 'N', 'phase', 'budget_s')},
                               score=score, choices=choices, outcomes=outcomes))
        folds.append(dict(held_out=hold, training_mothers=sorted({r['geometry'] for r in train}),
                          test_mothers=sorted({r['geometry'] for r in test}), test_rows=len(test),
                          fit_s=trained_s, neural_forward_s=measured, weights={k: v.name for k, v in paths.items()}))
    return scores, folds


def summarize(scored):
    report = {}
    for horizon in HORIZONS:
        panel = [r for r in scored if r['budget_s'] == horizon]
        groups = defaultdict(list)
        for row in panel:
            groups[row['geometry']].append(row)
        means = {}
        for geometry, rows in groups.items():
            rate = fmean(r['choices']['neural'] == 'macro' for r in rows)
            for row in rows:
                o = row['outcomes']
                o['random_matched'] = rate * o['macro'] + (1 - rate) * o['relocation']
            means[geometry] = dict(source=rows[0]['source'], arms={arm: fmean(r['outcomes'][arm] for r in rows)
                for arm in row['outcomes']}, macro_rate=rate)
        arms = {arm: fmean(r['arms'][arm] for r in means.values()) for arm in next(iter(means.values()))['arms']}
        source = defaultdict(list)
        for r in means.values():
            source[r['source']].append(r['arms'])
        source_means = {s: {arm: fmean(r[arm] for r in records) for arm in arms} for s, records in source.items()}
        normalized = {arm: fmean(fmean(10_000*r['outcomes'][arm]/max(abs(r['parent_U']), 1.) for r in items)
                                 for items in groups.values()) for arm in arms}
        report[str(horizon)] = dict(arms=arms, by_source=source_means, by_geometry=means, gain_basis_points=normalized,
            oracle_advantage_U=arms['oracle'] - max(arms['macro'], arms['relocation']),
            neural_margin_U=arms['neural'] - max(arms[arm] for arm in CONTROL),
            positive_sources=sum(r['neural'] > max(r[arm] for arm in CONTROL) + EPS for r in source_means.values()))
    return report


def main(args):
    rows = read_input(args.labels)
    args.output.mkdir(parents=True, exist_ok=False)
    grouped = {}
    for group in ('geometry', 'source'):
        scored, folds = evaluate_folds(rows, group, args.output)
        report = summarize(scored)
        grouped[group] = dict(horizons=report, folds=folds)
        (args.output / f'{group}_decisions.json').write_text(json.dumps(scored, indent=2, allow_nan=False)+'\n', encoding='utf-8')
    gate = all(p['neural_margin_U'] > EPS and p['positive_sources'] >= 2 for p in grouped['geometry']['horizons'].values())
    gate &= all(p['arms']['neural'] + EPS >= max(p['arms'][a] for a in CONTROL[:4])
                for p in grouped['source']['horizons'].values())
    summary = dict(status='PASS', rows=len(rows), features=FEATURES, gate=gate, **grouped)
    (args.output/'summary.json').write_text(json.dumps(summary, indent=2, allow_nan=False)+'\n', encoding='utf-8')
    print(json.dumps(dict(gate=gate, contrasts={k:{h:p['neural_margin_U'] for h,p in v['horizons'].items()} for k,v in grouped.items()})))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--labels', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    main(parser.parse_args())
