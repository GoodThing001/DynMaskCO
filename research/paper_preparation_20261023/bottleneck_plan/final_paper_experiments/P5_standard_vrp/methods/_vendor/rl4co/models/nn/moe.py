# -*- coding: utf-8 -*-
"""vendored rl4co 0.6.0（MIT License，ai4co/rl4co）models/nn/moe.py（占位）。

RouteFinder 的 TransformerBlock/PointerAttention 仅在 moe_kwargs 非 None 时实例化 MoE；
本任务配置不使用 MoE，只要求 import 成功。实例化即报错，避免静默错误。
"""
import torch.nn as nn


class MoE(nn.Module):
    """MoE 占位：本推理配置不实例化；若被实例化说明配置错误，立即报错。"""

    def __init__(self, input_dim, output_dim, num_neurons=None, **kwargs):
        super(MoE, self).__init__()
        raise NotImplementedError(
            "vendored rl4co 推理子集不包含 MoE（RouteFinder 配置未使用 MoE）"
        )
