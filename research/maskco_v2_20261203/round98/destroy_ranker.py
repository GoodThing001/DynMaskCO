"""Fit a shared strict pairwise scorer for the same candidate removal support."""

import argparse
from collections import defaultdict
import json
import os
from pathlib import Path
from statistics import fmean
from time import perf_counter

for key in ('OPENBLAS_NUM_THREADS','OMP_NUM_THREADS','MKL_NUM_THREADS'):
    os.environ[key]='1'
import numpy as np

EPS=1e-6
CONTROLS=('economic','compact','random3','linear')


def read(path):
    return json.loads(path.read_text(encoding='utf-8'))


def write(path,record):
    with path.open('x',encoding='utf-8') as stream:
        json.dump(record,stream,indent=2,allow_nan=False)
        stream.write('\n')


def vectors(row):
    features=np.array([[*m['features'],row['N']] for m in row['candidates']],dtype=float)
    return np.sign(features)*np.log1p(np.abs(features))


def fit(rows,neural):
    x=np.stack([vectors(r) for r in rows])
    center=x.mean(axis=(0,1))
    scale=x.std(axis=(0,1))
    scale[scale<1e-12]=1.
    x=(x-center)/scale
    rows_n,n,d=x.shape
    a,b=np.triu_indices(n,1)
    y=np.array([[m['delta_U']/r['N'] for m in r['candidates']] for r in rows])
    signed=y[:,a]-y[:,b]
    labels=signed>0
    raw=np.sqrt(np.abs(signed))
    useful=raw[raw>0]
    if useful.size:
        raw=np.minimum(raw,np.quantile(useful,.9))
    group_sums=defaultdict(float)
    for r,weights in zip(rows,raw):
        group_sums[r['case']]+=weights.sum()
    weights=raw/np.asarray([max(1e-15,group_sums[r['case']]) for r in rows])[:,None]
    weights/=max(weights.sum(),1e-15)
    rng=np.random.default_rng(72455)
    params=[rng.normal(0,1/np.sqrt(d),(d,8)),np.zeros(8),rng.normal(0,1/np.sqrt(8),8)] if neural else [np.zeros(d)]
    first=[np.zeros_like(p) for p in params]
    second=[np.zeros_like(p) for p in params]
    for step in range(1,301):
        h=np.tanh(x@params[0]+params[1]) if neural else x
        scores=h@params[-1]
        diff=scores[:,a]-scores[:,b]
        error=weights*(np.exp(-np.logaddexp(0.,-diff))-labels)
        delta=np.zeros((rows_n,n))
        for k,(left,right) in enumerate(zip(a,b)):
            delta[:,left]+=error[:,k]
            delta[:,right]-=error[:,k]
        grads=[np.einsum('ijk,ij->k',h,delta)+.002*params[-1]]
        if neural:
            dh=delta[:,:,None]*params[-1]*(1-h*h)
            grads=[np.einsum('ijk,ijl->kl',x,dh)+.002*params[0],dh.sum((0,1)),*grads]
        for p,g,m,v in zip(params,grads,first,second):
            m[:]=.9*m+.1*g
            v[:]=.999*v+.001*g*g
            p-=.02*(m/(1-.9**step))/(np.sqrt(v/(1-.999**step))+1e-8)
    model=dict(center=center,scale=scale,weight=params[-1])
    if neural:
        model.update(hidden=params[0],bias=params[1])
    return model


def predict(model,x):
    z=(x-model['center'])/model['scale']
    if 'hidden' in model:
        z=np.tanh(z@model['hidden']+model['bias'])
    return z@model['weight']


def run_axis(rows,axis,output):
    result=[]
    fit_s=0.
    for i,group in enumerate(sorted({r[axis] for r in rows})):
        train=[r for r in rows if r[axis]!=group]
        test=[r for r in rows if r[axis]==group]
        if {r['case'] for r in train}&{r['case'] for r in test}:
            raise ValueError('The outer holdout leaked a mother geometry')
        t=perf_counter()
        models={m:fit(train,m=='neural') for m in ('linear','neural')}
        fit_s+=perf_counter()-t
        for m,model in models.items():
            np.savez(output/f'{axis}_{i:02d}_{m}.npz',**model)
        for row in test:
            metrics=dict(row['metrics'])
            decisions={}
            for m,model in models.items():
                t=perf_counter()
                scores=predict(model,vectors(row))
                ranks=np.argsort(-scores,kind='stable')[:3].tolist()
                cost=perf_counter()-t
                metrics[m]=max([0.,*(row['candidates'][k]['delta_U'] for k in ranks)])
                decisions[m]=dict(indices=ranks,cost_s=cost)
            result.append(dict(source=row['source'],case=row['case'],seed=row['seed'],metrics=metrics,decisions=decisions))
    meters={}
    for source in ('ALL',*sorted({r['source'] for r in rows})):
        matched=defaultdict(list)
        for r in result:
            if source=='ALL' or r['source']==source:
                matched[r['case']].append(r['metrics'])
        avg={k:fmean(fmean(v[k] for v in g) for g in matched.values()) for k in result[0]['metrics']}
        meters[source]=dict(avg=avg,margin_U=avg['neural']-max(avg[c] for c in CONTROLS))
    write(output/f'{axis}_decisions.json',result)
    return dict(meters=meters,fit_s=fit_s,neural_forward_us=fmean(r['decisions']['neural']['cost_s'] for r in result)*1e6)


def main(labels,output):
    receipt=read(labels/'summary.json')
    if receipt['status']!='COMPLETE' or not receipt['gate'] or receipt['parents']!=34:
        raise ValueError('Strict label-bank opportunity has not qualified')
    rows=[read(p) for p in sorted(labels.glob('*.json')) if p.name!='summary.json']
    if len(rows)!=34:
        raise ValueError('Did not receive all strictly matched parent states')
    output.mkdir(parents=True,exist_ok=False)
    result={axis:run_axis(rows,axis,output) for axis in ('case','source')}
    by_mother=result['case']['meters']
    by_source=result['source']['meters']
    gate=(by_mother['ALL']['margin_U']>EPS and sum(r['margin_U']>EPS for s,r in by_mother.items() if s!='ALL')>=2
          and by_source['ALL']['margin_U']>=-EPS)
    write(output/'summary.json',dict(status='COMPLETE',gate=gate,**result))
    print(gate, by_mother, by_source,flush=True)


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--labels',type=Path,required=True)
    p.add_argument('--output',type=Path,required=True)
    a=p.parse_args()
    main(a.labels,a.output)
