"""Use real pinned author networks. Imports are isolated by method/process."""
import importlib.util
import sys
from pathlib import Path
from types import SimpleNamespace
import torch
from torch import nn

from project_paths import WORKSPACE_ROOT as ROOT
from frozen_construct import features


PARAMS=dict(embedding_dim=128,sqrt_embedding_dim=128**.5,encoder_layer_num=6,
    qkv_dim=16,head_num=8,logit_clipping=10,ff_hidden_dim=512,eval_type='softmax')


def source_module(name,path):
    spec=importlib.util.spec_from_file_location(name,path)
    module=importlib.util.module_from_spec(spec);sys.modules[name]=module
    spec.loader.exec_module(module)
    return module


class Policy(nn.Module):
    def __init__(self,method,device):
        super().__init__();self.method=method;self.device=device
        self.source=ROOT/'CC_Compare/models'/method
        # Extra frozen business features use an explicit, trained residual,
        # without changing one byte of the author encoder/decoder.
        self.business_embed=nn.Linear(5,128,bias=False)
        self.dynamic_embed=nn.Linear(2,128,bias=False)
        if method=='AttentionModel':
            sys.path.insert(0,str(self.source))
            from nets.attention_model import AttentionModel
            self.net=AttentionModel(128,128,SimpleNamespace(NAME='cvrp',VEHICLE_CAPACITY=1.),
                n_encode_layers=3,normalization='instance')
        elif method=='POMO':
            m=source_module('pomo_native',self.source/'NEW_py_ver/CVRP/POMO/CVRPModel.py')
            self.net=m.CVRPModel(**PARAMS)
        elif method=='CaDA':
            sys.path.insert(0,str(self.source))
            m=source_module('cada_native',self.source/'100/model.py');self.native=m
            self.net=m.VRPModel(SimpleNamespace(model_params=dict(PARAMS,ffd='siglu',norm_type='rms',use_sparse='topk')))
            # Explicit quality constraint prompt, retained dual attention.
            self.net.prompt_net.model[0]=nn.Linear(7,128,bias=False)
        elif method=='DeepACO':
            self.native=source_module('deepaco_native_net',self.source/'cvrp/net.py')
            self.aco_native=source_module('deepaco_native_aco',self.source/'cvrp/aco.py')
            self.net=self.native.Net()
            self.business_embed=nn.Linear(5,1,bias=False)
            self.dynamic_embed=None
        elif method=='RouteFinder':
            sys.path.insert(0,str(self.source))
            from routefinder.models.policy import RouteFinderPolicy
            self.net=RouteFinderPolicy()
        elif method=='CaR':
            sys.path.insert(0,str(self.source))
            m=source_module('car_native_model',self.source/'models/SINGLEModel.py');self.native=m
            self.car_env=source_module('car_native_env',self.source/'envs/CVRPEnv.py')
            params=dict(PARAMS,problem='CVRP',problem_size=100,norm='instance',norm_loc='norm_last',
                unified_encoder=True,unified_decoder=False,improvement_only=False,improve_steps=1,
                improvement_method='rm_n_insert',supplement_feature_dim=5,with_infsb_feature=True,
                aspect_num=2,with_RNN=True,with_explore_stat_feature=True,k_max=4,rm_num=1,
                impr_encoder_start_idx=0,dual_decoder=False,pip_decoder=False,gumbel=False,
                clean_cache=False,n2s_decoder=False,tw_normalize=False,extra_feature=False,device=device,
                use_fast_attention=False)
            self.net=m.SINGLEModel(**params)
            self.net.kopt_decoder.init_parameters()
        else:raise ValueError('No policy implementation: '+method)
        self.to(device)

    def encode(self,task):
        f=features(task,torch,self.device)
        business=torch.cat([f['time_windows'],f['service_time'][...,None],
            torch.full_like(f['service_time'][...,None],task.model.rate*1440),
            torch.full_like(f['service_time'][...,None],task.model.minimum)],-1)
        self.f=f
        if self.method=='AttentionModel':
            init=self.net._init_embed(dict(f,depot=f['depot'][:,0]))+self.business_embed(business)
            self.encoded=self.net.embedder(init)[0]
            self.fixed=self.net._precompute(self.encoded)
        elif self.method=='POMO':
            node=torch.cat([f['loc'],f['demand'][...,None]],-1)
            # Original six-layer POMO encoder plus business residual at output.
            self.encoded=self.net.encoder(f['depot'],node)+self.business_embed(business)
            self.net.decoder.set_kv(self.encoded)
        elif self.method=='CaDA':
            from tensordict import TensorDict
            td=TensorDict(f,batch_size=[1],device=self.device)
            prompt_in=torch.cat([f['p_s_tag'],torch.tensor([[task.model.rate*1440,task.model.minimum]],device=self.device)],-1)
            prompt=self.net.prompt_net.model(prompt_in)[:,None]
            self.encoded=self.net.encoder(td,prompt)+self.business_embed(business)
            m=self.native;d=self.net.decoder
            self.fixed=m.PrecomputedCache(self.encoded,m.reshape_by_heads(d.Wk(self.encoded),8),
                m.reshape_by_heads(d.Wv(self.encoded),8),self.encoded.transpose(1,2))
        elif self.method=='DeepACO':
            from torch_geometric.data import Data
            # Complete directed graph of original nodes; no synthetic customers.
            ij=torch.cartesian_prod(torch.arange(101,device=self.device),torch.arange(101,device=self.device)).T
            x=f['demand_linehaul'].T+self.business_embed(business[0])
            d=torch.tensor(task.ins['distance'],dtype=torch.float32,device=self.device)
            pyg=Data(x=x,edge_index=ij,edge_attr=(d[ij[0],ij[1]]/1440)[:,None])
            heu=self.net.reshape(pyg,self.net(pyg)).clamp_min(1e-9)
            self.aco=self.aco_native.ACO(d.clamp_min(1e-6),f['demand_linehaul'][0],
                n_ants=4,heuristic=heu,capacity=1,device=self.device)
            self.encoded=heu
        elif self.method=='RouteFinder':
            from tensordict import TensorDict
            self.td=TensorDict(f,batch_size=[1],device=self.device)
            self.encoded=self.net.encoder(self.td)[0]+self.business_embed(business)
            self.fixed=self.net.decoder._precompute_cache(self.encoded)
        elif self.method=='CaR':
            self.net.pre_forward(SimpleNamespace(depot_xy=f['depot'],node_xy=f['loc'],node_demand=f['demand']))
            self.encoded=self.net.encoded_nodes+self.business_embed(business)
            self.net.decoder.set_kv(self.encoded)
        return self.encoded

    def log_probs(self,states,allowed):
        count=len(states)
        previous=torch.tensor([[s.previous for s in states]],device=self.device)
        dynamic=torch.tensor([s.dynamics() for s in states],dtype=torch.float32,device=self.device)
        mask=torch.as_tensor(allowed,dtype=torch.bool,device=self.device)
        ninf=torch.where(mask,0.,-torch.inf)[None]
        if self.method=='DeepACO':
            prev=previous[0]
            prob=self.aco.pheromone[prev]**self.aco.alpha*self.aco.heuristic[prev]**self.aco.beta
            return torch.log_softmax(prob.clamp_min(1e-12).log().masked_fill(~mask,-torch.inf),-1)
        if self.method=='AttentionModel':
            st=SimpleNamespace(get_current_node=lambda:previous,
                used_capacity=dynamic[:,0][None],get_mask=lambda:~mask[None])
            # Original attention glimpse, pointer and graph context.
            query=self.fixed.context_node_projected+self.net.project_step_context(
                self.net._get_parallel_step_context(self.encoded,st))
            query=query+self.dynamic_embed(dynamic[:,[1,3]])[None]
            logits,_=self.net._one_to_many_logits(query,self.fixed.glimpse_key,self.fixed.glimpse_val,self.fixed.logit_key,~mask[None])
            return torch.log_softmax(logits[0],-1)
        if self.method=='POMO':
            last=self.encoded[:,previous[0]]+self.dynamic_embed(dynamic[:,[1,3]])[None]
            return self.net.decoder(last,1-dynamic[:,0][None],ninf)[0].clamp_min(1e-30).log().masked_fill(~mask,-torch.inf)
        if self.method=='CaR':
            last=self.encoded[:,previous[0]]+self.dynamic_embed(dynamic[:,[1,3]])[None]
            probs=self.net.decoder(last,(1-dynamic[:,0])[None,:,None],ninf)
            return probs[0].clamp_min(1e-30).log().masked_fill(~mask,-torch.inf)
        if self.method=='CaDA':
            from tensordict import TensorDict
            f=self.f
            td=TensorDict(dict(current_node=previous[0],vehicle_capacity=torch.ones(count,1,device=self.device),
                used_capacity_linehaul=dynamic[:,0:1],used_capacity_backhaul=torch.zeros(count,1,device=self.device),
                current_time=dynamic[:,1:2],current_route_length=dynamic[:,2:3],open_route=torch.zeros(count,1,device=self.device),
                action_mask=mask),batch_size=[count])
            # Native decoder receives the complete hard mask. Quality age is
            # represented by current_time; the quality prompt conditions encoder.
            return self.net.decoder(td,self.fixed,count)[0]
        if self.method=='RouteFinder':
            from tensordict import TensorDict
            td=self.td.expand(count).clone()
            td.update(dict(current_node=previous[0],used_capacity_linehaul=dynamic[:,0:1],
                used_capacity_backhaul=torch.zeros(count,1,device=self.device),current_time=dynamic[:,1:2],
                current_route_length=dynamic[:,2:3],action_mask=mask))
            # RL4CO decoder cache is expanded per rollout by num_starts.
            logits,valid=self.net.decoder(td,self.fixed,num_starts=count)
            return torch.log_softmax(logits.masked_fill(~valid,-torch.inf),-1)
        raise AssertionError(self.method)

    def improve(self,task,routes,*,teacher=False):
        """CaR's AUTHOR rm_n_insert decoder and transition, full-profit gate.

        Empty native depot nodes represent spare vehicles, not new customers.
        Distance-only native costs supply no reward or acceptance decision.
        """
        if self.method!='CaR':raise ValueError('native improvement only for CaR')
        f=features(task,torch,self.device)
        env=self.car_env.CVRPEnv(problem_size=100,pomo_size=1,k_max=4,device=self.device)
        env.load_problems(1,1,problems=(f['depot'],f['loc'],f['demand']))
        env.reset()
        # A fixed pool of 100 depot copies keeps the true K <= 100 bound.
        sequence=[]
        for k,route in enumerate(routes):sequence.extend([k]+[int(i)+99 for i in route])
        sequence.extend(range(len(routes),100))
        if sorted(sequence)!=list(range(200)):raise ValueError('native linked-list encoding coverage')
        rec=torch.empty(1,200,dtype=torch.long,device=self.device)
        for a,b in zip(sequence,sequence[1:]+sequence[:1]):rec[0,a]=b
        _,context,_,_=env.get_costs(rec,get_context=True)
        context2=torch.zeros(1,9,device=self.device)
        # Supplement transport features in the two feasibility-indicator slots.
        original=env.get_dynamic_feature
        def dynamic(ctx,with_infsb_feature,tw_normalize=False):
            visited,depot,node=original(ctx,with_infsb_feature,tw_normalize)
            node=node.clone()
            for route in routes:
                rr=task.route(tuple(route))
                for stop in rr.stops:
                    i=stop['customer']-1
                    node[:,i,-2]=(stop['completion']-rr.departure)/1440
                    node[:,i,-1]=(stop['quality']-task.model.minimum)/(1-task.model.minimum)
            return visited,depot,node
        env.get_dynamic_feature=dynamic
        fixed=None
        if teacher:
            # Full-profit training teacher; no validation routes or schedules.
            import numpy as np
            rng=np.random.default_rng(1000+int(task.ins['sha256'][:8],16))
            best=task.evaluate(routes,audit=True)['net_benefit_U'];best_action=None
            for _ in range(128):
                remove=int(rng.integers(100,200));insert=int(rng.integers(0,200))
                pos=sequence.index(remove)
                if insert in (remove,sequence[pos-1]):continue
                trial=[i for i in sequence if i!=remove];trial.insert(trial.index(insert),remove)
                z=trial.index(0);trial=trial[z:]+trial[:z]
                tr=[];part=[]
                for i in trial:
                    if i<100:
                        if part:tr.append(tuple(part));part=[]
                    else:part.append(i-99)
                if part:tr.append(tuple(part))
                try:value=task.evaluate(tr)['net_benefit_U']
                except ValueError:continue
                if value>best+1e-7:best=value;best_action=[remove,insert]
            if best_action is not None:fixed=torch.tensor([best_action],device=self.device)
        action,ll,_=self.net((env,rec,context,context2,None),solver='improvement',fixed_action=fixed)
        next_rec=env.rm_n_insert(rec,action,insert_before=True)
        out=[];current=[];seen=set();node=0
        for _ in range(200):
            if node in seen:raise ValueError('native improvement disconnected cycle')
            seen.add(node)
            if node<100:
                if current:out.append(tuple(current));current=[]
            else:current.append(node-99)
            node=int(next_rec[0,node])
        if current:out.append(tuple(current))
        if node!=0:raise ValueError('native improvement fails cycle closure')
        try:score=task.evaluate(out,audit=True)
        except ValueError as e:
            self.last_improvement_metadata=dict(action=action.detach().cpu().tolist(),reason=str(e),
                violations=[dict(route=list(r),reason=task.route(tuple(r)).reason) for r in out if not task.route(tuple(r)).feasible])
            return None,None,ll
        self.last_improvement_metadata=dict(action=action.detach().cpu().tolist(),feasible=True)
        return tuple(out),score,ll
