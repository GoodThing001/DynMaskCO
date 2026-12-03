# 固定冷链MASKCO条件性重复评估v1：结果总汇报

**状态：FAILED_INCOMPLETE_NO_PERFORMANCE_DATA。唯一主要指标NOT_COMPLETE，ΔU未产生。** 首项训练f0_r0触及1800秒保护，子进程退出124；主进程退出1并停止后续启动。未自动重试或追加实验。

## 执行完整性

|项目|已完成/计划|失败|未启动|结论|
|---|---:|---:|---:|---|
|最终1440步模型|0/12|首项训练1次|其余11项|没有生成最终权重；不能把训练计划当成已完成更新|
|基础MASKCO严格60秒求解|0/423|没有启动求解|423|U、成本、可行率和耗时无观测|
|固定ALNS严格60秒求解|0/141|没有启动求解|141|没有同批控制结果|
|原VNS严格60秒求解|0/141|没有启动求解|141|没有同批控制结果|
|独立新路线重算|0份|流程未到达|705求解均缺失|无独立路线核验通过的成绩，不以空集合标PASS|

f0_r0为fold0/repeat0，初始化与mask根种子2000、shuffle2001。训练数据计划包含228个原教师、1440个样本索引及mask20；实际完成更新数没有落盘记录。日志没有120步进度行，不能据此填写实际更新数0或1440。其余登记根种子2010/2020、2100/2110/2120、2200/2210/2220、2300/2310/2320未启动；搜索3000/3001/3002均未执行。

首项失败子进程实际墙钟1801.008356秒，主执行器观测窗口1801.444476秒；shell记录窗口1804秒，起止北京时间为18:14:55—18:44:59（UTC10:14:55—10:44:59）。总保护84000秒未触发，停止原因为首训练单元1800秒上限。

## 失败证据及解释范围

训练日志最后记录XLA自动调优在单线程上编译597个配置、30个融合计算。此后没有保存训练进度、最终检查点或训练指标文件。没有记录显存耗尽错误；自有显存观测峰值778MiB也未触及约4076MiB分配上限。

可确认的是首次训练在未取得编译完成/训练完成证据前超时。首次编译与自动调优是具体可见开销；现有记录不能准确拆分编译和梯度更新时间，不能单独确定单CPU、共享GPU或自动调优设置对超时的因果贡献。这不是MASKCO净效益低于ALNS的证据，也不构成训练稳定性或教师质量结论。

## 硬件、共享负载与成本

|项目|本次观测|
|---|---|
|CPU|Intel Xeon Platinum8455C；亲和性CPU87；OpenMP/BLAS线程1|
|GPU|RTX5090物理0卡，UUID GPU-923b857e-1d9c-df7c-6ce1-1f4518cbcf84；32607MiB；驱动590.48.01|
|共享设置|其他研究任务保留，JAX不预分配，分配比例0.125|
|软件|Python3.10.19，JAX/jaxlib0.6.2，Flax0.10.4，Optax0.2.4，NumPy2.2.6，psutil7.2.1|
|自有资源采样|1602次；进程树RSS观测峰1330.160MiB，自有GPU显存峰778MiB|
|共享0卡采样|361次，间隔约5秒；GPU利用率样本均值72.4737%，范围0—100%|
|0卡共享空闲显存|样本均值5809.557MiB，范围5291—6580MiB|

整卡利用率与功率包括其他任务，不能当本任务独占算力或能耗；约0.501小时的运行窗口也不是实际CPU用户/内核时间或独占GPU计算时长。RSS树求和可能重复共享页，采样峰值只是观测下界。启动前排队、上传和预检没有混入主执行器窗口；这些准备阶段没有连续时长计量，不补造完整准备成本。加载/JIT、编译及梯度更新的独立用时缺失。

## 业务指标与预算

60秒基础MASKCO−ALNS几何宏平均ΔU、各折/实例/种子U与品质损失/距离/制冷分解、车辆数、1/10/60秒端点、训练波动、搜索波动、可行率均为未观测。没有可计算的完整配对子集，不以历史v3结果替代本批，不将缺失填0。

累计预留账本保持基础15/5/4/4；fold0仍是旧12加本次一次性3。12个新登记配置中只有f0_r0已尝试并失败，其余11个未启动，预留不等于已训练或已验证；失败不退款、不重置，其他方法额度不变。

## 回收与核验

本次12份输出原件及7份根日志/退出码/时间记录逐件SHA一致。初始72项科研冻结核验通过；失败后未到达最终冻结核验，不将初始证明冒充首尾核验。全部12个源码锁与当前源文件一致。远端只出现f0_r0训练目录，未出现最终checkpoint.json，也无该实验遗留worker进程。

没有新求解路线、检查点锁或独立路线核验报告可供回收；本批权重未生成，因此不存在本批“已下载权重”或“留远端权重”。原始失败与未启动清单全部保留。没有重新训练、搜索、测试或使用其他角色新数据。

机器汇总：[report_summary.json](report_summary.json)。逐训练、全部705单元、逐折方法及47实例缺项清单：[training_job_status.csv](training_job_status.csv)；[solve_cell_status.csv](solve_cell_status.csv)；[per_fold_method_status.csv](per_fold_method_status.csv)；[per_case_status.csv](per_case_status.csv)。

原证据：[训练原日志](remote/repeat01/outputs/panel/f0_r0_train.log)；[子进程原退出记录](remote/repeat01/outputs/panel/f0_r0_train.log.exit.json)；[主失败记录](remote/repeat01/outputs/panel/failure_all.json)；[原始共享负载](remote/repeat01/outputs/shared_gpu_load.csv)；[结果下载核验](remote/repeat01/download_verification.json)；[根日志下载核验](remote/repeat01/root_download_verification.json)。

本次已执行的回收和分析命令（在项目根目录，重下/重写原件前应先读取现有凭证）：

```powershell
python -B C-VRP_Cold-chainVehicleRoutingProblem/tools/fixed_repeat_study.py status
python -B C-VRP_Cold-chainVehicleRoutingProblem/tools/fixed_repeat_study.py pull
python -B C-VRP_Cold-chainVehicleRoutingProblem/tools/report_fixed_repeat_failure.py
```

## 最终状态

本轮结束：执行失败、矩阵未完成，无性能优胜或稳定性结论。旧v0—v3、全部机制封存、冻结文件及失败原件不改。四个历史可见几何上的原开发证据仍保持原身份，本次没有新增泛化或正式测试证据。m1/WM/刷新/四教师/偏好采集STOP保持，偏好训练NOT_TRAINED，GVNS不追加迭代。主任务不重启，汇报后暂停监控；正式101—110、outer-test、提交和推送关闭。
