"""Float64 residual policy over the current strict insertion support."""
import json
import math
from pathlib import Path
import numpy as np

from profit_search import InsertionIndex,check_time

KEYS=('w1','b1','w2','b2')


def initialize(seed):
    rng=np.random.default_rng(seed)
    return dict(w1=rng.normal(0,np.sqrt(2/(24+32)),(24,32)).astype(np.float64),
        b1=np.zeros(32,np.float64),w2=np.zeros(32,np.float64),b2=np.zeros(1,np.float64))


def forward(p,x):
    x=np.asarray(x,dtype=np.float64)
    hidden=np.tanh(x@p['w1']+p['b1']);z=hidden@p['w2']+p['b2'][0]
    residual=np.tanh(z);logits=4*x[:,7]+8*residual
    shifted=logits-logits.max();logp=shifted-np.log(np.exp(shifted).sum())
    return np.exp(logp),logp,(x,hidden,residual)


def step_gradient(p,cache,prob,index,advantage):
    x,hidden,residual=cache
    dlogit=prob.copy();dlogit[index]-=1;dlogit*=advantage
    dz=dlogit*8*(1-residual**2)
    dh=dz[:,None]*p['w2'][None,:]*(1-hidden**2)
    return dict(w1=x.T@dh,b1=dh.sum(axis=0),w2=hidden.T@dz,b2=np.array([dz.sum()]))


def sequence_loss_gradient(p,trajectories,advantages):
    gradients={k:np.zeros_like(p[k]) for k in KEYS};loss=0.
    for trajectory,adv in zip(trajectories,advantages):
        for step in trajectory:
            if 'cache' in step:prob,logp,cache=step['prob'],step['logp'],step['cache']
            else:prob,logp,cache=forward(p,step['x'])
            index=step['selected']
            loss-=float(adv)*float(logp[index])/len(trajectories)
            g=step_gradient(p,cache,prob,index,float(adv)/len(trajectories))
            for k in KEYS:gradients[k]+=g[k]
    return float(loss),gradients


def adam_state(p):
    return dict(step=0,m={k:np.zeros_like(p[k]) for k in KEYS},v={k:np.zeros_like(p[k]) for k in KEYS})


def adam_update(p,state,gradient):
    norm=float(np.sqrt(sum(np.sum(g*g) for g in gradient.values())))
    clip=min(1.,1/max(norm,1e-30));state['step']+=1;t=state['step']
    for k in KEYS:
        g=gradient[k]*clip;state['m'][k]=.9*state['m'][k]+.1*g
        state['v'][k]=.999*state['v'][k]+.001*g*g
        p[k]-=1e-3*(state['m'][k]/(1-.9**t))/(np.sqrt(state['v'][k]/(1-.999**t))+1e-8)
    if not math.isfinite(norm) or not all(np.isfinite(p[k]).all() for k in KEYS):raise FloatingPointError('nonfinite policy update')
    return norm,clip


def shuffled_advantages(values):
    a=np.asarray(values,np.float64)
    if a.shape!=(8,):raise ValueError('eight balanced trajectories required')
    return a.reshape(4,2)[:,::-1].copy().reshape(8)


def checkpoint(path,p,state,metadata):
    arrays={k:p[k] for k in KEYS}
    arrays.update({'m_'+k:state['m'][k] for k in KEYS});arrays.update({'v_'+k:state['v'][k] for k in KEYS})
    arrays['metadata_utf8']=np.frombuffer(json.dumps(dict(metadata,updates=state['step'])).encode(),dtype=np.uint8)
    np.savez_compressed(path,**arrays)


def load_checkpoint(path):
    with np.load(path,allow_pickle=False) as data:
        meta=json.loads(data['metadata_utf8'].tobytes());p={k:data[k].copy() for k in KEYS}
        state=dict(step=meta['updates'],m={k:data['m_'+k].copy() for k in KEYS},v={k:data['v_'+k].copy() for k in KEYS})
    return p,state,meta


