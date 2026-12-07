# -*- coding: utf-8 -*-
"""vendored rl4co 0.6.0 pylogger（裁剪版）。

原实现依赖 lightning.pytorch.utilities.rank_zero.rank_zero_only（多进程日志防重复）。
本工作器为单进程 CPU 推理，直接用标准 logging。
"""
import logging


def get_pylogger(name=__name__) -> logging.Logger:
    """返回 python 标准 logger（单进程推理等价于原版行为）。"""
    return logging.getLogger(name)
