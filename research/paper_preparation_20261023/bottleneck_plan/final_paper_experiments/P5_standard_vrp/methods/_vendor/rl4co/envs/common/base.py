# -*- coding: utf-8 -*-
"""vendored rl4co 0.6.0 envs/common/base.py 占位。

原版 RL4COEnvBase 是 torchrl EnvBase 子类（依赖 torchrl Composite/Bounded 等）；
本工作器用自己的 MiniMTVRPEnv，RouteFinder 作者 model.py 的 `from rl4co.envs.common.base
import RL4COEnvBase` 仅用于类型标注/继承声明（RouteFinderBase 不会被实例化——
本工作器只加载 policy 模块）。若误实例化立即报错。
"""


class RL4COEnvBase:
    """rl4co 环境基类最小占位（仅 import 与 isinstance 用，推理不实例化）。"""

    name = "base"

    def __init__(self, *args, **kwargs):
        raise NotImplementedError(
            "vendored rl4co 推理子集不包含 torchrl 环境基类；"
            "推理请使用 methods/_mtvrp_common.py 的 MiniMTVRPEnv"
        )
