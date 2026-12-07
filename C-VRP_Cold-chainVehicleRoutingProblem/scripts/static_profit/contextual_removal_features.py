"""Pre-decision source schedule summaries and fixed removal-set features."""
import math
import numpy as np

def topology(routes,removed):
    selected=set(removed);n=len(removed)
    counts=[sum(i in selected for i in r) for r in routes]
    return (sum(k>0 for k in counts)/n,sum(k*k for k in counts)/(n*n),
        sum(k==len(r) for k,r in zip(counts,routes))/n,
        sum(a in selected and b in selected for r in routes for a,b in zip(r,r[1:]))/(n-1))

def source_features(task,routes):
    rows=np.asarray(task.ins['nodes'],np.float64);dist=np.asarray(task.ins['distance'],np.float64)
    H=float(rows[0,5]-rows[0,4]);dmax=float(dist.max());V0=float(task.model.price*rows[1:,3].sum())
    if min(H,dmax,V0)<=0:raise ValueError('source feature denominators')
    x=np.zeros((101,16),np.float64);loss=distance=cold=wait=0.;minimum=1.
    for route in routes:
        result=task.route(tuple(route))
        if not result.feasible:raise ValueError('source not feasible')
        load=sum(rows[i,3] for i in route)
        loss+=result.quality_loss_value;distance+=result.distance*task.c['money']['distance_U_per_km']
        cold+=result.refrigeration_cost;minimum=min(minimum,result.min_quality)
        for pos,(i,stop) in enumerate(zip(route,result.stops),1):
            if stop['customer']!=i:raise ValueError('source schedule order')
            a=0 if pos==1 else route[pos-2];b=0 if pos==len(route) else route[pos]
            wait+=stop['wait']
            x[i]=[rows[i,3]/20000,stop['quality']-task.model.minimum,(stop['completion']-result.departure)/H,
                stop['wait']/H,(rows[i,5]-stop['start'])/H,load/20000,result.distance/(102*dmax),
                result.refrigeration_cost/V0,result.quality_loss_value/V0,len(route)/100,pos/(len(route)+1),
                dist[a,i]/dmax,dist[i,b]/dmax,(rows[i,5]-rows[i,4])/H,
                (rows[i,1]-rows[0,1])/dmax,(rows[i,2]-rows[0,2])/dmax]
    return x,np.asarray([loss/V0,distance/V0,cold/V0,len(routes)/100,minimum-task.model.minimum,wait/(100*H)])

def candidates(source,routes,removed_sets):
    customer,global_state=source
    x=np.stack([customer[np.asarray(sorted(r),dtype=int)] for r in removed_sets])
    z=np.stack([np.r_[topology(routes,r),global_state] for r in removed_sets])
    return x,z
