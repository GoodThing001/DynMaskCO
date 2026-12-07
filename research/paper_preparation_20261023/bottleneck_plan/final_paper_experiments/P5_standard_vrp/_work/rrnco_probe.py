# -*- coding: utf-8 -*-
"""远端 RRNCO 兼容性探测（只读）：cc_compare 环境下导入 rrnco 并加载检查点。"""
import sys
import json

sys.path.insert(0, "/home/hzeng/project/MASKCO-Main/_maskco_recent5_20261120/assets/RRNCO")

import torch  # noqa: E402

print("torch", torch.__version__)
for m in ["rl4co", "torchrl", "tensordict", "lightning", "orjson", "tqdm", "hydra", "einops", "torch_geometric"]:
    try:
        mod = __import__(m)
        print("mod", m, getattr(mod, "__version__", "ok"))
    except Exception as e:
        print("mod", m, "MISSING", type(e).__name__)

from rrnco.utils import patch_torchrl_specs  # noqa: E402

patch_torchrl_specs()

CKPT = "/home/hzeng/project/MASKCO-Main/_maskco_recent5_20261120/assets/RRNCO/checkpoints/rcvrptw/epoch_199.ckpt"

# 1) 直接读检查点元信息
ck = torch.load(CKPT, map_location="cpu", weights_only=False)
print("ck_top_keys", list(ck.keys()))
hp = ck.get("hyper_parameters", {})
print("hp_keys", sorted(hp.keys()) if isinstance(hp, dict) else type(hp))
if isinstance(hp, dict):
    hparams = hp.get("hparams", hp)
    print("hparams:", json.dumps(hparams, default=str)[:1500])

# 2) 尝试用官方 load_from_checkpoint 加载
from rrnco.models import RRNet  # noqa: E402

try:
    model = RRNet.load_from_checkpoint(
        CKPT, map_location="cpu", strict=False, load_baseline=False, weights_only=False
    )
    print("LOAD_OK")
    print("env_name", getattr(model, "env_name", None))
    policy = model.policy.eval()
    print("policy type", type(policy).__name__)
    total = sum(p.numel() for p in policy.parameters())
    print("policy params", total)
    print("policy hparams:", json.dumps(model.hparams.get("policy_kwargs", {}), default=str)[:1500])
except Exception as e:
    import traceback

    print("LOAD_FAIL", type(e).__name__, str(e)[:500])
    traceback.print_exc()
