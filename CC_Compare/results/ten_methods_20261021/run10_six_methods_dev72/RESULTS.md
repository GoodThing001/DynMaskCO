# 六方法同批开发搜索重复

状态：**COMPLETE_DEVELOPMENT_SEARCH_REPEATS**。有效预算内求解72/72；固定检查点、每例三个搜索种子，不是三个独立训练重复。

## 统一条件

ALNS、VNS、AttentionModel、POMO、DeepACO、CaR；fold0 validation c205—c208，main_Product1、品质80%、名义货值。原100客户、20吨、K≤100及冻结硬约束不变。四神经方法固定run04 epoch50/cursor11400，未重训或重选检查点。
服务器172.18.138.236，Intel Xeon Platinum8455C，共享逻辑CPU26，Torch/OpenMP/BLAS线程1，CUDA_VISIBLE_DEVICES为空，GPU未参与。实例×搜索种子构成12个块，run-order种子20261023仅打乱块及块内六方法；72项实际顺序见task_order.csv。
每个单元为新进程、新实例和空路线缓存；神经加载后仅用train r101暖机，正式搜索前重设Python/NumPy/Torch种子。经典方法实际使用numpy.default_rng(seed)，神经使用Torch/native随机采样。共同初解、特征准备、候选排程、严格评分及接受计入60秒；导入、模型加载及train暖机另报且计入整批墙钟。逾时完成的候选不计成绩；closing audit只核对已接受方案，不改变成绩。

## 同批总表

主均值先对每实例三个搜索种子平均，再对四实例等权。搜索波动为四实例内部三搜索种子标准差的均值；配对差额使用相同实例和搜索种子减ALNS。

|方法|有效单元|平均净效益 U|实例内搜索SD均值 U|相对ALNS U|共同初解回退|模型最好解均值 U|
|---|---:|---:|---:|---:|---:|---:|
|ALNS|12/12|276,288.26|52.93|0.00|0/12|不适用|
|VNS|12/12|276,090.35|71.98|-197.91|0/12|不适用|
|AttentionModel|12/12|268,079.75|97.68|-8,208.50|0/12|268,079.75|
|POMO|12/12|271,675.08|110.73|-4,613.18|0/12|271,675.08|
|DeepACO|12/12|274,459.18|46.24|-1,829.08|0/12|274,459.18|
|CaR|12/12|273,048.97|151.82|-3,239.29|0/12|273,048.97|

|方法|品质折损 U|距离 km|距离费用 U|制冷费用 U|车辆均值|
|---|---:|---:|---:|---:|---:|
|ALNS|15,433.77|8,261.23|8,261.23|1,683.41|35.83|
|VNS|15,380.14|8,489.06|8,489.06|1,707.11|36.42|
|AttentionModel|11,499.80|19,331.92|19,331.92|2,755.20|92.58|
|POMO|15,449.00|12,372.46|12,372.46|2,170.13|49.00|
|DeepACO|13,686.87|11,521.72|11,521.72|1,998.90|56.08|
|CaR|16,224.45|10,382.29|10,382.29|2,010.96|41.58|

模型最好解按预算内完成严格评价的模型候选单列，允许低于共同初解；最终来源以selected_origin标注。经典方法的模型字段不适用。逐单元源分解、品质折损、距离/距离费用、制冷、车辆、1/10/60秒、真实耗时与失败见units.json和units.csv。缺失不填0，不用历史分数补当前缺口。

本批ALNS平均净效益最高；四个神经方法中DeepACO最高。DeepACO相对ALNS的品质折损减少1,746.91 U，距离费用增加3,260.50 U、制冷费用增加315.49 U，合计净效益低1,829.08 U。该分解描述当前四例开发面板的成本取舍。
72个最终解均可行；48个神经方法单元最终采用各自模型最好解，24个经典方法单元采用搜索解，最终共同初解回退0/72。共同初解平均净效益263,462.06 U。六方法已形成同批开发基准，RF/CaDA尚未形成可加入本批的基准；OR-Tools/PyVRP继续作为距离代理控制。

## 1/10/60秒成绩

|方法|1秒净效益均值 U|10秒净效益均值 U|60秒净效益均值 U|各时点有效单元|
|---|---:|---:|---:|---|
|ALNS|274,571.79|276,092.13|276,288.26|12/12/12，各自/12|
|VNS|270,474.19|275,461.16|276,090.35|12/12/12，各自/12|
|AttentionModel|266,945.69|267,857.02|268,079.75|12/12/12，各自/12|
|POMO|270,123.06|271,336.78|271,675.08|12/12/12，各自/12|
|DeepACO|274,164.89|274,398.48|274,459.18|12/12/12，各自/12|
|CaR|263,462.06|272,439.06|273,048.97|12/12/12，各自/12|

