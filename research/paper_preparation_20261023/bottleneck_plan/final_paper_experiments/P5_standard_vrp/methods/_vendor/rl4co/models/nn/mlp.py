# -*- coding: utf-8 -*-
"""vendored rl4co 0.6.0（MIT License，ai4co/rl4co）models/nn/mlp.py（重构版）。

RouteFinder 的 TransformerBlock 在 parallel_gated_kwargs=None 时才实例化 MLP；
本任务配置恒传 parallel_gated_kwargs（silu 门控 MLP），故此类不会被实例化。
按原版语义重构（Linear 堆叠 + Dropout + 输入/输出归一化）。
"""
import torch.nn as nn

from rl4co.utils.pylogger import get_pylogger

log = get_pylogger(__name__)


class MLP(nn.Module):
    def __init__(
        self,
        input_dim: int,
        output_dim: int,
        num_neurons: list[int] = [64, 32],
        dropout_probs: None | list[float] = None,
        hidden_act: str = "ReLU",
        out_act: str = "Identity",
        input_norm: str = "None",
        output_norm: str = "None",
    ):
        super(MLP, self).__init__()

        assert input_norm in ["Batch", "Layer", "None"]
        assert output_norm in ["Batch", "Layer", "None"]

        if dropout_probs is None:
            dropout_probs = [0.0] * len(num_neurons)
        elif len(dropout_probs) != len(num_neurons):
            log.info(
                "dropout_probs List length should match the num_neurons List length for MLP, dropouts set to False instead"
            )
            dropout_probs = [0.0] * len(num_neurons)

        self.input_dim = input_dim
        self.output_dim = output_dim
        self.num_neurons = num_neurons
        self.hidden_act = getattr(nn, hidden_act)()
        self.out_act = getattr(nn, out_act)()
        self.dropouts = []
        for i in range(len(dropout_probs)):
            self.dropouts.append(nn.Dropout(p=dropout_probs[i]))

        input_dims = [input_dim] + num_neurons
        output_dims = num_neurons + [output_dim]

        self.lins = nn.ModuleList()
        for i, (in_dim, out_dim) in enumerate(zip(input_dims, output_dims)):
            self.lins.append(nn.Linear(in_dim, out_dim))

        self.input_norm = self._get_norm_layer(input_norm, input_dim)
        self.output_norm = self._get_norm_layer(output_norm, output_dim)

    def forward(self, xs):
        xs = self.input_norm(xs)
        for i, lin in enumerate(self.lins[:-1]):
            xs = lin(xs)
            xs = self.dropouts[i](xs)
            xs = self.hidden_act(xs)
        xs = self.lins[-1](xs)
        xs = self.output_norm(xs)
        xs = self.out_act(xs)
        return xs

    @staticmethod
    def _get_norm_layer(norm, dim):
        if norm == "Batch":
            return nn.BatchNorm1d(dim)
        elif norm == "Layer":
            return nn.LayerNorm(dim)
        else:
            return nn.Identity()
