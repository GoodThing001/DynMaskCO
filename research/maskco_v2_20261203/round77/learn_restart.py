"""Fit group-held-out budgeted action preferences from strictly paired continuations."""

import argparse
from collections import Counter, defaultdict
import json
import os
from pathlib import Path
from statistics import fmean
from time import perf_counter

for name in ('OPENBLAS_NUM_THREADS', 'OMP_NUM_THREADS', 'MKL_NUM_THREADS'):
    os.environ[name] = '1'
import numpy as np

ARMS = ('pair', 'cycle', 'restart')
FEATURES = ('size', 'routes_per_100', 'largest_route', 'load_sd', 'prior_pair_s', 'prior_pair_u',
            'prior_pair_accepts', 'cuts', 'arc_density', 'pair_density', 'tri_per_cut', 'best_pair',
            'best_tri', 'pair_positive', 'tri_positive_top128')
I, J = np.triu_indices(3, 1)
EPS = 1e-6


def read(path):
    return json.loads(path.read_text(encoding='utf-8'))


def save_json(path, value):
    path.write_text(json.dumps(value, allow_nan=False, indent=2)+'\n', encoding='utf-8')


def features(row):
    x = np.asarray([row['features'][k] for k in FEATURES], dtype=float)
    return np.sign(x)*np.log1p(np.abs(x))


def reward(row, arm, extra=0.):
    remaining = row['charged_s']-extra
    return max([0., *(e['U']-row['parent']['U'] for e in row['branches'][arm]['history']
                      if e['global_elapsed_s']<=remaining)])


def fit(rows, nonlinear):
    x = np.asarray([features(r) for r in rows])
    center, scale = x.mean(axis=0), x.std(axis=0)
    scale[scale < 1e-12] = 1.
    x = (x-center)/scale
    raw = np.asarray([[r['charged_U'][a]/r['N'] for a in ARMS] for r in rows])
    relative = raw[:, I]-raw[:, J]
    alive = relative != 0
    absolute = np.sqrt(np.abs(relative))
    if alive.any():
        absolute = np.minimum(absolute, np.quantile(absolute[alive], .9))
    group_mass = defaultdict(float)
    for r, weights in zip(rows, absolute):
        group_mass[r['geometry']] += weights.sum()
    weights = absolute/np.asarray([max(group_mass[r['geometry']],1e-15) for r in rows])[:, None]
    weights /= max(weights.sum(), 1e-15)
    label = relative > 0
    rng = np.random.default_rng(72409)
    if nonlinear:
        params = [rng.normal(0, 1/np.sqrt(x.shape[1]), (x.shape[1], 8)), np.zeros(8),
                  rng.normal(0, 1/np.sqrt(8), (8, 3)), np.zeros(3)]
    else:
        params = [np.zeros((x.shape[1], 3)), np.zeros(3)]
    momentum = [np.zeros_like(p) for p in params]
    variance = [np.zeros_like(p) for p in params]
    for step in range(1,351):
        output, bias = params[-2:]
        h = np.tanh(x@params[0]+params[1]) if nonlinear else x
        scores = h@output+bias
        difference = scores[:, I]-scores[:, J]
        errors = weights*(np.exp(-np.logaddexp(0., -difference))-label)
        delta = np.zeros_like(scores)
        for index, (i, j) in enumerate(zip(I, J)):
            delta[:, i] += errors[:, index]
            delta[:, j] -= errors[:, index]
        gradients = [h.T@delta+.002*output, delta.sum(axis=0)]
        if nonlinear:
            hidden = (delta@output.T)*(1-h*h)
            gradients = [x.T@hidden+.002*params[0], hidden.sum(axis=0), *gradients]
        for p, g, m, v in zip(params, gradients, momentum, variance):
            m[:] = .9*m+.1*g
            v[:] = .999*v+.001*g*g
            p -= .02*(m/(1-.9**step))/(np.sqrt(v/(1-.999**step))+1e-8)
    model = dict(center=center, scale=scale, output=params[-2], bias=params[-1])
    if nonlinear:
        model.update(hidden=params[0], hidden_bias=params[1])
    return model


def predict(model, row):
    x = (features(row)-model['center'])/model['scale']
    if 'hidden' in model:
        x = np.tanh(x@model['hidden']+model['hidden_bias'])
    return x@model['output']+model['bias']


def means(rows, key):
    groups = defaultdict(list)
    for row in rows:
        groups[row['geometry']].append(key(row))
    return fmean(fmean(g) for g in groups.values())