## 实例内搜索波动与ALNS配对

|方法|实例|三个搜索种子均值 U|搜索SD U|搜索极差 U|配对ALNS U|不同最终方案数|
|---|---|---:|---:|---:|---:|---:|
|ALNS|c205|275,786.53|52.27|104.27|0.00|3|
|ALNS|c206|276,426.88|39.31|78.47|0.00|3|
|ALNS|c207|276,279.52|28.25|56.44|0.00|3|
|ALNS|c208|276,660.11|91.91|166.07|0.00|3|
|VNS|c205|275,509.36|117.62|230.28|-277.17|3|
|VNS|c206|276,362.85|34.40|67.77|-64.03|3|
|VNS|c207|276,096.46|33.90|66.93|-183.06|3|
|VNS|c208|276,392.72|102.00|200.56|-267.39|3|
|AttentionModel|c205|268,035.28|79.00|149.74|-7,751.26|3|
|AttentionModel|c206|268,077.22|84.81|148.46|-8,349.66|3|
|AttentionModel|c207|268,055.43|127.04|240.08|-8,224.08|3|
|AttentionModel|c208|268,151.09|99.84|189.55|-8,509.02|3|
|POMO|c205|270,892.82|39.58|72.99|-4,893.71|3|
|POMO|c206|271,803.99|28.10|55.46|-4,622.89|3|
|POMO|c207|271,848.34|220.21|439.40|-4,431.18|3|
|POMO|c208|272,155.18|155.05|304.23|-4,504.93|3|
|DeepACO|c205|273,798.70|18.67|36.82|-1,987.84|3|
|DeepACO|c206|274,635.89|66.17|120.16|-1,790.99|3|
|DeepACO|c207|274,406.98|31.41|62.01|-1,872.54|3|
|DeepACO|c208|274,995.15|68.71|135.65|-1,664.97|3|
|CaR|c205|271,897.95|233.31|454.68|-3,888.58|3|
|CaR|c206|273,199.76|143.95|264.24|-3,227.12|3|
|CaR|c207|273,201.17|69.92|122.70|-3,078.35|3|
|CaR|c208|273,896.98|160.11|300.58|-2,763.13|3|

## 时间与预算

恢复批次实际墙钟4,865.17秒；从原批次启动到恢复批次结束、包含原导入失败和恢复等待的总墙钟5,435.60秒，原上限7200秒。原绝对求解截止2026-10-23T11:52:02.626982Z。单位搜索达到60秒属于正常终止，接受时间戳需≤60。逐单元过程墙钟、准备、导入、加载、暖机及closing audit全部保留。独立重放和报告上限1800秒，阶段记录见recovery_r1/report_phase.json。

|方法|导入均秒|模型加载均秒|train暖机均秒|在线总均秒|进程墙钟均秒|拒绝逾时候选均数|
|---|---:|---:|---:|---:|---:|---:|
|ALNS|3.75|0.00|0.00|60.04|66.13|0.00|
|VNS|3.74|0.00|0.00|60.01|64.98|0.00|
|AttentionModel|3.88|0.93|0.77|60.01|66.67|0.33|
|POMO|3.77|0.23|0.74|60.00|65.75|0.00|
|DeepACO|3.71|6.26|0.57|60.00|72.20|0.33|
|CaR|3.99|3.42|0.68|60.09|69.59|0.00|

每单元结束记录共享CPU26区间利用率：均值99.96%，范围99.70%—100.00%。该线程总利用率包含本任务和共享负载，不代表其他作业单独占用。逐项值随units.json保留。

|方法|原占用|首批登记|恢复新增|恢复精确去重|当前/上限|
|---|---:|---:|---:|---:|---:|
|ALNS|5|3|3|0|11/12|
|VNS|5|3|0|3|8/12|
|AttentionModel|3|3|0|3|6/12|
|POMO|3|3|0|3|6/12|
|DeepACO|3|3|0|3|6/12|
|CaR|2|3|0|3|5/12|

原18份配置保留、失败不退款。用户明确批准恢复后只新增3个ALNS源码绑定配置，其余15配置精确去重；MASKCO例外预算未修改。配置与收据在budget/及recovery_r1/budget/，当前快照保留。

## 独立重放与来源