def support(task,routes,pending,heatmap,step,deadline,stats):
    index=InsertionIndex(task,routes,heatmap,8,deadline,stats,False);choices={};regrets={}
    for customer in sorted(pending):
        check_time(deadline);items=index.options(customer)
        if not items:raise ValueError('strict singleton support missing')
        choices[customer]=items[:2]
        regrets[customer]=items[0][0]-items[1][0] if len(items)>1 else items[0][0]
    ranking=sorted(pending,key=lambda u:(-regrets[u],u));rank={u:k for k,u in enumerate(ranking)};base=ranking[0]
    nodes=task.ins['nodes'];ready=nodes[0][4];horizon=nodes[0][5]-ready
    if horizon<=0:raise ValueError('positive original depot horizon required')
    actions=[];features=[]
    for customer in sorted(pending):
        row=nodes[customer];q=row[3]
        for choice_rank,(delta,rid,pos,new) in enumerate(choices[customer]):
            check_time(deadline);singleton=rid==len(routes);old=() if singleton else tuple(routes[rid])
            before=None if singleton else task.route(old);after=task.route(tuple(new))
            if not after.feasible:raise ValueError('action lost strict feasibility')
            a=old[pos-1] if pos else 0;b=old[pos] if pos<len(old) else 0
            old_loss=before.quality_loss_value if before else 0.
            old_distance=before.distance if before else 0.;old_cold=before.refrigeration_cost if before else 0.
            x=[(delta-task.model.price*q)/100,(old_loss-after.quality_loss_value)/100,
                (old_distance-after.distance)*task.c['money']['distance_U_per_km']/100,
                (old_cold-after.refrigeration_cost)/100,regrets[customer]/100,
                rank[customer]/max(1,len(pending)-1),choice_rank,int(customer==base and choice_rank==0),int(singleton),
                q/20000,sum(nodes[u][3] for u in old)/20000,len(old)/100,pos/(len(old)+1),
                len(pending)/10,step/10,len(routes)/100,
                (row[4]-ready)/horizon,(row[5]-ready)/horizon,row[6]/horizon,
                (nodes[a][4]-ready)/horizon,(nodes[a][5]-ready)/horizon,
                (nodes[b][4]-ready)/horizon,(nodes[b][5]-ready)/horizon,
                float(heatmap[a,customer]+heatmap[customer,b]-heatmap[a,b])/10]
            actions.append(dict(customer=int(customer),rid=int(rid),pos=int(pos),new_route=tuple(new),choice_rank=choice_rank,
                is_B=bool(customer==base and choice_rank==0)))
            features.append(x)
    result=np.asarray(features,np.float64)
    if result.shape!=(len(actions),24) or not np.isfinite(result).all():raise FloatingPointError('invalid action features')
    if sum(a['is_B'] for a in actions)!=1:raise ValueError('original regret2 action absent')
    return actions,result


def repair(task,partial,removed,heatmap,p,*,deadline=math.inf,uniforms=None,meter=None,record=None,training=False,policy_call=None):
    from action_calibration_search import Meter
    from experiment_scope import require_operation
    require_operation('train' if training else 'search')
    meter=meter or Meter();record={} if record is None else record
    routes=[tuple(r) for r in partial];pending=sorted(removed);trajectory=[];record['steps']=[];stats={}
    for step in range(len(pending)):
        check_time(deadline)
        with meter.timing('policy_support_features_inclusive_s'):
            actions,x=support(task,routes,pending,heatmap,step,deadline,stats)
        if policy_call:policy_call()
        with meter.timing('small_policy_inference_s'):prob,logp,cache=forward(p,x)
        meter.count['small_policy_inferences']+=1;meter.count['action_support_size_sum']+=len(actions)
        meter.count['policy_action_decisions']+=1
        selected=int(np.searchsorted(np.cumsum(prob),uniforms[step],side='right')) if training else int(np.argmax(logp))
        selected=min(selected,len(actions)-1);action=actions[selected]
        meter.count['actions_deviating_B']+=int(not action['is_B'])
        if action['rid']==len(routes):routes.append(action['new_route'])
        else:routes[action['rid']]=action['new_route']
        pending.remove(action['customer'])
        entry=dict(selected=selected,probabilities=prob.tolist(),selected_probability=float(prob[selected]),
            selected_log_probability=float(logp[selected]),action=action,support=actions)
        if training:entry['features']=x.tolist();trajectory.append(dict(x=x,selected=selected,prob=prob,logp=logp,cache=cache))
        record['steps'].append(entry)
    routes=tuple(routes);check_time(deadline);task.evaluate(routes)
    record.update(routes=routes,log_probability_sum=sum(s['selected_log_probability'] for s in record['steps']),strict_support_stats=stats)
    return routes,trajectory
