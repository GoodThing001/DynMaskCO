"""Fit an anchored strict continuation preference model on the sealed development labels."""

import argparse
from collections import Counter
import os
from pathlib import Path
from statistics import fmean
from time import perf_counter
import sys

for variable in ('OPENBLAS_NUM_THREADS','OMP_NUM_THREADS','MKL_NUM_THREADS'):
    os.environ[variable]='1'

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'round133'))
from matching_preferences import EPS,core,np

AXES=('case','source')
SOURCES=('GH','XTW','VRPPDL')
MODELS=('linear','neural')
FIXED=('first_certificate','bridge_proxy')


def vectors(row):
    n=row['N']
    x=[]
    offsets=[]
    for a in row['actions']:
        f=a['features']
        u=np.asarray([f[k]/n for k in ('first_certificate_U','first_certificate_loss_U','first_weight_U',
                     'residual_sum_U','residual_max_U','two_disjoint_residual_U')])
        x.append([*np.sign(u)*np.log1p(np.abs(u)),f['first_pairs']/f['original_routes'],
                  f['blocks']/n,f['residual_edge_count']/max(1.,f['blocks']),
                  f['mean_length'],f['max_length'],f['sd_length'],n/500.])
        offsets.append(-f['first_certificate_loss_U']/n)
    return np.asarray(x),np.asarray(offsets)


def load(folder):
    s=core.read(folder/'summary.json')
    if (s['status'],s['parents'],s['gate']) != ('COMPLETE',42,True):
        raise ValueError('The original 42-parent strict oracle gate has not passed')
    rows=[]
    for file in sorted(folder.glob('*.json')):
        if file.name in ('plan.json','summary.json'):
            continue
        r=core.read(file)
        x,offset=vectors(r)
        rows.append(dict(source=r['source'],case=r['case'],seed=r['seed'],stage=r['bank'],size=r['N'],
                         x=x,offset=offset,base=r['gains'],labels=[a['gain_U'] for a in r['actions']]))
    return rows


def train_data(rows):
    features=np.concatenate([r['x'] for r in rows])
    offset=np.concatenate([r['offset'] for r in rows])
    center=features.mean(axis=0)
    scale=features.std(axis=0)
    scale[scale<1e-12]=1.
    left,right,gaps,mothers=[],[],[],[]
    index=0
    for r in rows:
        for i,x in enumerate(r['labels']):
            for j,y in enumerate(r['labels'][:i]):
                z=x-y
                if abs(z)<=EPS:
                    continue
                left.append(index+(i if z>0 else j))
                right.append(index+(j if z>0 else i))
                gaps.append(abs(z)/r['size'])
                mothers.append(r['case'])
        index+=len(r['labels'])
    reference=max(float(np.median(gaps)),.001)
    w=np.sqrt(np.asarray(gaps))
    w=np.minimum(w,np.quantile(w,.9))
    totals=Counter()
    for mother,value in zip(mothers,w):
        totals[mother]+=value
    w/=np.asarray([totals[m] for m in mothers])
    w/=w.sum()
    return (features-center)/scale,offset/reference,np.asarray(left),np.asarray(right),w,center,scale,reference


def fit(data,neural):
    x,offset,left,right,w,center,scale,reference=data
    d=x.shape[1]
    rng=np.random.default_rng(72663)
    params=([rng.normal(0.,1/np.sqrt(d),(d,8)),np.zeros(8),rng.normal(0.,1/np.sqrt(8),8)]
            if neural else [np.zeros(d)])
    first=[np.zeros_like(p) for p in params]
    second=[np.zeros_like(p) for p in params]
    for k in range(1,181):
        h=np.tanh(x@params[0]+params[1]) if neural else x
        scores=offset+h@params[-1]
        error=-w*np.exp(-np.logaddexp(0.,scores[left]-scores[right]))
        delta=np.bincount(left,weights=error,minlength=len(x))-np.bincount(right,weights=error,minlength=len(x))
        gradient=[h.T@delta+.002*params[-1]]
        if neural:
            dh=(delta[:,None]*params[-1])*(1.-h*h)
            gradient=[x.T@dh+.002*params[0],dh.sum(axis=0),*gradient]
        for p,g,m,v in zip(params,gradient,first,second):
            m[:]=.9*m+.1*g
            v[:]=.999*v+.001*g*g
            p-=.02*(m/(1.-.9**k))/(np.sqrt(v/(1.-.999**k))+1e-8)
    model=dict(center=center,scale=scale,reference=reference,weight=params[-1])
    if neural:
        model.update(hidden=params[0],bias=params[1])
    return model


