# -*- coding: utf-8 -*-
"""vendored rl4co 0.6.0 models/zoo/pomo.py 占位。

RouteFinder 作者 model.py 的 `from rl4co.models.zoo.pomo import POMO` 仅用于
RouteFinderBase（Lightning 模块）的类继承；本工作器只加载 policy 模块
（RouteFinderPolicy），RouteFinderBase/POMO 恒不实例化。若误实例化立即报错。
"""


class POMO:
    """POMO Lightning 模块占位（推理路径不实例化）。"""

    def __init__(self, *args, **kwargs):
        raise NotImplementedError(
            "vendored rl4co 推理子集不包含 POMO Lightning 模块；"
            "RouteFinder 推理只使用 RouteFinderPolicy（policy 模块）"
        )
