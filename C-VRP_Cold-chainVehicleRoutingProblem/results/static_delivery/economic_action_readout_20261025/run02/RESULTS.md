# 冻结主干经济动作读出run02

状态：**NOT_COMPLETE**，主退出1；P1收益判定未完成，P2未启动。

## 工程修复与运行结果

head_update统一使用head_elapsed_s，整批elapsed_s由真实progress记录器维护。新增唯一无数据回归用例实际走过head_update事件函数、真实记录器和日志输出，同时核对两个时间字段。本地1/1通过，实际载荷远端限定预检1/1通过；原P0及六项未受影响集成测试仅继承记录，没有重跑。

run02的缓存入口错误地读取run01/execution.json，原远端配置实际位于run01/workspace/execution.json。其实际SHA与本地锁定原配置一致；不是缓存缺失或数值不匹配。这个路径映射错误由本次缓存集成引入。主作业在缓存来源核对阶段停止，未进入六头拟合。资源准入通过，未触发时间或数值额度保护。

|项目|run02实际|原申请|
|---|---:|---:|
|新增完整主干前向/嵌入抽取|0|0|
|头部Adam更新|0|3600|
|600步终点|0|6|
|P2求解|0|64（P1通过才启用）|
|新增路线评价/标签|0|P1为0|

原16份缓存的本地摘要、映射、WM源状态CE、f0_r0/seed2000/final1440和原身份检查记录核对通过。远端来源核对因配置路径失败而未完成，不能写成远端缓存准入通过。没有重抽取、重新评价或采集标签，也没有恢复run01旧一步优化器状态。

六头参数与逐实例留组指标均未生成；缺失保持null/空值，见analysis/head_summary.csv及analysis/P1_heldout.csv。64项均NOT_STARTED，见analysis/per_unit.csv。P1的25%遗憾、逐实例、Q/S消融、可行top8和完整性门槛均未完成一次性判定；不将工程失败解释成研究假设无效，不进入P2。

## 成本分账与资源

|批次|真实主干抽取|实际头部更新|最终头|P2单元|shell墙钟|
|---|---:|---:|---:|---:|---:|
|run01历史失败|16|1|0|0|93s|
|run02本批失败|0|0|0|0|3s|

run01历史抽取阶段12.625157s，首头唯一更新记录包含编译；run02失败记录时点2.224603s，shell墙钟按秒级UTC计算、包含启动与收尾，二者不是可相加的独立分项。两批累计实际更新仍为1；3601仅为本批完整完成时的预期累计值。run01原NOT_COMPLETE、日志、缓存、载荷、成本和未完成的末端冻结核对全部保留，未补称通过。

run02使用CPU3／线程1，Intel(R) Xeon(R) Platinum 8455C；共享NVIDIA GeForce RTX 5090 GPU0，UUID GPU-923b857e-1d9c-df7c-6ce1-1f4518cbcf84。一次准入空余显存31267MiB、RAM 173.001GiB、磁盘225.015GiB。采样为短作业资源观测，不代表训练峰值或任务独占能耗。部署、回收时间戳保存在transport_events.jsonl；具体载荷和实际命令在上传前锁定于payload_manifest.json、locked_commands.json。

63件载荷上传并逐件核对；结束后身份一致。5件输出与7件根文件下载SHA通过，原退出码及failure.log保留。自有工作器0个，tmux已退出；未停止其他任务。

## 交付与边界

本批按零自动重试规则停止，未在失败后修改或重新上传实际载荷。原日志错误修复的回归结果通过，但缓存数值执行未完成；没有动作监督业务收益证据。后续执行需要另行授权。

METHOD_FINAL、12份终点、预算16/5/4/4及既有STOP保持，validation新增0；监控PAUSED，第二训练根、ALNS/DeepACO比较和正式测试未开启，无提交或推送。

已执行命令：

```text
python -B C-VRP_Cold-chainVehicleRoutingProblem/tools/economic_action_readout_run02.py prepare
python -B C-VRP_Cold-chainVehicleRoutingProblem/tools/economic_action_readout_run02.py execute
python -B C-VRP_Cold-chainVehicleRoutingProblem/tools/economic_action_readout_run02.py pull
python -B C-VRP_Cold-chainVehicleRoutingProblem/tools/analyze_economic_action_readout_run02.py
```

execute仅执行过一次，不可重跑。完整缺项和失败身份见analysis/summary.json及outputs/completion.json。