独立严格重放269份不同单元内方案，核对408个最终/共同初解/模型最好解/1、10、60秒引用，全部通过。相同单元内相同有向方案复用重放结果，不重复历史全量审计。重放份数不是独立实例数。
实际单次命令见recovery_r1/started.json，逐单元命令、执行顺序与共享CPU负载见recovery_r1/remote/unit_events.jsonl；原始路线与严格评价在recovery_r1/remote/units。固定训练检查点及来源版本见source_and_checkpoint_identity.json，原作者代码只读。
AM保留同策略greedy基线偏离，CaR保留自定义train教师；DeepACO使用完整路径信息素桥接。所有方法均为冻结冷链全目标适配，未宣称完整作者原任务复现。

## 失败记录与范围

原批次首ALNS在导入阶段因旧历史源码路径缺失停止，墙钟6.600秒，0次搜索、其余71单元未启动。执行准备漏检该路径；不属于算法负结果。原工作区和日志保留。经用户明确批准，独立恢复副本补齐同commit的105份ALNS原文件，纯导入通过后单次恢复；首ALNS只重试一次，其余71首次启动，未追加同单元搜索重跑。
本地观察器曾因一次SSH连接中断退出；只读核对确认远端求解持续正常，随后恢复有限观察，未重启数值任务。原观察器日志与失败文件保留，当前观察身份见recovery_r1/observer02_process.json。
RF/CaDA不参加，本轮未修复或长训；OR-Tools/PyVRP保留距离代理身份；MASKCO/repeat未处理。四例开发面板及搜索重复不构成独立训练重复、泛化或正式测试证据。正式测试、周期监控、提交和推送关闭。Excel v9保留v8，实际预览记录见visual_review.json。

## 交付索引与实际命令

逐单元机器数据：`units.json`（含最终有向路线）及`units.csv`；逐实例三种子汇总：`case_summaries.json`；总汇：`delivery_data.json`。原始模型最好解、共同初解和1/10/60秒完整路线位于`recovery_r1/remote/units/`。
神经检查点完整身份见`source_and_checkpoint_identity.json`；本次恢复的ALNS实际源码绑定及其余15个精确复用配置分别见`recovery_r1/budget/<方法>_<种子>/configuration.json`与对应收据，作者版本见`CC_Compare/configs/SOURCE_PINS.json`。
实际单次恢复启动脚本保留于`recovery_r1/batch_job.sh`，内容如下，仅记录已经完成的运行：

```bash
#!/bin/bash
ulimit -c 0
export CUDA_VISIBLE_DEVICES="" JAX_PLATFORMS=cpu PYTHONDONTWRITEBYTECODE=1 OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 NUMEXPR_NUM_THREADS=1
cd /home/hzeng/project/MASKCO-Main/C-VRP_Cold-chainVehicleRoutingProblem/research/comparison_stage3_20261022/run10_six_methods_dev72/recovery_preparation/workspace
timeout --signal=INT --kill-after=30s 6599s taskset -c 26 /home/hzeng/project/MASKCO-Main/C-VRP_Cold-chainVehicleRoutingProblem/research/comparison_v2_20261021/run02/envs/AttentionModel/bin/python -B /home/hzeng/project/MASKCO-Main/C-VRP_Cold-chainVehicleRoutingProblem/research/comparison_stage3_20261022/run10_six_methods_dev72/recovery_preparation/workspace/C-VRP_Cold-chainVehicleRoutingProblem/tools/run_dev72_batch.py --plan /home/hzeng/project/MASKCO-Main/C-VRP_Cold-chainVehicleRoutingProblem/research/comparison_stage3_20261022/run10_six_methods_dev72/recovery_r1/plan.json > /home/hzeng/project/MASKCO-Main/C-VRP_Cold-chainVehicleRoutingProblem/research/comparison_stage3_20261022/run10_six_methods_dev72/recovery_r1/batch.log 2>&1
code=$?
printf "%s\n" "$code" > /home/hzeng/project/MASKCO-Main/C-VRP_Cold-chainVehicleRoutingProblem/research/comparison_stage3_20261022/run10_six_methods_dev72/recovery_r1/batch.exit
exit "$code"
```

Excel：`workbook/outputs/01a15de6/MASKCO_对比方法_数据集与指标总表_v9.xlsx`。保留v8，新增4页并更新六方法主表；23份预览已实际检查，公式错误0。原ALNS导入失败按进程尝试计1/13，12次有效搜索全部成功，导入失败不当作算法无解。原批失败、恢复授权、预算与日志全部保留。

交付时间：2026-10-23T11:32:18.366243+00:00；独立重放及报告阶段已用580.06秒，小于1800秒。run10求解与重放tmux均已退出，记录见`terminal_sessions.json`。未追加实验或开启周期监控；正式测试、提交和推送关闭。
