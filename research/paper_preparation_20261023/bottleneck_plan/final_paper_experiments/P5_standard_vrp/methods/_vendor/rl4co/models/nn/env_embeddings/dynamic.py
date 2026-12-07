# -*- coding: utf-8 -*-
"""vendored rl4co 0.6.0（MIT License，ai4co/rl4co）
models/nn/env_embeddings/dynamic.py（裁剪版：StaticEmbedding + mtvrp 注册表）。

RouteFinder 解码器动态嵌入为 StaticEmbedding（返回 0,0,0，动态项不生效）。
"""
import torch.nn as nn

from rl4co.utils.pylogger import get_pylogger

log = get_pylogger(__name__)


def env_dynamic_embedding(env_name: str, config: dict) -> nn.Module:
    """Get environment dynamic embedding（裁剪注册表：仅 mtvrp 需要）。"""
    embedding_registry = {
        "mtvrp": StaticEmbedding,
    }

    if env_name not in embedding_registry:
        log.warning(
            f"Unknown environment name '{env_name}'. Available dynamic embeddings: {embedding_registry.keys()}. Defaulting to StaticEmbedding."
        )
    return embedding_registry.get(env_name, StaticEmbedding)(**config)


class StaticEmbedding(nn.Module):
    """Static embedding for general problems.
    This is used for problems that do not have any dynamic information, except for the
    information regarding the current action (e.g. the current node in TSP). See context embedding for more details.
    """

    def __init__(self, *args, **kwargs):
        super(StaticEmbedding, self).__init__()

    def forward(self, td):
        return 0, 0, 0