def evaluate(rows, axis, output):
    decisions, folds = [], []
    for index, group in enumerate(sorted({r[axis] for r in rows})):
        train = [r for r in rows if r[axis]!=group]
        test = [r for r in rows if r[axis]==group]
        if {r['geometry'] for r in train} & {r['geometry'] for r in test}:
            raise ValueError('A mother crossed the holdout')
        started = perf_counter()
        models = {kind:fit(train, kind=='neural') for kind in ('neural','linear')}
        folds.append(dict(group=group, train_mothers=len({r['geometry'] for r in train}), fit_s=perf_counter()-started))
        for kind, model in models.items():
            np.savez(output/f'{axis}_{index:02d}_{kind}.npz', **model)
        table = {}
        for n in (100,200,500):
            at_size = [r for r in train if r['N']==n] or train
            table[n] = max(ARMS, key=lambda a:means(at_size, lambda r:r['branches'][a]['gain_U']))
        for row in test:
            decisions_row = {k:row[k] for k in ('parent_id','geometry','source','N')}
            selections, cost, values = {}, {}, {a:row['branches'][a]['gain_U'] for a in ARMS}
            for kind, model in models.items():
                start = perf_counter()
                selected = ARMS[int(np.argmax(predict(model,row)))]
                cost[kind] = perf_counter()-start
                selections[kind] = selected
                values[kind] = reward(row, selected, cost[kind])
            graph = row['features']
            graph_action = 'restart'
            if max(graph['best_pair'], graph['best_tri'])>0:
                graph_action = 'cycle' if graph['best_tri']>graph['best_pair'] else 'pair'
            values.update(graph_rule=reward(row,graph_action),
                          size_rule=values['cycle' if row['N']==500 else 'pair'], size_table=values[table[row['N']]])
            decisions_row.update(choice=selections, costs_s=cost, payoffs=values, random_candidates=row['charged_U'])
            decisions.append(decisions_row)
    by_mother = defaultdict(list)
    for d in decisions:
        by_mother[d['geometry']].append(d)
    for mothers in by_mother.values():
        rate = Counter(d['choice']['neural'] for d in mothers)
        for d in mothers:
            d['payoffs']['random_share'] = sum(rate[a]*d['random_candidates'][a] for a in ARMS)/len(mothers)
    one = {a:means(decisions,lambda d:d['payoffs'][a]) for a in decisions[0]['payoffs']}
    by_source = {s:{a:means([d for d in decisions if d['source']==s],lambda d:d['payoffs'][a]) for a in one}
                 for s in sorted({d['source'] for d in decisions})}
    positive = sum(d['neural']>max(d[a] for a in (*ARMS,'size_rule','size_table','graph_rule'))+EPS for d in by_source.values())
    save_json(output/f'{axis}_decisions.json',decisions)
    return dict(payoffs=one, by_source=by_source, folds=folds, positive_sources=positive,
                first_neural_margin_U=one['neural']-max(v for a,v in one.items() if a!='neural'),
                fixed_neural_margin_U=one['neural']-max(one[a] for a in (*ARMS,'size_rule','size_table','graph_rule')),
                avg_neural_forward_us=fmean(d['costs_s']['neural'] for d in decisions)*1e6)


def run(labels, output):
    receipt = read(labels/'summary.json')
    if receipt['status']!='COMPLETE' or receipt['parents']!=116 or receipt['new_parents']!=20 or not receipt['gate']:
        raise ValueError('The registered paid-opportunity gate must pass before training')
    rows = [read(p) for p in sorted(labels.glob('*.json')) if p.name!='summary.json']
    if len(rows)!=116:
        raise ValueError('The admitted training record count changed')
    output.mkdir(parents=True,exist_ok=False)
    result = {axis:evaluate(rows,axis,output) for axis in ('geometry','source')}
    gate = result['geometry']['first_neural_margin_U']>EPS and result['geometry']['positive_sources']>=2 and result['source']['fixed_neural_margin_U']>=-EPS
    save_json(output/'summary.json',dict(status='COMPLETE',gate=gate,features=FEATURES,**result))
    print(gate,{axis:r['first_neural_margin_U'] for axis,r in result.items()},flush=True)


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--labels',type=Path,required=True)
    parser.add_argument('--output',type=Path,required=True)
    args=parser.parse_args()
    run(args.labels,args.output)
