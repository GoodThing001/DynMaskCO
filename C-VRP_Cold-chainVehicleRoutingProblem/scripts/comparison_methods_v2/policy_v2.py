"""Versioned extension of v1: additive CaDA mask and exact ACO path bridge.

Author files and every v1 byte remain unchanged. v1 checkpoints can be loaded
for diagnostics only: different semantics are not an exact continuation.
"""
import importlib.util
import math
from pathlib import Path
import sys
import torch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from project_paths import configure_imports,EXTENSION_ROOT as EXT
configure_imports(('comparison_methods_v2','comparison_methods','static_profit'))
spec=importlib.util.spec_from_file_location('comparison_v1_parent',EXT/'scripts/comparison_methods/construct_policies.py')
parent=importlib.util.module_from_spec(spec);spec.loader.exec_module(parent)

def additive_mask(allowed):
    if allowed.dtype!=torch.bool or not allowed.any(-1).all():raise ValueError('Nonempty boolean allowed masks required')
    return torch.zeros_like(allowed,dtype=torch.float32).masked_fill(~allowed,-torch.inf)

def complete_paths(routes,device):
    """Variable-length per-ant paths: no padding, no invented depot loops."""
    out=[]
    for solution in routes:
        path=[0]
        for route in solution:
            if not route:raise ValueError('Empty vehicle route cannot be deposited')
            path.extend(int(i) for i in route);path.append(0)
        if any(a==b==0 for a,b in zip(path,path[1:])):raise ValueError('False 0->0 edge')
        out.append(torch.tensor(path,dtype=torch.long,device=device))
    return out

class Policy(parent.Policy):
    version='frozen-construct-v2'
    def log_probs(self,states,allowed):
        if self.method=='AttentionModel':
            original=self.net._one_to_many_logits
            def capture(*args,**kwargs):
                answer=original(*args,**kwargs);values=answer[0].detach();valid=torch.isfinite(values)
                ratio=values[valid]/self.net.tanh_clipping
                self.last_decoder_diagnostic=dict(tanh_clipping=self.net.tanh_clipping,
                    tanh_saturation_fraction=float((ratio.abs()>.995).float().mean()),
                    raw_abs_mean=float(ratio.clamp(-.999999,.999999).atanh().abs().mean()),
                    estimation='inverse native clipped logits; no logits changed')
                return answer
            self.net._one_to_many_logits=capture
            try:return super().log_probs(states,allowed)
            finally:self.net._one_to_many_logits=original
        if self.method=='RouteFinder':
            original=self.net.decoder.forward
            def capture(*args,**kwargs):
                answer=original(*args,**kwargs);raw,mask=answer
                self.last_decoder_diagnostic=dict(raw_abs_mean=float(raw.detach()[mask].abs().mean()),
                    tanh_clipping=0,tanh_saturation_fraction=None,
                    unclipped_abs_over_3_fraction=float((raw.detach()[mask].abs()>3).float().mean()),
                    identity='native RL4CO autoregressive default tanh_clipping=0; preserved')
                return answer
            self.net.decoder.forward=capture
            try:return super().log_probs(states,allowed)
            finally:self.net.decoder.forward=original
        if self.method!='CaDA':return super().log_probs(states,allowed)
        count=len(states);d=self.net.decoder;m=self.native
        indices=torch.tensor([s.previous for s in states],device=self.device)
        dynamics=torch.tensor([s.dynamics() for s in states],dtype=torch.float32,device=self.device)
        last=self.encoded[:,indices]
        context=torch.cat([last,torch.stack([1-dynamics[:,0],torch.ones(count,device=self.device),
            dynamics[:,1],dynamics[:,2],torch.zeros(count,device=self.device)],-1)[None]],-1)
        query=m.reshape_by_heads(d.Wq_last(context),head_num=8)
        valid=torch.as_tensor(allowed,dtype=torch.bool,device=self.device)
        mask=additive_mask(valid)[None]
        # Call the author's original MHA with its documented additive interface.
        glimpse=m.multi_head_attention(query,self.fixed.glimpse_key,self.fixed.glimpse_val,mask)
        raw=(d.multi_head_combine(glimpse)@self.fixed.logit_key)[0]/d.model_params['sqrt_embedding_dim']
        logits=raw.tanh()*d.model_params['logit_clipping']
        logits=logits.masked_fill(~valid,-torch.inf)
        self.last_decoder_diagnostic=dict(raw_abs_mean=float(raw.detach().abs().mean()),
            tanh_saturation_fraction=float((raw.detach().abs()>3).float().mean()),
            glimpse_mask_dtype=str(mask.dtype),illegal_glimpse_keys_excluded=True)
        return logits.log_softmax(-1)

    @torch.no_grad()
    def update_pheromone(self,routes,scores):
        if self.method!='DeepACO':raise ValueError('Real ACO bridge is DeepACO-only')
        aco=self.aco
        if aco.min_max or aco.adaptive:raise ValueError('This bridge is registered for native basic ACO only')
        paths=complete_paths(routes,self.device)
        costs=torch.tensor([s['equivalent_loss_cost_U'] for s in scores],device=self.device)
        if not torch.isfinite(costs).all() or not (costs>0).all():raise ValueError('Positive full-profit equivalent costs required')
        old_decay,old_n=aco.decay,aco.n_ants
        aco.pheromone=aco.pheromone*old_decay
        # One original update per variable-length ant, evaporation exactly once.
        # In a mandatory once-only solution every real directed arc is unique
        # within an ant, so upstream indexed += has the correct multiplicity.
        indices=[int(costs.argmin())] if aco.elitist else range(len(paths))
        try:
            aco.decay=1.;aco.n_ants=1
            for i in indices:aco.update_pheronome(paths[i][:,None],costs[i:i+1])
        finally:aco.decay=old_decay;aco.n_ants=old_n
        return [p.detach().cpu().tolist() for p in paths]
