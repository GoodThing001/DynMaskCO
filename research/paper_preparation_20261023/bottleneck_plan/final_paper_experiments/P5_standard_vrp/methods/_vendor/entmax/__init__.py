# -*- coding: utf-8 -*-
"""最小 entmax 兼容桩（CaDA 作者代码 `from entmax import entmax_bisect, entmax15, sparsemax`）。

CaDA 100/config.yaml 中 `use_sparse: 'topk'`，multi_head_attention 走 topk 分支，
entmax15/sparsemax 分支在推理路径中不会被调用。此处仍提供：
  * sparsemax：按 Martins & Astudillo (2016) 的精确实现（O(n log n) 排序阈值法）；
  * entmax15 / entmax_bisect：未实现占位（若被调用立即报错，避免静默错误结果）。
"""
from __future__ import annotations

import torch
import torch.nn.functional as F


def sparsemax(z, dim=-1):
    """Sparsemax：把 logits 投影到概率单纯形（Martins & Astudillo, 2016）。

    阈值 tau(z) = ((sum_{i<=k} z_(i)) - 1) / k，k 为满足 z_(k) > tau >= z_(k+1)
    的最大下标；输出 = max(z - tau, 0)。
    """
    z = z.clone()
    n = z.size(dim)
    sorted_z, _ = torch.sort(z, dim=dim, descending=True)
    cssv = torch.cumsum(sorted_z, dim=dim) - 1.0
    idx = torch.arange(1, n + 1, device=z.device, dtype=z.dtype)
    cond = sorted_z - cssv / idx > 0
    k = torch.count_nonzero(cond, dim=dim).unsqueeze(dim)  # 满足条件的最大下标
    tau = cssv.gather(dim, torch.clamp(k - 1, min=0)) / torch.clamp(k, min=1)
    return torch.clamp(z - tau, min=0)


def entmax15(z, dim=-1):
    """1.5-entmax：未实现占位（CaDA 推理路径不会调用；调用即报错）。"""
    raise NotImplementedError(
        "entmax15 未实现：CaDA 推理配置 use_sparse='topk'，不会进入该分支。"
        "若修改了作者配置导致调用，请先在环境中安装真实 entmax 包。")


def entmax_bisect(z, dim=-1):
    """alpha-entmax（二分法）：未实现占位（同上，CaDA 推理路径不会调用）。"""
    raise NotImplementedError(
        "entmax_bisect 未实现：CaDA 推理配置 use_sparse='topk'，不会进入该分支。"
        "若修改了作者配置导致调用，请先在环境中安装真实 entmax 包。")
