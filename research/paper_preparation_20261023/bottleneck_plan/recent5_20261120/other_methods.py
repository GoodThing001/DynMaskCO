"""Native MVMoE and RRNet policies with the publication model's feasible-action mask."""
from dataclasses import dataclass, field
from pathlib import Path
from types import SimpleNamespace
import os
import sys
import time

import numpy as np
import torch

from neural_mask_oracle import MaskOracle


def prepare(method, root):
    default = Path(__file__).resolve().parent / "sources"
    assets = Path(os.environ.get("RECENT5_ASSETS", default))
    if not (assets / method).is_dir():
        assets = default
    source = assets / method
    sys.path.insert(0, str(source))
    if method == "MVMoE":
        from models.MOEModel import MOEModel
        from envs.VRPTWEnv import VRPTWEnv
        model = MOEModel(
            embedding_dim=128, sqrt_embedding_dim=128**0.5, encoder_layer_num=6,
            decoder_layer_num=1, qkv_dim=16, head_num=8, logit_clipping=10,
            ff_hidden_dim=512, num_experts=4, eval_type="argmax", norm="instance",
            norm_loc="norm_last", expert_loc=[f"Enc{i}" for i in range(6)] + ["Dec"],
            topk=2, routing_level="node", routing_method="input_choice", problem="Train_ALL",
            device=torch.device("cpu"),
        )
        file = source / "pretrained/mvmoe_4e_n100/epoch-5000.pt"
        checkpoint = torch.load(file, map_location="cpu", weights_only=False)
        model.load_state_dict(checkpoint["model_state_dict"], strict=True)
        return SimpleNamespace(method=method, model=model.eval(), env=VRPTWEnv)
    if method == "RRNCO":
        from rrnco.utils import patch_torchrl_specs
        patch_torchrl_specs()
        from rrnco.envs.rmtvrp import RMTVRPEnv
        # The pretrained dense edge gates contain subnormal float32 weights.
        # x86 denormal flushing avoids a slow scalar path during CPU inference.
        torch.set_flush_denormal(True)
        file = source / "checkpoints/rcvrptw/epoch_199.ckpt"
        checkpoint = torch.load(file, map_location="cpu", weights_only=False)
        model = checkpoint["hyper_parameters"]["policy"]
        model.load_state_dict({name[7:]: value for name, value in checkpoint["state_dict"].items()
                               if name.startswith("policy.")}, strict=True)
        return SimpleNamespace(method=method, model=model.eval(), env=RMTVRPEnv)
    raise ValueError(method)


class EndOfBudget(Exception):
    pass


@dataclass
class Lane:
    current: list = field(default_factory=list)
    routes: list = field(default_factory=list)
    remaining: set = field(default_factory=lambda: set(range(1, 101)))
    done: bool = False


class Batch:
    def __init__(self, clock, oracle, starts, stats):
        self.clock, self.oracle, self.starts, self.stats = clock, oracle, starts, stats
        self.lanes = [Lane() for _ in starts]

    def check_time(self):
        if time.perf_counter() >= self.clock.deadline:
            raise EndOfBudget

    def take(self, actions):
        self.check_time()
        for lane, customer in zip(self.lanes, actions.reshape(-1).tolist()):
            if lane.done:
                continue
            if customer:
                lane.remaining.remove(customer)
                lane.current.append(customer)
            if lane.current and (customer == 0 or not lane.remaining):
                lane.routes.append(tuple(lane.current))
                lane.current.clear()
            if not lane.remaining:
                self.check_time()
                lane.done = True
                self.stats["decoded_fleets"] += 1
                if self.clock.offer(tuple(lane.routes), self.stats["decoded_fleets"]):
                    self.stats["accepted_improvements"] += 1
                if time.perf_counter() <= self.clock.deadline:
                    self.stats["audited_in_time"] += 1
        self.stats["decoder_steps"] += 1


def transform_xy(xy, view):
    view %= 8
    if view & 1:
        xy = xy.flip(-1)
    if view & 2:
        xy = torch.stack((1-xy[...,0], xy[...,1]), dim=-1)
    if view & 4:
        xy = torch.stack((xy[...,0], 1-xy[...,1]), dim=-1)
    return xy


