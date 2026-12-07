# -*- coding: utf-8 -*-
"""最小 TensorDict 兼容层（纯 torch，无第三方依赖）。

用途：CaDA 作者代码（utils/functions.py、100/model.py）与 vendored rl4co 0.6.0 推理子集
均 `from tensordict import TensorDict`。本远端 MASKCO_env 未安装 tensordict/torchrl，
此处仅实现上述两条推理路径真正用到的最小 API（语义与 tensordict 0.x 一致）：

  * 容器：__getitem__/__setitem__/set/get/update/keys/__contains__
  * 批维元数据：batch_size/shape/device/dim
  * 批维变换（batchify/unbatchify 依赖）：expand/contiguous/view/permute
  * 设备迁移：to/clone

约定：与真实 tensordict 相同，张量的前 len(batch_size) 维即批维，
expand/view/permute 只作用于批维。仅支持字符串键（两条推理路径均如此）。
"""
from __future__ import annotations

import torch


class TensorDict:
    """字符串键 -> 张量的字典，携带批维元数据（最小 tensordict 兼容层）。"""

    def __init__(self, source=None, batch_size=None, device=None):
        self._data = {}
        if source is not None:
            for k, v in source.items():
                self._data[k] = v
        if batch_size is None:
            # 从第一个张量的前导维数推断（本兼容层恒显式传入 batch_size，
            # 此分支仅为防御）
            n = 0
            for v in self._data.values():
                if isinstance(v, torch.Tensor):
                    break
            self._batch_size = torch.Size([v.shape[i] for i in range(n)] if n else [])
        else:
            self._batch_size = torch.Size(batch_size)
        if device is not None:
            self._data = {k: (v.to(device) if isinstance(v, torch.Tensor) else v)
                          for k, v in self._data.items()}

    # ---------------------------------------------------------------- 容器
    def __getitem__(self, key):
        if not isinstance(key, str):
            raise TypeError("本兼容层仅支持字符串键，收到 %r" % (key,))
        return self._data[key]

    def __setitem__(self, key, value):
        self._data[key] = value

    def __contains__(self, key):
        return key in self._data

    def set(self, key, value):
        """与 tensordict 相同的 set 语义：就地写入键。"""
        self._data[key] = value
        return self

    def get(self, key, default=None):
        return self._data.get(key, default)

    def update(self, mapping):
        self._data.update(mapping)
        return self

    def keys(self):
        return self._data.keys()

    def items(self):
        return self._data.items()

    # ---------------------------------------------------------------- 元数据
    @property
    def batch_size(self):
        return self._batch_size

    @property
    def shape(self):
        return self._batch_size

    @property
    def device(self):
        for v in self._data.values():
            if isinstance(v, torch.Tensor):
                return v.device
        return torch.device("cpu")

    def dim(self):
        return len(self._batch_size)

    # ---------------------------------------------------------------- 批维变换
    def _transform(self, fn):
        out = TensorDict(batch_size=self._batch_size)
        for k, v in self._data.items():
            out._data[k] = fn(v) if isinstance(v, torch.Tensor) else v
        return out

    def expand(self, *sizes):
        """按批维 expand（-1 表示保持当前批维）。"""
        n = len(self._batch_size)
        sizes = list(sizes)
        new_bs = []
        for i, s in enumerate(sizes):
            if s == -1:
                sizes[i] = self._batch_size[i]
            new_bs.append(sizes[i])
        out = TensorDict(batch_size=new_bs)
        for k, v in self._data.items():
            out._data[k] = v.expand(*sizes, *v.shape[n:]) if isinstance(v, torch.Tensor) else v
        return out

    def contiguous(self):
        """逐张量 contiguous（expand 后 view 前必需）。"""
        out = TensorDict(batch_size=self._batch_size)
        for k, v in self._data.items():
            out._data[k] = v.contiguous() if isinstance(v, torch.Tensor) else v
        return out

    def view(self, *shape):
        """把前 len(batch_size) 维重塑为 shape。"""
        n = len(self._batch_size)
        out = TensorDict(batch_size=shape)
        for k, v in self._data.items():
            if isinstance(v, torch.Tensor):
                out._data[k] = v.view(*shape, *v.shape[n:])
            else:
                out._data[k] = v
        return out

    def permute(self, *dims):
        """置换批维（dims 只作用于前 len(batch_size) 维）。"""
        n = len(self._batch_size)
        out = TensorDict(batch_size=[self._batch_size[d] for d in dims])
        for k, v in self._data.items():
            if isinstance(v, torch.Tensor):
                rest = list(range(n, v.dim()))
                out._data[k] = v.permute(*list(dims), *rest)
            else:
                out._data[k] = v
        return out

    # ---------------------------------------------------------------- 设备
    def to(self, device):
        if device is None:
            return self
        out = TensorDict(batch_size=self._batch_size)
        for k, v in self._data.items():
            out._data[k] = v.to(device) if isinstance(v, torch.Tensor) else v
        return out

    def clone(self):
        out = TensorDict(batch_size=self._batch_size)
        for k, v in self._data.items():
            out._data[k] = v.clone() if isinstance(v, torch.Tensor) else v
        return out

    def __repr__(self):
        return "TensorDict(batch_size=%r, keys=%r)" % (tuple(self._batch_size),
                                                       sorted(self._data.keys()))
