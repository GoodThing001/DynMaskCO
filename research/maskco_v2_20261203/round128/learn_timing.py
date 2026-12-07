"""Compare held-geometry strict continuation preferences with fixed and tuned rules."""

import argparse
from collections import Counter
from pathlib import Path
from statistics import fmean
import os
import sys
from time import perf_counter

for variable in ('OPENBLAS_NUM_THREADS','OMP_NUM_THREADS','MKL_NUM_THREADS'):
    os.environ[variable] = '1'

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'round115'))
from seam_preference import EPS, core, fit, np, predict

MODES = ('pair','restart_pair','graph_first','graph_after_pair')
INDEX = {a:i for i,a in enumerate(MODES)}
THRESHOLDS = (.25,.75,1.5,3.)
AXES = ('case','source')


def design(row):
    x = row['features']
    n = x['size']
    state = np.asarray([float(x['phase_s']==58.),x['seconds_since_acceptance'],x['recent_acceptances'],
        np.log1p(x['recent_gain_U']/n),np.log1p(x['gain_since_single_U']/n),x['routes']/n,
        x['mean_route_length'],x['sd_route_length'],x['max_route_length'],x['singleton_share'],n/500.])
    interactions = np.concatenate(([1.],state))
    return np.kron(np.eye(len(MODES)),interactions[None,:])


def order_options(row):
    x = row['features']
    age = x['seconds_since_acceptance']
    rules = [INDEX['graph_after_pair'] if age < t else INDEX['graph_first'] for t in THRESHOLDS]
    rules.extend([INDEX['graph_after_pair'] if x['phase_s']<=56. else INDEX['graph_first'],
                  INDEX['graph_first'] if x['phase_s']<=56. else INDEX['graph_after_pair']])
    return [*range(len(MODES)),*rules]


def load(archive):
    complete = core.read(archive/'summary.json')
    if (complete['status'],complete['parents'],complete['endpoints'],complete['gate']) != ('COMPLETE',52,208,True):
        raise ValueError('The preregistered paid timing bank has not passed the training gate')
    rows = []
    for path in sorted(archive.glob('*.json')):
        if path.name in ('plan.json','summary.json'):
            continue
        row = core.read(path)
        base = {k:row[k] for k in ('source','case','seed','phase','N')}
        rows.append(dict(base, features=design(row), options=order_options(row),
                         value=np.asarray([row['arms'][a]['gain_U'] for a in MODES])))
    return rows


def training(rows):
    raw = np.concatenate([r['features'] for r in rows])
    center = raw.mean(axis=0)
    scale = raw.std(axis=0)
    scale[scale<1e-12]=1.
    left,right,weights,mothers = [],[],[],[]
    for k,r in enumerate(rows):
        for a in range(len(MODES)):
            for b in range(a):
                gap = float(r['value'][a]-r['value'][b])
                if abs(gap)<=EPS:
                    continue
                i,j = (a,b) if gap>0 else (b,a)
                left.append(k*len(MODES)+i)
                right.append(k*len(MODES)+j)
                weights.append(np.sqrt(abs(gap)/r['N']))
                mothers.append(r['case'])
    w = np.asarray(weights)
    w = np.minimum(w,np.quantile(w,.9))
    by_case = Counter()
    for m,x in zip(mothers,w):
        by_case[m] += x
    w /= np.asarray([by_case[m] for m in mothers])
    w /= w.sum()
    return (raw-center)/scale,np.asarray(left),np.asarray(right),w,center,scale,len(by_case)


def averages(rows,key):
    return fmean(fmean(key(r) for r in rows if r['case']==m) for m in sorted({r['case'] for r in rows}))


def outer(rows,axis,dest):
    results,folds = [],[]
    for fold,label in enumerate(sorted({r[axis] for r in rows})):
        train = [r for r in rows if r[axis]!=label]
        hold = [r for r in rows if r[axis]==label]
        training_cases = sorted({r['case'] for r in train})
        held_cases = sorted({r['case'] for r in hold})
        if set(training_cases)&set(held_cases):
            raise ValueError('An original route geometry crosses the outer fold')
        data = training(train)
        models = {m:fit(data,m=='neural') for m in ('linear','neural')}
        for mode,model in models.items():
            np.savez(dest/f'{axis}_{fold:02d}_{mode}.npz',**model)
        rule = int(np.argmax([averages(train,lambda r:r['value'][r['options'][i]])
                                   for i in range(len(train[0]['options']))]))
        folds.append(dict(axis=axis,fold=fold,held=label,train_mothers=training_cases,held_mothers=held_cases,
                          comparisons=len(data[1]),rule=rule))
        for r in hold:
            selected = {}
            cost = {}
            for mode,model in models.items():
                t = perf_counter()
                selected[mode] = int(np.argmax(predict(model,r['features'])))
                cost[mode] = perf_counter()-t
            selected['rule'] = r['options'][rule]
            values = {a:float(u) for a,u in zip(MODES,r['value'])}
            values.update({m:float(r['value'][i]) for m,i in selected.items()})
            results.append(dict(axis=axis,fold=fold,source=r['source'],case=r['case'],seed=r['seed'],phase=r['phase'],
                                values=values, modes={m:MODES[i] for m,i in selected.items()}, inference_s=cost))
    return results,folds


def estimate(rows):
    values = {k:averages(rows,lambda r:r['values'][k]) for k in rows[0]['values']}
    strongest = max((m for m in values if m!='neural'),key=values.__getitem__)
    by_mother = {}
    for c in sorted({r['case'] for r in rows}):
        local = [r for r in rows if r['case']==c]
        by_mother[c] = fmean(r['values']['neural']-r['values'][strongest] for r in local)
    return dict(mean_U=values,strongest=strongest,delta_U=values['neural']-values[strongest],
                wins=sum(x>EPS for x in by_mother.values()),by_mother=by_mother,
                mode_counts=dict(Counter(r['modes']['neural'] for r in rows)),
                inference_us={m:1e6*fmean(r['inference_s'][m] for r in rows) for m in ('linear','neural')})


def run(archive,output,cpu):
    core.psutil.Process().cpu_affinity([cpu])
    t=perf_counter()
    rows=load(archive)
    output.mkdir(parents=True,exist_ok=False)
    weights=output/'weights'
    weights.mkdir()
    all_folds=[]
    stats={}
    for axis in AXES:
        outcomes,folds=outer(rows,axis,weights)
        all_folds.extend(folds)
        core.write(output/f'{axis}_predictions.json',outcomes)
        stats[axis]={s:estimate([r for r in outcomes if r['source']==s]) for s in ('GH','XTW','VRPPDL')}
    gate=all(stats[axis][s]['delta_U']>EPS and stats[axis][s]['wins']>=2 for axis in AXES for s in ('GH','XTW'))
    core.write(output/'folds.json',all_folds)
    core.write(output/'summary.json',dict(status='COMPLETE',gate=gate,stats=stats,cpu=cpu,
               parents=len(rows),folds=len(all_folds),weight_files=2*len(all_folds),wall_s=perf_counter()-t))


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--archive',type=Path,default=ROOT/'round126/paid01')
    parser.add_argument('--output',type=Path,required=True)
    parser.add_argument('--cpu',type=int,default=7)
    a=parser.parse_args()
    run(a.archive,a.output,a.cpu)
