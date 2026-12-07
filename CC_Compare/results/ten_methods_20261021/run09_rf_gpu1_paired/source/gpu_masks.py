"""Float64 batched transcription of frozen PublicationModel.route feasibility.

This computes action masks only. All selected prefixes and completed routes
are still checked by the unchanged independent CPU publication evaluator.
"""
import torch

EPS=1e-7

class MaskOracle:
    def __init__(self,task,device):
        self.task=task;self.device=device
        self.nodes=torch.tensor(task.ins['nodes'],dtype=torch.float64,device=device)
        self.distance=torch.tensor(task.ins['distance'],dtype=torch.float64,device=device)
        self.speed=task.c['routing']['speed_km_per_min'];self.capacity=task.c['routing']['capacity_kg']

    @torch.no_grad()
    def allowed(self,states):
        size=len(states);lengths=torch.tensor([len(s.current) for s in states],device=self.device)
        width=max(len(s.current) for s in states)+1
        prefix=torch.tensor([list(s.current)+[0]*(width-len(s.current)) for s in states],dtype=torch.long,device=self.device)
        paths=prefix[:,None,:].expand(size,101,width).clone()
        candidates=torch.arange(101,device=self.device)[None,:,None].expand(size,101,1)
        paths.scatter_(2,lengths[:,None,None].expand(size,101,1),candidates)
        active=torch.arange(width,device=self.device)[None,None,:]<=lengths[:,None,None]
        previous=torch.cat([torch.zeros_like(paths[:,:,:1]),paths[:,:,:-1]],-1)
        travel=self.distance[previous,paths]/self.speed
        service=self.nodes[paths,6]
        increments=travel+torch.cat([torch.zeros_like(service[:,:,:1]),service[:,:,:-1]],-1)
        prefix_start=increments.cumsum(-1)
        due=self.nodes[paths,5];ready=self.nodes[paths,4]
        latest=torch.where(active,due-prefix_start,torch.inf).amin(-1)
        last=paths.gather(2,lengths[:,None,None].expand(size,101,1)).squeeze(-1)
        no_wait_completion=(prefix_start+service).gather(2,lengths[:,None,None].expand(size,101,1)).squeeze(-1)
        returning=self.distance[last,0]/self.speed
        latest=torch.minimum(latest,self.nodes[0,5]-no_wait_completion-returning)
        latest=torch.minimum(latest,self.nodes[0,5])
        # start_i = prefix_i + max(departure, max_{j<=i}(ready_j-prefix_j)).
        # This is exactly the original sequential continuous-wait recurrence.
        wait_floor=torch.where(active,ready-prefix_start,-torch.inf).cummax(-1).values
        start=prefix_start+torch.maximum(latest[:,:,None],wait_floor)
        completion=start+service
        quality=1-self.task.model.rate*(completion-latest[:,:,None])
        valid_windows=((start<=due+EPS)|~active).all(-1)
        valid_quality=((quality>=self.task.model.minimum-EPS)|~active).all(-1)
        load=torch.where(active,self.nodes[paths,3],0).sum(-1)
        returned=completion.gather(2,lengths[:,None,None].expand(size,101,1)).squeeze(-1)+returning
        valid=(load<=self.capacity+EPS)&(latest>=self.nodes[0,4]-EPS)&valid_windows&valid_quality&(returned<=self.nodes[0,5]+EPS)
        remaining=torch.zeros((size,101),dtype=torch.bool,device=self.device)
        for k,state in enumerate(states):
            remaining[k,list(sorted(state.remaining))]=True
        valid&=remaining
        valid[:,0]=torch.tensor([bool(s.current) for s in states],device=self.device)
        done=torch.tensor([s.done for s in states],device=self.device)
        valid[done]=False;valid[done,0]=True
        return valid