def features(task):
    nodes = torch.as_tensor(task.ins["nodes"], dtype=torch.float32)
    distance = torch.as_tensor(task.ins["distance"], dtype=torch.float32)
    speed = task.c["routing"]["speed_km_per_min"]
    capacity = task.c["routing"]["capacity_kg"]
    xy = nodes[:,1:3] - nodes[:,1:3].amin(0)
    horizon = float(nodes[0,5] - nodes[0,4])
    windows = (nodes[:,4:6] - nodes[0,4]).clamp(min=0)
    return SimpleNamespace(xy=xy, distance=distance, horizon=horizon, windows=windows,
                           demand=nodes[1:,3]/capacity, service=nodes[:,6], speed=speed,
                           capacity=capacity)


def mvmoe_decode(prepared, f, b, view):
    width = len(b.starts)
    scale = max(float(f.xy.max())/f.speed, f.horizon/3)
    xy = transform_xy(f.xy/(scale*f.speed), view).unsqueeze(0)
    env = prepared.env(problem_size=100, pomo_size=width, device=torch.device("cpu"))
    env.depot_end = f.horizon / scale
    env.load_problems(1, (xy[:,:1], xy[:,1:], f.demand[None], f.service[None,1:]/scale,
                          f.windows[None,1:,0]/scale, f.windows[None,1:,1]/scale))
    reset, _, _ = env.reset()
    prepared.model.pre_forward(reset)
    state, _, _ = env.pre_step()
    state.START_NODE = b.starts[None]
    while not all(lane.done for lane in b.lanes):
        b.check_time()
        if state.selected_count > 1:
            allowed = b.oracle.allowed(b.lanes)[None]
            state.ninf_mask = torch.zeros_like(state.ninf_mask).masked_fill_(~allowed, float("-inf"))
        selected, _ = prepared.model(state)
        b.take(selected)
        state, _, _ = env.step(selected)


def rrnco_input(f, view):
    from tensordict import TensorDict
    xy = transform_xy(f.xy/f.xy.max(), view)
    unit = 4.6/f.horizon
    return TensorDict({
        "locs":xy[None], "demand_linehaul":f.demand[None], "time_windows":f.windows[None]*unit,
        "service_time":f.service[None]*unit, "distance_matrix":f.distance[None],
        "duration_matrix":f.distance[None]*(unit/f.speed), "vehicle_capacity":torch.ones(1,1),
        "capacity_original":torch.tensor([[float(f.capacity)]]),
        "speed":torch.tensor([[f.speed/(max(float(f.distance.max()),1e-8)*unit)]]),
    }, batch_size=[1], device="cpu")


def rrnco_decode(prepared, f, b, view):
    class EconomicEnv(prepared.env):
        def select_start_nodes(self, td, num_starts):
            return b.starts

        def _step(self, td):
            b.take(td["action"])
            out = super()._step(td)
            out["action_mask"] = b.oracle.allowed(b.lanes)
            out["done"] = torch.tensor([lane.done for lane in b.lanes]).reshape_as(out["done"])
            return out

    env = EconomicEnv(generator_params={"num_loc":100}, check_solution=False, normalize=True)
    def encoder_started(module, inputs):
        b.stats["encoder_start_s"] = time.perf_counter()

    def encoder_finished(module, inputs, output):
        b.stats["encoder_s"] += time.perf_counter() - b.stats.pop("encoder_start_s")

    enter = prepared.model.encoder.register_forward_pre_hook(encoder_started)
    leave = prepared.model.encoder.register_forward_hook(encoder_finished)
    try:
        prepared.model(env.reset(rrnco_input(f,view)), env, phase="val", calc_reward=False,
                       return_actions=True, num_starts=len(b.starts), decode_type="multistart_greedy")
    finally:
        enter.remove()
        leave.remove()


@torch.inference_mode()
def search(prepared, task, clock, seed):
    if clock.initial_score is None:
        clock.initialize()
    torch.manual_seed(int(seed))
    rng = np.random.default_rng(seed)
    f = features(task)
    oracle = MaskOracle(task, torch.device("cpu"))
    stats = dict(decoded_fleets=0, audited_in_time=0, accepted_improvements=0,
                 decoder_steps=0, forward_calls=0)
    if prepared.method == "RRNCO":
        stats["encoder_s"] = 0.0
    decode = mvmoe_decode if prepared.method == "MVMoE" else rrnco_decode
    view = 0
    try:
        while time.perf_counter() < clock.deadline:
            starts = rng.permutation(np.arange(1, 101))
            for i in range(0, 100, 8):
                batch = Batch(clock, oracle, torch.tensor(starts[i:i+8],dtype=torch.long), stats)
                batch.check_time()
                stats["forward_calls"] += 1
                decode(prepared, f, batch, view)
            view += 1
    except EndOfBudget:
        pass
    return stats
