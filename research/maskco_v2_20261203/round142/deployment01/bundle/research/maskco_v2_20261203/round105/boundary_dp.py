"""Price a single join by reusing optimal prefix and suffix partitions."""

import argparse
from pathlib import Path
from statistics import fmean,median
import sys
from time import perf_counter

HERE=Path(__file__).resolve().parent
V2=HERE.parent
sys.path.insert(0,str(V2/'round103'))
from boundary_screen import (_route_value,core,new_exact,njit,np,optimal_order,
                             pack,registered_states,screen_edges)

EPS=1e-6


@njit
def block_values(nodes,distances,params,order,offsets):
    size=len(offsets)-1
    longest=np.max(np.diff(offsets))
    prefix=np.full((size,longest+1),-np.inf)
    suffix=np.full((size,longest+1),-np.inf)
    for i in range(size):
        a,b=offsets[i],offsets[i+1]
        n=b-a
        prefix[i,0]=suffix[i,n]=0.
        for k in range(n):
            for end in range(k+1,n+1):
                value=_route_value(nodes,distances,params,order[a+k:a+end],end-k)
                candidate=prefix[i,k]+value
                if candidate>prefix[i,end]+1e-7:
                    prefix[i,end]=candidate
        for k in range(n-1,-1,-1):
            for end in range(k+1,n+1):
                value=_route_value(nodes,distances,params,order[a+k:a+end],end-k)
                candidate=value+suffix[i,end]
                if candidate>suffix[i,k]+1e-7:
                    suffix[i,k]=candidate
    return prefix,suffix,longest


@njit
def dp_edges(nodes,distances,params,order,offsets,references):
    prefix,suffix,longest=block_values(nodes,distances,params,order,offsets)
    count=len(references)
    utility=np.full((count,count),-np.inf)
    distance=np.full((count,count),-np.inf)
    crossings=0
    feasible=0
    buffer=np.empty(2*longest,dtype=np.int32)
    boundary=np.empty(2,dtype=np.int32)
    for i in range(count):
        a,b=offsets[i],offsets[i+1]
        left=b-a
        tail=order[b-1]
        for j in range(count):
            if i==j:
                continue
            c,d=offsets[j],offsets[j+1]
            right=d-c
            head=order[c]
            best=prefix[i,left]+prefix[j,right]
            boundary[0],boundary[1]=tail,head
            if np.isfinite(_route_value(nodes,distances,params,boundary,2)):
                feasible+=1
                buffer[:left]=order[a:b]
                buffer[left:left+right]=order[c:d]
                for k in range(left-1,-1,-1):
                    first=_route_value(nodes,distances,params,buffer[k:left+1],left+1-k)
                    crossings+=1
                    if not np.isfinite(first):
                        break
                    for end in range(1,right+1):
                        value=first
                        if end>1:
                            value=_route_value(nodes,distances,params,buffer[k:left+end],left+end-k)
                            crossings+=1
                            if not np.isfinite(value):
                                break
                        candidate=prefix[i,k]+value+suffix[j,end]
                        if candidate>best+1e-7:
                            best=candidate
            utility[i,j]=max(0.,best-references[i]-references[j])
            distance[i,j]=distances[tail,0]+distances[0,head]-distances[tail,head]
    return utility,distance,feasible,crossings


def run(output,cpu):
    core.psutil.Process().cpu_affinity([cpu])
    output.mkdir(parents=True,exist_ok=False)
    started=perf_counter()
    records=[]
    for index,donor in enumerate(registered_states()):
        source,case,seed,N=(donor[k] for k in ('source','case','seed','size'))
        task,_,_=donor['panel'].task(case,N)
        state=donor['state']
        routes=state['routes']
        old_value=task.evaluate(routes,audit=True)
        if not old_value['independently_audited'] or abs(old_value['net_benefit_U']-state['U'])>EPS:
            raise ValueError('Strict original parent differs')
        with core.operation_scope(task):
            if index==0:
                tick=perf_counter()
                args=pack(task,routes)
                screen_edges(*args)
                dp_edges(*args)
                warm_s=perf_counter()-tick
            costs=[[],[]]
            last={}
            for repeat in range(3):
                for k in ((0,1) if (index+repeat)%2==0 else (1,0)):
                    task.route.cache_clear()
                    tick=perf_counter()
                    last[k]=(screen_edges if k==0 else dp_edges)(*pack(task,routes))
                    costs[k].append(perf_counter()-tick)
            a,b,mask=last[0]
            x,y,active,visited=last[1]
            edges=~np.eye(len(routes),dtype=bool)
            error=float(np.max(np.abs(a[edges]-x[edges]),initial=0.))
            if error>EPS or not np.array_equal(b,y) or int(mask.sum())!=active:
                raise ValueError('Incremental joined blocks disagree with the direct edge oracle')
            best=[optimal_order(graph)[:2] for graph in (a,x)]
            exact=new_exact()
            values=[]
            for ids,bound in best:
                value=exact(task,tuple(u for p in ids for u in routes[p]))['strict_U']
                if value+EPS<state['U']+bound:
                    raise ValueError('Matching is not a feasible full Split construction')
                values.append(value)
            if abs(values[0]-values[1])>EPS or abs(best[0][1]-best[1][1])>EPS:
                raise ValueError('Matching changes the qualified exact graph objective')
        row=dict(case=case,source=source,seed=seed,N=N,edge_max_error_U=error,
                 active=active,crossings=visited,strict_values=values,
                 times_s=dict(screen=median(costs[0]),dp=median(costs[1])))
        core.write(output/f'{source}_{case}_{seed}.json',row)
        records.append(row)
    sizes={}
    for size in (200,500):
        group=[r for r in records if r['N']==size]
        before,after=(fmean(r['times_s'][m] for r in group) for m in ('screen','dp'))
        sizes[size]=dict(states=len(group),before_s=before,after_s=after,reduction=1-after/before,
            max_error_U=max(r['edge_max_error_U'] for r in group),
            crossed=sum(r['crossings'] for r in group),active=sum(r['active'] for r in group))
    report=dict(status='COMPLETE',gate=sizes[500]['reduction']>=.2,sizes=sizes,parents=len(records),
                strict_audits=3*len(records),wall_s=perf_counter()-started,warm_s=warm_s,cpu=cpu)
    core.write(output/'summary.json',report)
    print(report,flush=True)


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--output',type=Path,required=True)
    p.add_argument('--cpu',type=int,default=1)
    a=p.parse_args()
    run(a.output,a.cpu)
