"""Author 100-customer networks decoded with the frozen cold-chain action mask."""
from pathlib import Path
from types import SimpleNamespace
import importlib.util
import os
import sys
import time

import numpy as np
import torch
from tensordict import TensorDict

from neural_mask_oracle import MaskOracle


def prepare(method, root):
    phase = Path(os.environ.get("RECENT5_ASSETS", Path(__file__).resolve().parent))
    directory = phase / "neural_assets" / method
    sys.path.insert(0, str(directory))
    native = None
    if method == "RouteFinder":
        from routefinder.models.policy import RouteFinderPolicy
        policy = RouteFinderPolicy(normalization="rms", encoder_use_prenorm=True,
                                   encoder_use_post_layers_norm=True,
                                   parallel_gated_kwargs={"mlp_activation": "silu"})
    elif method == "CaDA":
        spec = importlib.util.spec_from_file_location("cada_recent_native", directory / "100/model.py")
        native = importlib.util.module_from_spec(spec)
        sys.modules[spec.name] = native
        spec.loader.exec_module(native)
        params = dict(embedding_dim=128, sqrt_embedding_dim=128**.5, encoder_layer_num=6, qkv_dim=16,
                      head_num=8, logit_clipping=10, ff_hidden_dim=512, ffd="siglu",
                      norm_type="rms", use_sparse="topk")
        policy = native.VRPModel(SimpleNamespace(model_params=params))
    else:
        raise ValueError(method)
    weights = torch.load(directory / "policy.pt", map_location="cpu", weights_only=True)
    policy.load_state_dict(weights, strict=True)
    return SimpleNamespace(method=method, policy=policy.eval(), native=native)


def source_features(task, view):
    n = np.asarray(task.ins["nodes"], dtype=float)
    xy = n[:, 1:3]
    scale = np.ptp(xy, axis=0).max()
    if scale <= 0:
        raise ValueError("No spatial scale in instance")
    coords = (xy - xy.min(axis=0)) / scale
    if view & 1:
        coords = coords[:, ::-1].copy()
    if view & 2:
        coords[:, 0] = 1 - coords[:, 0]
    if view & 4:
        coords[:, 1] = 1 - coords[:, 1]
    speed = task.c["routing"]["speed_km_per_min"]
    horizon_unit = scale / speed
    opening = n[0, 4]
    capacity = task.c["routing"]["capacity_kg"]
    as_tensor = lambda x: torch.as_tensor(x, dtype=torch.float32)
    f = dict(locs=as_tensor(coords[None]), demand_linehaul=as_tensor(n[None, :, 3] / capacity),
             demand_backhaul=torch.zeros((1, len(n))), time_windows=as_tensor((n[None, :, 4:6]-opening)/horizon_unit),
             service_time=as_tensor(n[None, :, 6]/horizon_unit), distance_limit=torch.full((1, 1), float("inf")),
             open_route=torch.zeros((1, 1)), vehicle_capacity=torch.ones((1, 1)),
             p_s_tag=as_tensor([[1,0,1,0,0]]))
    return TensorDict(f,batch_size=[1]), (capacity, scale, opening, horizon_unit)


def encode(loaded, td):
    policy = loaded.policy
    if loaded.method == "RouteFinder":
        return policy.decoder._precompute_cache(policy.encoder(td)[0])
    prompt = policy.prompt_net(td)["prompt"]
    emb = policy.encoder(td, prompt)
    native = loaded.native
    return native.PrecomputedCache(emb, native.reshape_by_heads(policy.decoder.Wk(emb), 8),
                                   native.reshape_by_heads(policy.decoder.Wv(emb), 8), emb.transpose(1,2))


class Tour:
    def __init__(self, n):
        self.current = ()
        self.remaining = set(range(1,n+1))
        self.routes = []
        self.previous = 0
        self.load = self.time = self.distance = 0.

    @property
    def done(self):
        return not self.remaining

    def take(self, customer, task, units):
        if customer == 0:
            if not self.current:
                raise ValueError("Empty vehicle")
            self.routes.append(self.current)
            self.current = ()
            self.load = self.time = self.distance = 0.
        else:
            capacity, scale, opening, time_unit = units
            self.current += (customer,)
            self.remaining.remove(customer)
            route = task.route(self.current)
            if not route.feasible:
                raise ValueError("Action mask disagrees with the economic evaluator")
            self.load += task.ins["nodes"][customer][3] / capacity
            self.time = (route.stops[-1]["completion"] - opening) / time_unit
            self.distance = route.distance / scale
        self.previous = customer

    def solution(self):
        return tuple(self.routes)+((self.current,) if self.current else ())


def logits(loaded, fixed, features, states, mask):
    b = len(states)
    td = TensorDict(dict(current_node=torch.tensor([s.previous for s in states]),
                         action_mask=mask,
                         used_capacity_linehaul=torch.tensor([[s.load] for s in states], dtype=torch.float32),
                         used_capacity_backhaul=torch.zeros((b,1)),
                         current_time=torch.tensor([[s.time] for s in states],dtype=torch.float32),
                         current_route_length=torch.tensor([[s.distance] for s in states],dtype=torch.float32),
                         vehicle_capacity=torch.ones((b,1)), open_route=torch.zeros((b,1)),
                         distance_limit=features["distance_limit"].expand(b,1)), batch_size=[b])
    if loaded.method == "RouteFinder":
        raw, valid = loaded.policy.decoder(td, fixed, num_starts=b)
        clip = loaded.policy.tanh_clipping
        raw = (raw.tanh()*clip if clip else raw) / loaded.policy.temperature
        return raw.masked_fill(~valid, -torch.inf)
    logp, _ = loaded.policy.decoder(td, fixed, b)
    return logp


@torch.inference_mode()
def search(loaded, task, clock, seed):
    if not clock.events:
        clock.initialize()
    rng = np.random.default_rng(seed)
    generator = torch.Generator().manual_seed(int(seed))
    oracle = MaskOracle(task,torch.device("cpu"))
    n = len(task.ins["nodes"])-1
    batch_size = min(8, n)
    starts = rng.permutation(np.arange(1,n+1))
    distinct_starts, by_view = set(), {}
    draws = passes = decisions = 0
    while time.perf_counter() < clock.deadline:
        view = passes % 8
        if view not in by_view:
            td, units = source_features(task,view)
            by_view[view] = (td, units, encode(loaded,td))
        td, units, fixed = by_view[view]
        states = [Tour(n) for _ in range(batch_size)]
        offset = (passes*batch_size) % n
        for ix,state in enumerate(states):
            j = int(starts[(offset+ix) % n])
            state.take(j,task,units)
            distinct_starts.add(j)
        sample = (passes//8) % 2 == 1
        while any(not s.done for s in states) and time.perf_counter() < clock.deadline:
            mask = oracle.allowed(states)
            logp = logits(loaded,fixed,td,states,mask)
            action = (torch.multinomial(logp.softmax(-1),1,generator=generator).squeeze(-1)
                      if sample else logp.argmax(-1))
            if not mask.gather(1,action[:,None]).all():
                raise ValueError("Author decoder selected an infeasible action")
            decisions += 1
            for s,j in zip(states,action.tolist()):
                if not s.done:
                    s.take(j, task, units)
                    if s.done and time.perf_counter() < clock.deadline:
                        draws += 1
                        clock.offer(s.solution(), draws)
        passes += 1
    return dict(learned_proposals=draws, decoded_fleets=draws, forward_calls=decisions,
                  distinct_start_customers=len(distinct_starts), encoded_views=len(by_view),
                  checkpoint="author-100", decoding="eight-fold Euclidean views and eight paired starts; greedy then sampled")
