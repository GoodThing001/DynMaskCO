# -*- coding: utf-8 -*-
"""vendored rl4co 0.6.0（MIT License，ai4co/rl4co）env_embeddings 导出（裁剪版）。

原版还导入 edge.py / init.py（依赖图网络与 PositionalEncoding 等）；RouteFinder 推理路径
（RouteFinderPolicy 显式传入 init/context 嵌入）不需要，已裁剪。
"""
from rl4co.models.nn.env_embeddings.context import env_context_embedding
from rl4co.models.nn.env_embeddings.dynamic import env_dynamic_embedding
