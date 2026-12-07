# -*- coding: utf-8 -*-
"""tensordict.tensordict 子模块路径兼容（真实 tensordict 包有此子模块）。

vendored rl4co 源码中有 `from tensordict.tensordict import TensorDict` 的写法；
父包 __init__ 已定义 TensorDict，这里直接再导出。
"""
from tensordict import TensorDict  # noqa: F401
