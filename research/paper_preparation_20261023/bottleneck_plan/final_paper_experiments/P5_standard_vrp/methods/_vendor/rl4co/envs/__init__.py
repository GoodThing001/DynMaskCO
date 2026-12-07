# -*- coding: utf-8 -*-
"""vendored rl4co 0.6.0（MIT License，ai4co/rl4co）envs 占位。

原包 envs/__init__ 导出全部 torchrl 环境注册表；本推理工作器用自己的精简环境
（methods/_mtvrp_common.py 的 MiniMTVRPEnv），这里仅提供：
  * RL4COEnvBase 最小占位类（仅用于 isinstance 判断，恒为 False）；
  * get_env 占位（ConstructivePolicy 仅在 env 参数为 None 时才调用，本工作器恒传实例）。
"""
from rl4co.envs.common.base import RL4COEnvBase  # noqa: F401


def get_env(*args, **kwargs):
    raise NotImplementedError(
        "vendored rl4co 推理子集不携带环境注册表：调用 policy 时必须显式传入 env 实例"
    )
