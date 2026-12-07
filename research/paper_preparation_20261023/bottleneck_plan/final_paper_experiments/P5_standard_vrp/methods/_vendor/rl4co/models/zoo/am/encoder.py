# -*- coding: utf-8 -*-
"""vendored rl4co 0.6.0（MIT License，ai4co/rl4co）models/zoo/am/encoder.py（占位）。

RouteFinderPolicy 恒显式传入自定义 encoder（RouteFinderEncoder），原版 AttentionModelEncoder
（依赖 torch_geometric 图网络）不会被实例化；此处仅提供同名占位类，实例化即报错。
"""
import torch.nn as nn


class AttentionModelEncoder(nn.Module):
    """AM 编码器占位：本推理配置不实例化（RouteFinder 使用自定义 encoder）。"""

    def __init__(self, *args, **kwargs):
        super(AttentionModelEncoder, self).__init__()
        raise NotImplementedError(
            "vendored rl4co 推理子集不包含 AM 图编码器（RouteFinder 显式传入自定义 encoder）"
        )
