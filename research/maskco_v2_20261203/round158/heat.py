"""Use the frozen network with a carried global heatmap or route-local inference."""
from time import perf_counter
import numpy as np

from native_size import SizedProvider,inputs
from profit_neural import predict

def log_softmax(x):
    shifted=x-x.max(axis=1,keepdims=True)
    return shifted-np.log(np.exp(shifted).sum(axis=1,keepdims=True))

class Carry(SizedProvider):
    def heatmap(self,task,routes,removed,variant,step):
        if step%8==0:
            self.cached=super().heatmap(task,routes,removed,variant,step)
        self.last=dict(kind="refresh" if step%8==0 else "reuse",blocks=int(step%8==0))
        return self.cached

class Local(SizedProvider):
    def heatmap(self,task,routes,removed,variant,step):
        start=perf_counter()
        if self.inputs is None:
            self.inputs=inputs(task.row["N"])(task)
            distance=np.asarray(task.ins["distance"])
            scale=np.median(np.partition(distance,8,axis=1)[:,8])
            if scale<=0:
                scale=np.median(distance[distance>0])
            self.prior=log_softmax(-distance/scale)
        full=self.inputs.build(routes,removed)
        mask=set(map(int,removed))
        touched=[r for r in routes if not mask.isdisjoint(r)]
        active=[i for route in touched for i in route]
        width=next(w for w in (100,50,25) if w<=len(active))
        heat=self.prior.copy()
        blocks=0
        for offset in range(0,len(active),width):
            lo=min(len(active)-width,offset)
            ids=np.array([0,*active[lo:lo+width]])
            ix=np.ix_(ids,ids)
            adjacency=full["adjacency"][0][ix]
            batch=dict(features=full["features"][:,ids,:],adjacency=adjacency[None],
                       timestep=np.asarray([adjacency[1:].sum()/(2*width)],np.float32))
            logits=predict(self.model,batch)
            heat[ix]=log_softmax(logits)+np.logaddexp.reduce(self.prior[ix],axis=1,keepdims=True)
            blocks+=1
        self.forward_calls+=blocks
        heat=log_softmax(heat)
        self.forward_seconds+=perf_counter()-start
        self.last=dict(kind="local",blocks=blocks,customers=len(active),affected_routes=len(touched))
        return heat

def warm(fixed):
    with fixed.access.restricted_scope(fixed.scope):
        for n in (25,50,100):
            predict(fixed.model,dict(features=np.zeros((1,n+1,16),np.float32),
                    adjacency=np.zeros((1,n+1,n+1),np.float32),timestep=np.zeros(1,np.float32)))
