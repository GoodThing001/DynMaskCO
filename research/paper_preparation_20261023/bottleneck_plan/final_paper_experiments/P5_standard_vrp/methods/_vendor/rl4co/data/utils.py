# -*- coding: utf-8 -*-
"""vendored rl4co 0.6.0 data/utils.py 占位（推理路径不读写 npz 数据集）。"""


def load_npz_to_tensordict(filename):
    raise NotImplementedError(
        "vendored rl4co 推理子集不包含 npz 数据集加载；推理输入由 "
        "methods/_mtvrp_common.py 直接构造")


def save_tensordict_to_npz(tensordict, filename, compress=False):
    raise NotImplementedError(
        "vendored rl4co 推理子集不包含 npz 数据集保存")
