"""Cold-chain adaptation of the authors' pretrained VRPTW100 destroy policy."""
from pathlib import Path
from types import SimpleNamespace
import math
import sys
import time

import numpy as np
import torch

HERE=Path(__file__).resolve().parent
src=HERE/"sources/nds_vrptw100/src"
sys.path.insert(0,str(src))
from model import Model
from seed_sampler import SeedVectorSampler


class Destroy:
    def __init__(self):
        checkpoint=torch.load(src.parent/"models/vrptw_100/checkpoint-2000.pt",map_location="cpu",weights_only=False)
        params=checkpoint["model_params"]
        if params["problem"]!="vrptw" or checkpoint["env_params"]["num_nodes_to_remove"]!=15:
            raise ValueError("Expected the VRPTW100 destroy-15 policy")
        self.net=Model(**params)
        self.net.load_state_dict(checkpoint["model_state_dict"],strict=True)
        self.net.eval()
        self.latent=SeedVectorSampler(params["z_dim"],torch.device("cpu"))

    @staticmethod
    def features(task):
        nodes=np.asarray(task.ins["nodes"],dtype=np.float32)
        xy=nodes[:,1:3]
        span=max(float(np.ptp(xy,axis=0).max()),1.)
        coords=torch.from_numpy((xy-xy.min(axis=0))/span)[None]
        return SimpleNamespace(depot_xy=coords[:,:1],node_xy=coords[:,1:],
                               node_demand=torch.from_numpy(nodes[None,1:,3]/20000),
                               node_tw=torch.from_numpy(nodes[None,1:,4:6]/span))

    @torch.no_grad()
    def masks(self,feat,routes):
        index=np.empty((1,100),np.int64);adj=np.empty((1,100,2),np.int64)
        for j,route in enumerate(routes):
            r=(0,*route,0)
            for i,node in enumerate(r[1:-1],1):
                index[0,node-1]=j;adj[0,node-1]=(r[i-1],r[i+1])
        k=5
        reset=SimpleNamespace(problem_feat=feat,neighbours=torch.from_numpy(adj),tour_index=torch.from_numpy(index))
        self.net.pre_forward(reset,self.latent.sample(1,k))
        batch=torch.zeros((1,k),dtype=torch.long); roll=torch.arange(k)[None,:]
        blocked=torch.zeros((1,k,101));blocked[:,:,0]=-torch.inf
        state=SimpleNamespace(BATCH_IDX=batch,ROLLOUT_IDX=roll,current_node=None,ninf_mask=blocked)
        actions=[]
        for _ in range(15):
            selected,_,_=self.net(state,1.)
            actions.append(selected)
            blocked[batch,roll,selected]=-torch.inf
            state.current_node=selected
        return torch.stack(actions,dim=-1)[0].tolist()


def search(policy,task,clock,seed):
    from profit_search import BudgetExpired,check_time,insertion_options,remove_customers
    current=clock.initialize()
    value=clock.initial_score["net_benefit_U"]
    rng=np.random.default_rng(seed)
    features=policy.features(task)
    steps=proposals=0
    try:
        while time.perf_counter()<clock.deadline:
            best=None
            for mask in policy.masks(features,current):
                check_time(clock.deadline)
                routes=list(remove_customers(current,mask))
                for node in mask:
                    option=insertion_options(task,routes,node,deadline=clock.deadline)[0]
                    _,idx,_,new=option
                    if idx==len(routes):routes.append(new)
                    else:routes[idx]=new
                routes=tuple(routes)
                score=task.evaluate(routes)["net_benefit_U"]
                proposals+=1
                if best is None or score>best[0]:best=(score,routes)
                if score>clock.events[-1]["score"]["net_benefit_U"]+1e-7:
                    clock.offer(routes,proposals)
            steps+=1
            score,routes=best
            initial_loss=max(1.,clock.initial_score["equivalent_loss_cost_U"])
            temp=.1*(.001/.1)**min(1.,clock.elapsed()/clock.seconds)
            if score>=value or rng.random()<math.exp((score-value)/(temp*initial_loss/15)):
                current,value=routes,score
    except BudgetExpired:
        pass
    return clock.finish("NDS-Econ",steps,learned_proposals=proposals)