def predict(model,x,anchor):
    z=(x-model['center'])/model['scale']
    if 'hidden' in model:
        z=np.tanh(z@model['hidden']+model['bias'])
    return z@model['weight']+anchor/model['reference']


def evaluate(rows,axis,dest):
    folds=[]
    outcomes=[]
    for i,name in enumerate(sorted({r[axis] for r in rows})):
        train=[r for r in rows if r[axis]!=name]
        test=[r for r in rows if r[axis]==name]
        train_m={r['case'] for r in train}
        test_m={r['case'] for r in test}
        if train_m&test_m:
            raise ValueError('An original mother crossed the declared outer fold')
        data=train_data(train)
        folds.append(dict(held=name,axis=axis,fold=i,training=sorted(train_m),test=sorted(test_m),prefs=len(data[2])))
        models={n:fit(data,n=='neural') for n in MODELS}
        for n,m in models.items():
            np.savez(dest/f'{axis}_{i:02d}_{n}.npz',**m)
        for r in test:
            values,choices,times=r['base'].copy(),{},{}
            for n,m in models.items():
                t=perf_counter()
                choice=int(np.argmax(predict(m,r['x'],r['offset'])))
                times[n]=perf_counter()-t
                choices[n]=choice
                values[n]=r['labels'][choice]
            outcomes.append(dict(case=r['case'],source=r['source'],seed=r['seed'],stage=r['stage'],fold=i,
                                 decisions=choices,gains_U=values,inference_s=times))
    return outcomes,folds


def estimate(rows):
    by_mother={}
    for m in sorted({r['case'] for r in rows}):
        d=[r for r in rows if r['case']==m]
        by_mother[m]={k:fmean(r['gains_U'][k] for r in d) for k in d[0]['gains_U']}
    means={k:fmean(r[k] for r in by_mother.values()) for k in rows[0]['gains_U']}
    strongest=max((*FIXED,'linear'),key=means.__getitem__)
    return dict(best=strongest,mean_U=means,delta_U=means['neural']-means[strongest],
                neural_over_exact_all_candidate_cert_U=means['neural']-means['two_level_certificate'],
                wins=sum(v['neural']>v[strongest]+EPS for v in by_mother.values()),
                by_mother=by_mother,inference_us={m:1e6*fmean(r['inference_s'][m] for r in rows) for m in MODELS})


def run(archive,output,cpu):
    core.psutil.Process().cpu_affinity([cpu])
    t=perf_counter()
    rows=load(archive)
    output.mkdir(parents=True,exist_ok=False)
    weights=output/'weights'
    weights.mkdir()
    stats={}
    folds=[]
    for axis in AXES:
        outcomes,part=evaluate(rows,axis,weights)
        folds.extend(part)
        stats[axis]={s:estimate([r for r in outcomes if r['source']==s and r['stage']=='terminal']) for s in SOURCES}
        core.write(output/f'{axis}_predictions.json',outcomes)
    gate=all(stats[a][s]['delta_U']>EPS and stats[a][s]['wins']>=2 for a in AXES for s in ('GH','XTW'))
    core.write(output/'folds.json',folds)
    core.write(output/'summary.json',dict(status='COMPLETE',gate=gate,parents=len(rows),outer_folds=len(folds),
               weight_files=2*len(folds),stats=stats,cpu=cpu,wall_s=perf_counter()-t))


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--archive',type=Path,default=ROOT/'round133/strict01')
    p.add_argument('--output',type=Path,required=True)
    p.add_argument('--cpu',type=int,default=7)
    a=p.parse_args()
    run(a.archive,a.output,a.cpu)
