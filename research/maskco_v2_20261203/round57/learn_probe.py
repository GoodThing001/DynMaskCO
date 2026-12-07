"""Learn a strict preference for continuation after two charged probes."""

import argparse
from collections import defaultdict
import json
from pathlib import Path
from statistics import fmean
import sys
from time import perf_counter

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parent / name) for name in ('round54', 'round56')]
from operator_model import EPS, FEATURES, KEYS, fit, np, predict
from probe_replay import OPERATORS, aggregate, replay

HORIZON = 1.2
FIXED = ('relocation', 'macro', 'equal_time', 'probe_then_relocation', 'probe_then_macro', 'greedy_probe')
METRICS = (*FIXED, 'linear', 'random_matched')


def row_features(row, result):
    probe_s = result['probe_s']
    x = [float(row['phase'] == 'terminal'), row['budget_s'], row['N'], *[row['features'][key] for key in KEYS]]
    for arm in OPERATORS:
        prefix = [a['global_elapsed_s'] for a in row[arm]['history'] if a['global_elapsed_s'] <= probe_s]
        x.extend([result['probe_gain_U'][arm] / row['N'], len(prefix), probe_s - max(prefix, default=0.)])
    return x


def folds(rows, axis, output):
    decisions, receipts = [], []
    for index, hold in enumerate(sorted({r[axis] for r in rows})):
        test = [r for r in rows if r[axis] == hold]
        train = [r for r in rows if r[axis] != hold]
        test_groups, train_groups = ({r['geometry'] for r in subset} for subset in (test, train))
        if test_groups & train_groups:
            raise ValueError('A mother geometry crossed the training boundary')
        started = perf_counter()
        models = {name: fit(train, nonlinear) for name, nonlinear in [('neural', True), ('linear', False)]}
        fit_s = perf_counter() - started
        x = [r['x'] for r in test]
        weights = {}
        for name, model in models.items():
            path = output / f'{axis}_{index:02}_{name}.npz'
            np.savez(path, **model)
            with np.load(path, allow_pickle=False) as restored:
                if not np.array_equal(predict(model, x), predict(restored, x)):
                    raise ValueError('Reloaded inference differs')
            weights[name] = path.name
        forward_s = 0.
        for row in test:
            started = perf_counter()
            neural_score = float(predict(models['neural'], row['x'])[0])
            forward_s += perf_counter() - started
            linear_score = float(predict(models['linear'], row['x'])[0])
            choices = {n: 'macro' if s >= 0 else 'relocation'
                       for n, s in [('neural', neural_score), ('linear', linear_score)]}
            outcomes = row['utility'].copy()
            outcomes.update({n: outcomes[f'probe_then_{arm}'] for n, arm in choices.items()})
            decisions.append(dict(**{k: row[k] for k in ('parent_id', 'geometry', 'source', 'N', 'phase', 'probe_gain_U')},
                                  score=neural_score, choices=choices, utility=outcomes))
        receipts.append(dict(held_out=hold, test_mothers=sorted(test_groups), train_mothers=sorted(train_groups),
                             fit_s=fit_s, forward_s=forward_s, weights=weights))
    grouped = defaultdict(list)
    for row in decisions:
        grouped[row['geometry']].append(row)
    for panel in grouped.values():
        rate = fmean(r['choices']['neural'] == 'macro' for r in panel)
        for row in panel:
            u = row['utility']
            u['random_matched'] = rate*u['probe_then_macro'] + (1-rate)*u['probe_then_relocation']
    result = aggregate(decisions)['ALL']
    sources = aggregate(decisions, 'source')
    (output / f'{axis}_decisions.json').write_text(json.dumps(decisions, indent=2, allow_nan=False)+'\n', encoding='utf-8')
    return dict(utility=result, by_source=sources, by_scale=aggregate(decisions, 'N'), folds=receipts,
                control_margin_U=result['neural']-max(result[arm] for arm in METRICS),
                fixed_margin_U=result['neural']-max(result[arm] for arm in FIXED),
                positive_sources=sum(g['neural'] > max(g[a] for a in METRICS)+EPS for g in sources.values()))


def run(labels, output):
    started = perf_counter()
    rows = []
    with (labels / 'labels.jsonl').open(encoding='utf-8') as stream:
        for rec in map(json.loads, stream):
            if rec['budget_s'] != HORIZON:
                continue
            row = replay(rec)
            row['x'] = row_features(rec, row)
            row['delta'] = row['utility']['probe_then_macro'] - row['utility']['probe_then_relocation']
            rows.append(row)
    if len(rows) != 86 or len({r['geometry'] for r in rows}) != 33 or len({r['source'] for r in rows}) != 4:
        raise ValueError('Expected the registered 1.2 second panels')
    output.mkdir(parents=True, exist_ok=False)
    reports = {axis: folds(rows, axis, output) for axis in ('geometry', 'source')}
    geom, source = reports['geometry'], reports['source']
    gate = geom['control_margin_U'] > EPS and geom['positive_sources'] >= 2 and source['fixed_margin_U'] >= -EPS
    features = [*FEATURES, *[f'{arm}_{feature}' for arm in OPERATORS for feature in
                            ('probe_gain_per_customer', 'probe_acceptances', 'probe_acceptance_age_s')]]
    summary = dict(status='COMPLETE', gate=gate, features=features, rows=len(rows), **reports,
                   wall_s=perf_counter()-started)
    (output / 'summary.json').write_text(json.dumps(summary, indent=2, allow_nan=False)+'\n', encoding='utf-8')
    print(gate, {axis: (r['control_margin_U'], r['positive_sources']) for axis, r in reports.items()})


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--labels', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    run(args.labels, args.output)
