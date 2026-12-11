"""Score the downstream consequence of two strictly feasible insertions."""
import numpy as np
from head import features,predict,schedule
import construct


class Constructor:
    def __init__(self, task, distance, mode, model=None, params=None, nominated=None):
        self.task,self.d,self.mode,self.params=task,distance,mode,params
        self.prior=construct.LocalPrior(task,model) if model is not None else None
        self.nodes=np.asarray(task.ins["nodes"])
        self.labels=[]
        self.nominated=nominated
        self.prices=self.counter_prices=self.decisions=self.switched=self.executed=0

    def options(self,i,routes,analytical):
        t=self.task
        single=t.route((i,))
        choices=[(single.net_benefit,None,single,0,0)]
        slots=[(rid,j,u,v) for rid,rt in enumerate(routes) for j,(u,v) in enumerate(zip((0,)+rt,rt+(0,)))]
        if not slots:
            return choices,1
        rid,pos,before,after=np.asarray(slots).T
        diff=self.d[before,i]+self.d[i,after]-self.d[before,after]
        pool=np.argsort(diff,kind="stable")[:48]
        k=min(12,sum(map(len,routes)))
        if analytical and k>6:
            _,estimate=features(t,self.d,i,routes,slots,pool,None)
            picks=pool[np.r_[np.arange(6),6+np.argsort(estimate[6:],kind="stable")[:k-6]]]
        else:
            picks=pool[:k]
        for slot in picks:
            r,j,u,v=slots[slot]
            rt=routes[r]
            new=t.route(rt[:j]+(i,)+rt[j:])
            if new.feasible:
                choices.append((new.net_benefit-t.route(rt).net_benefit,r,new,u,v))
        for pos in range(min(len(choices),2)):
            best=pos
            for j in range(pos+1,len(choices)):
                if choices[j][0]>choices[best][0]+1e-9:
                    best=j
            choices.insert(pos,choices.pop(best))
        return choices,1+len(picks)

    @staticmethod
    def apply(routes,choice):
        _,rid,new,_,_=choice
        if rid is None:
            routes.append(new.route)
        else:
            routes[rid]=new.route

    def future_value(self,routes,choice,future):
        alternative=routes.copy()
        self.apply(alternative,choice)
        total=choice[0]
        for node in future:
            options,calls=self.options(int(node),alternative,False)
            self.counter_prices+=calls
            self.apply(alternative,options[0])
            total+=options[0][0]
        return total

    def state(self,i,choice,future):
        gain,rid,route,u,v=choice
        nodes,t=self.nodes,self.task
        ids=np.array(route.route)
        cap=t.c["routing"]["capacity_kg"]
        q=nodes[ids,3].sum()
        closest=self.d[np.ix_(future,ids)].min(axis=1)
        residual=cap-q
        overlap=np.maximum(0.,np.minimum(route.returned,nodes[future,5])-np.maximum(route.departure,nodes[future,4]))
        f=[rid is None,len(ids)/32,residual/cap,route.min_quality,
           (route.returned-route.departure)/t.model.max_age,
           sum(s["wait"] for s in route.stops)/t.model.max_age,route.departure/nodes[0,5],
           route.distance/(1+self.d[0,i]),closest.min(),closest.mean(),
           np.mean(nodes[future,3]<=residual+1e-7),overlap.mean()/t.model.max_age,
           u==0,v==0,self.d[u,i],self.d[i,v]]
        h=[]
        if self.prior is not None:
            prior=self.prior
            anchor=prior.coordinates[i]
            sorted_scores=np.sort(prior.edge[anchor])
            for node in (u,v):
                vert=prior.coordinates[node]
                known=anchor>=0 and node!=0 and vert>=0
                value=np.searchsorted(sorted_scores,prior.edge[anchor,vert])/len(sorted_scores) if known else 0.
                h.extend((value,known))
        return np.asarray(f,dtype=float),np.asarray(h,dtype=float)

    def build(self):
        t,nodes=self.task,self.nodes
        n=t.row["N"]
        due=nodes[1:,5]-self.d[0,1:]/t.c["routing"]["speed_km_per_min"]
        order=np.lexsort((nodes[1:,0],-self.d[0,1:],due))+1
        routes=[]
        visible=np.zeros(n+1,bool)
        visible[0]=True
        for step,customer in enumerate(order):
            i=int(customer)
            if self.prior is not None and step%16==0:
                self.prior.refresh(self.d,order[step:step+16],routes,visible)
            choices,calls=self.options(i,routes,True)
            self.prices+=calls
            best=choices[0]
            future=order[step+1:step+9]
            scale=max(25.,.02*t.model.price*nodes[i,3])
            if len(future) and len(choices)>1 and best[0]-choices[1][0]<=scale:
                self.decisions+=1
                alt=choices[1]
                gap=alt[0]-best[0]
                check_now=self.mode=="oracle" or (self.mode=="chosen" and i in self.nominated)
                teacher=check_now or (self.mode=="collect" and step%3==0)
                if teacher:
                    self.executed+=1
                    truth=self.future_value(routes,alt,future)-self.future_value(routes,best,future)
                if (teacher and self.mode=="collect") or self.params is not None or self.mode=="nominate":
                    f0,h0=self.state(i,best,future)
                    f1,h1=self.state(i,alt,future)
                    x=np.r_[gap/scale,f0,f1-f0,h0,h1-h0]
                    if self.mode=="collect":
                        self.labels.append((step,scale,gap,truth,x))
                    elif self.mode=="nominate":
                        self.labels.append((i,gap/scale,x))
                swap=check_now and truth>.0000001
                if self.params is not None:
                    swap=gap+scale*predict(x[None,:],self.params)[0]>1e-7
                if swap:
                    best=alt
                    self.switched+=1
            self.apply(routes,best)
            visible[i]=True
        schedule.cache_clear()
        return tuple(routes)

def portfolio(task,distance,arm,seed,model=None,params=None):
    first=Constructor(task,distance,"nominate",model)
    routes=first.build()
    ids=np.asarray([x[0] for x in first.labels])
    if arm=="random":
        order=np.random.default_rng(seed).permutation(len(ids))
    elif arm=="ties":
        order=np.argsort(-np.asarray([x[1] for x in first.labels]),kind="stable")
    else:
        x=np.stack([r[2] for r in first.labels])
        order=np.argsort(-predict(x,params),kind="stable")
    nominated=set(ids[order[:64]].tolist())
    second=Constructor(task,distance,"chosen",nominated=nominated)
    additional=second.build()
    retained=task.evaluate(additional)["net_benefit_U"]>task.evaluate(routes)["net_benefit_U"]+1e-7
    return (additional if retained else routes),dict(candidates=first.prices+second.prices,
             counterfactual_prices=second.counter_prices,nominated=len(nominated),changed=second.switched,
             executed=second.executed,retained_second=retained,heatmap_s=first.prior.seconds if first.prior else 0.)


