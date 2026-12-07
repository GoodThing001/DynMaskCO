# -*- coding: utf-8 -*-
"""本地单元测试：tensordict 垫片 + entmax 桩 + rl4co 裁剪子集导入。"""
import sys
from pathlib import Path

METHODS = Path(r"D:\PyCharm_\MASKCO-Main\research\paper_preparation_20261023\bottleneck_plan\final_paper_experiments\P5_standard_vrp\methods")
sys.path.insert(0, str(METHODS))
sys.path.insert(0, str(METHODS / "_vendor"))

import torch
from tensordict import TensorDict

# ---- TensorDict 垫片核心语义 -----------------------------------------------
td = TensorDict({
    "locs": torch.zeros(1, 5, 2),
    "demand": torch.zeros(1, 5, 1),
}, batch_size=[1])
assert td.batch_size == torch.Size([1])
td.set("action", torch.zeros(1, dtype=torch.long))
assert td["action"].shape == (1,)
assert td.dim() == 1
# batchify: expand(8,1) -> view(8)
td8 = td.expand(8, *td.shape).contiguous().view(8, *td.shape[1:])
assert td8.batch_size == torch.Size([8])
assert td8["locs"].shape == (8, 5, 2)
# unbatchify: view(8,1)->permute(1,0)
tdr = td8.view(8, 1).permute(1, 0)
assert tdr.batch_size == torch.Size([1, 8])
assert tdr["locs"].shape == (1, 8, 5, 2)
# to/clone
tdc = td8.to("cpu").clone()
assert tdc["locs"].shape == (8, 5, 2)
print("tensordict shim OK")

# ---- entmax 桩 ------------------------------------------------------------
from entmax import sparsemax
z = torch.tensor([[0.5, 0.0, 0.0]])
p = sparsemax(z, dim=-1)
assert abs(p.sum() - 1.0) < 1e-6 and p[0, 0] > p[0, 1]
print("entmax stub OK")

# ---- rl4co 裁剪子集导入（构造 AttentionModelDecoder 检查参数名） -------------
from rl4co.models.zoo.am.decoder import AttentionModelDecoder
from rl4co.models.nn.env_embeddings.dynamic import StaticEmbedding
from rl4co.models.nn.env_embeddings.context import EnvContext, MTVRPContext
from rl4co.models.zoo.am import AttentionModelPolicy
dec = AttentionModelDecoder(embed_dim=128, num_heads=8, env_name="mtvrp",
                            use_graph_context=False)
names = set(n for n, _ in dec.named_parameters())
for k in ("project_node_embeddings.weight", "project_fixed_context.weight",
          "pointer.project_out.weight", "context_embedding.project_context.weight"):
    assert k in names, k
print("rl4co vendored slice OK:", sorted(names))
