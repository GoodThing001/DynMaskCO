"""State-conditioned DeepSets, group-centred regression and NumPy deployment."""
import time
import numpy as np

SHAPES = ((16,16),(16,),(16,16),(16,),(42,32),(32,),(32,1),(1,))
KEYS = ('w1','b1','w2','b2','w3','b3','w4','b4')
STATIC = (0,13,14,15)

def initialize(seed):
    rng=np.random.default_rng(seed)
    return {k:(rng.normal(0, np.sqrt(2/(s[0]+s[1])), s) if len(s)==2 else np.zeros(s)).astype(np.float64)
            for k,s in zip(KEYS,SHAPES)}

def masked(x,z,arm):
    if arm!='N':return x,z
    a=np.zeros_like(x);a[:,:,STATIC]=x[:,:,STATIC]
    b=np.zeros_like(z);b[:,:4]=z[:,:4]
    return a,b

def forward(p,x,z,cache=False):
    u=x@p['w1']+p['b1'];h=np.maximum(u,0)
    v=h@p['w2']+p['b2'];e=np.maximum(v,0)
    maximum=e.max(axis=1);joined=np.concatenate((e.mean(axis=1),maximum,z),axis=1)
    t=joined@p['w3']+p['b3'];r=np.maximum(t,0)
    y=(r@p['w4']+p['b4'])[:,0]
    return (y,(x,u,h,v,e,joined,t,r,maximum)) if cache else y

def backward(p,cache,dy):
    x,u,h,v,e,j,t,r,maximum=cache
    q=dy[:,None];g={}
    g['w4']=r.T@q;g['b4']=q.sum(axis=0)
    dt=(q@p['w4'].T)*(t>0)
    g['w3']=j.T@dt;g['b3']=dt.sum(axis=0)
    dj=dt@p['w3'].T
    ties=(e==maximum[:,None,:]);ties=ties/ties.sum(axis=1,keepdims=True)
    de=dj[:,:16,None].transpose(0,2,1)/10 + ties*dj[:,None,16:32]
    dv=de*(v>0)
    g['w2']=h.reshape(-1,16).T@dv.reshape(-1,16);g['b2']=dv.sum(axis=(0,1))
    du=(dv@p['w2'].T)*(u>0)
    g['w1']=x.reshape(-1,16).T@du.reshape(-1,16);g['b1']=du.sum(axis=(0,1))
    return g

def centred_loss_gradient(p,groups,scale):
    gradients={k:np.zeros_like(v) for k,v in p.items()};loss=0.
    for group in groups:
        y,c=forward(p,group['x'],group['z'],True)
        target=group['a']/scale
        residual=(y-y.mean())-(target-target.mean())
        loss+=np.mean(residual**2)/len(groups)
        g=backward(p,c,2*residual/(len(y)*len(groups)))
        for k in gradients:gradients[k]+=g[k]
    return float(loss),gradients

def fit(groups,holdout,arm,seed,version,progress,ledger,deadline):
    train=[g for g in groups if g['case']!=holdout]
    assert train and all(g['case']!=holdout for g in train)
    categories=sorted({g['origin'] for g in train})
    scale=np.sqrt(np.mean([np.mean([np.mean((g['a']-g['a'].mean())**2)
          for g in train if g['case']==case and g['origin']==origin])
          for origin in categories for case in sorted({g['case'] for g in train})]))
    scale=float(scale) if scale>0 else 1.
    prepared=[]
    shuffle=np.random.default_rng(7100+list(('r101','r201','rc101','rc201')).index(holdout))
    for g in train:
        x,z=masked(g['x'],g['z'],arm);a=g['a'].copy()
        permutation=shuffle.permutation(len(a)) if arm=='S' else np.arange(len(a))
        prepared.append(dict(g,x=x,z=z,a=a[permutation],labels=g['labels'][permutation],label_permutation=permutation.tolist()))
    pools={(origin,case):[g for g in prepared if g['case']==case and g['origin']==origin]
           for origin in categories for case in sorted({g['case'] for g in prepared})}
    if any(not v for v in pools.values()):raise ValueError('missing balanced origin/case training pool')
    rng=np.random.default_rng(seed+10000);p=initialize(seed)
    m={k:np.zeros_like(v) for k,v in p.items()};v={k:np.zeros_like(a) for k,a in p.items()}
    begin=time.perf_counter();ledger['fits']+=1
    if ledger['fits']>48:raise RuntimeError('48 fit limit')
    progress('fit_begin',version=version,holdout=holdout,arm=arm,seed=seed,scale=scale)
    losses=[]
    for step in range(1,401):
        if time.perf_counter()>min(begin+120,deadline):raise TimeoutError('fit protection')
        batch=[]
        for _ in range(4):
            origin=categories[int(rng.integers(len(categories)))];cases=sorted({g['case'] for g in train})
            case=cases[int(rng.integers(len(cases)))];pool=pools[origin,case]
            batch.append(pool[int(rng.integers(len(pool)))])
        loss,g=centred_loss_gradient(p,batch,scale)
        for k in g:g[k]+=1e-4*p[k]
        norm=np.sqrt(sum(np.sum(a*a) for a in g.values()));clip=min(1.,1/max(norm,1e-30))
        for k in p:
            grad=g[k]*clip;m[k]=.9*m[k]+.1*grad;v[k]=.999*v[k]+.001*grad*grad
            p[k]-=1e-3*(m[k]/(1-.9**step))/(np.sqrt(v[k]/(1-.999**step))+1e-8)
        ledger['gradient_updates']+=1
        if ledger['gradient_updates']>19200:raise RuntimeError('update budget')
        if not all(np.isfinite(a).all() for a in p.values()):raise FloatingPointError('nonfinite head')
        if step in (1,100,200,300,400):losses.append(dict(step=step,loss=loss))
    seconds=time.perf_counter()-begin;ledger['fit_seconds']+=seconds
    if ledger['fit_seconds']>5400:raise TimeoutError('fit cumulative time')
    progress('fit_complete',version=version,holdout=holdout,arm=arm,seed=seed,updates=400,fit_seconds=seconds)
    return p,dict(holdout=holdout,arm=arm,seed=seed,updates=400,scale=scale,seconds=seconds,
        training_group_ids=[g['id'] for g in train],origins=categories,loss_trace=losses,
        permutations={g['id']:g['label_permutation'] for g in prepared} if arm=='S' else None)

def ensemble(models,x,z,arm='C'):
    x,z=masked(x,z,arm)
    return sum(forward(p,x,z)*scale for p,scale in models)/len(models)

def probabilities(score):
    score=np.asarray(score);best=np.flatnonzero(score==score.max())
    p=np.full(len(score),.25/len(score));p[best]+=.75/len(best)
    return p
