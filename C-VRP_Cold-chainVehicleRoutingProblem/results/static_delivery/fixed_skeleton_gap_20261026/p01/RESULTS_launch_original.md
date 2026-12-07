# 固定骨架局部差距 P1 — p01

状态：**NOT_COMPLETE**；局部缺口判据：**NOT_COMPLETE**。

完成上下文 0/8，退出码 1；完整墙钟 2.070 秒。

|原实例/归档种子|状态|同源B U|唯一返回端点 U|ΔU|求解调用秒数|
|---|---|---:|---:|---:|---:|
|—|未完成|—|—|—|—|

完整成本分解、路线、逐站等待/品质/金额、模型矩阵及独立审计位于contexts各子目录；全批计数见counts.json，结构化结论见summary.json。未完成、未启动和未知字段不填0。原生HiGHS日志保存在numeric.log，以BEGIN_HIGHS/END_HIGHS分段；每条solver_options.json明确threads=1。120秒求解阶段中为接口返回与端点导出固定预留1秒，原生time_limit为119秒，无额外求解或补救。

本批为本地CPU限定诊断，GPU关闭。CPU亲和性、依赖与一次资源准入见resource.json，实际内存及线程观测见telemetry.json。完整墙钟包括无数据检查、资源检查、建模、求解、审计和导出；不把MILP内部线性运算计作冻结路线请求。

未认证求解器界一律valid_upper_U=null。没有改善见证保持UNKNOWN，不能解释为局部最优。宽局部域中的见证不能单独归因于top8或regret2，也不等于60秒在线收益。

METHOD_FINAL、12终点、16/5/4/4、冻结对比方法及全部STOP保持。权重/前向/训练/在线MASKCO搜索为0；正式测试关闭，监控PAUSED，无远端部署、提交或推送。本批结束，不自动追加实验。
