"""Cost-aware ranking of candidate gaps on an independently constructed prefix."""
from functools import lru_cache
import numpy as np
from native_size import specialize
import construct


@lru_cache(maxsize=4096)
def schedule(task, route):
    r = task.route(route)
    stops = r.stops
    qty = [task.ins["nodes"][i][3] for i in route]
    return (r.departure,r.returned,np.array([r.departure,*[s["completion"] for s in stops]]),
            np.array([*[s["start"] for s in stops],r.returned]),np.r_[np.cumsum(qty[::-1])[::-1],0.])


def features(task,distance,customer,routes,slots,ranked,prior):
    v = np.asarray([slots[k] for k in ranked])
    rid,pos,before,after = v.T
    node = np.asarray(task.ins["nodes"])
    q,early,late,service = node[customer,3:]
    speed,cap = (task.c["routing"][k] for k in ("speed_km_per_min","capacity_kg"))
    before_t,after_t,left,qtotal,depart = np.empty((5,len(rid)))
    for key in np.unique(rid):
        mask = rid==key
        dp,ret,previous,following,suffix = schedule(task,routes[key])
        j = pos[mask]
        before_t[mask],after_t[mask],left[mask],qtotal[mask],depart[mask] = previous[j],following[j],suffix[j],suffix[0],dp
    leg1,leg2 = distance[before,customer],distance[customer,after]
    detour = leg1+leg2-distance[before,after]
    start = np.maximum(early,before_t+leg1/speed)
    delay = np.maximum(0., start+service+leg2/speed-after_t)
    age = start+service-depart
    m=task.model
    estimate = (task.c["money"]["distance_U_per_km"]*detour + m.cold*delay +
                m.price*m.rate*(q*age+left*delay))
    time_excess = np.maximum(0.,start-late)
    overflow = np.maximum(0.,(qtotal+q-cap)/cap)
    analytic = estimate + (m.cold+q*m.rate*m.price)*time_excess + (1.e6*overflow)
    values = [detour,leg1,leg2,distance[0,customer],q/cap,qtotal/cap,left/cap,age/m.max_age,
              delay/m.max_age,(late-start)/m.max_age,(after_t-before_t)/m.max_age,
              (qtotal+q)/cap, (before==0), (after==0),estimate,analytic]
    if prior is not None:
        anchor=prior.coordinates[customer]
        for vertex in (before,after):
            local=prior.coordinates[vertex]
            known=(anchor>=0)&(local>=0)&(vertex!=0)
            score=np.zeros(len(rid))
            if np.any(known):
                ordered=np.sort(prior.edge[anchor])
                score[known] = np.searchsorted(ordered,prior.edge[anchor,local[known]]) / len(ordered)
            values.extend([score,known])
    return np.column_stack(np.broadcast_arrays(*values)),analytic


def predict(x, params):
    k = len(params["mean"])
    a=np.clip((x[:,:k]-params["mean"])/params["scale"],-8,8)
    return (np.tanh(a@params["W"]+params["h"])@params["v"]+params["b"]).ravel()


class Ranking:
    def __init__(self,mode,params=None):
        self.mode=mode
        self.params=params
        self.records=[]

    def choose(self,task,distance,i,routes,values,slots,ranked,limit,prior,singleton):
        pool=np.asarray(ranked[:48])
        x,analytic=features(task,distance,i,routes,slots,pool,prior)
        if self.mode=="collect":
            gains=[]
            for k in pool:
                rid,pos,_,_=slots[k]
                route=routes[rid]
                result=task.route(route[:pos]+(i,)+route[pos:])
                gains.append(max(0.,result.net_benefit-values[rid]-singleton.net_benefit) if result.feasible else 0.)
            self.records.append((i,x.astype(np.float32),np.asarray(gains),limit))
            return list(pool[:limit])
        if limit<=6:
            return list(pool[:limit])
        priority=-analytic if self.mode=="analytic" else predict(x,self.params)
        extra=np.argsort(-priority[6:],kind="stable")[:limit-6]+6
        return list(np.r_[pool[:6],pool[extra]])

    def constructor(self):
        needle="            learned_gain, best_route, best_result, best_slot, valid = price_slots("
        hook=("            pick = rank_gaps(task, distance, i, routes, values, slots, ranked, limit, prior, singleton)\n"+
              "            from_model = set(pick).difference(geometric)\n"+needle)
        return specialize(construct.economic,[(needle,hook)],dict(construct.economic.__globals__,rank_gaps=self.choose))
