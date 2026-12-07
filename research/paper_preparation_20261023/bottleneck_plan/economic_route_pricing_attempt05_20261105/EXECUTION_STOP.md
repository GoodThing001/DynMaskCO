# 经济路线定价 attempt05 执行结果

## 研究结果

**NOT_COMPLETE，固定380项均未启动。** G 相对 B60、P、Z、ALNS60 的同时间净效益差，R/RC 改善、实例数及最差例，品质损失、距离费、制冷费、车辆数，以及新路线进入最终解的情况均为 `UNKNOWN`。没有可按 `decision.py` 判定的业务结果，也不能据此判断该配方是否值得进入学习型路线生成研究。

## 停止原因与原件

唯一数值调度已运行一次。远端资格回执为 `PASS`：单CPU 0，GPU `cuda:0`，准入时空闲显存8432 MiB，利用率31%；SciPy 1.15.3、JAX 0.6.2、Flax 0.10.4、Optax 0.2.4，38个原训练实例身份已通过资格程序。工作器在 `load_JIT` 阶段读取远端 `results/static_delivery/fixed_adapt_repeat03_20261022/checkpoint_catalog.json` 时发生 `FileNotFoundError`。资格程序未覆盖这个工作器实际读取的目录。权重加载、前向及搜索均未开始；工作器退出码1。

首个失败见 `execution_activity_attempt05.json`，加载消耗和异常见回收目录的 `cost/load_JIT.failure.json`。工作器进度为 `NOT_COMPLETE`，已完成单元0，全部380项未启动。调用计数快照为空；逐记录费用重建为 `UNKNOWN_OR_MISMATCH`，不把空计数冒充费用闭合。

调度器确认工作器退出后仅打包一次，已回收12项原件，`transport_receipt.json` 为 `PASS`，回收失败为空。远端原件未删除。历史attempt04保持 `NOT_COMPLETE`；本批不重启、不补跑、不改研究配方。

## 累计费用

继承历史扣账7,645.009428秒，本轮工程实耗744.8387052秒。调度实耗35.4387695秒，其中资格4.8089859秒、工作器30.0312617秒、回收0.1887691秒；分段存在包含关系，不相加充当总额。报告时段另按 `delivery_close_attempt05.json` 的墙钟上界扣账。总保护39,600秒，旧工程未用35.188秒继续锁定。
