# 固定冷链MASKCO条件性重复评估 v1

2026-10-22。状态：**FAILED_INCOMPLETE_NO_PERFORMANCE_DATA**。首项f0_r0训练触及1800秒保护，子退出124，主退出1并停止后续启动。完成模型0/12、求解0/705，主要ΔU为NOT_COMPLETE。12份输出和7份根证据已下载并逐件SHA核验；没有最终检查点或新求解路线。[本轮总汇报](../../results/static_delivery/fixed_adapt_repeat_20261022/RESULTS.md)；[机器可读汇总](../../results/static_delivery/fixed_adapt_repeat_20261022/report_summary.json)。零自动重试，已汇报并暂停监控。

## 研究身份与冻结边界

研究问题为：固定公开基准、冻结业务目标与明确算力条件下，基础冷链MASKCO适配的净效益、稳定性和计算成本。方法身份仍为MASKCO静态冷链任务适配；比较固定ALNS及原随机四邻域VNS，不称强基线。新协议标识FIXED-COLD-CHAIN-MASKCO-CONDITIONAL-REPEAT-v1，具体化收口文档的评估草案，旧草案和72项模型/数据/分析封存均保留原字节。只读上游不改，模型、教师、CE、AdamW、精度、修复、严格计时与接受规则不改。

四个几何均有开发可见性。每折仅使用原train教师和原validation角色，不访问outer-test，不恢复“未见空间”身份；仅支持既有开发基准上的条件性重复观察。正式101—110关闭。

## 执行登记

|fold|训练根种子（repeat0/1/2）|shuffle种子|原训练例/六条件教师|validation例数|
|---|---|---|---|---:|
|0|2000/2010/2020|2001/2011/2021|38/228|4|
|1|2100/2110/2120|2101/2111/2121|20/120|23|
|2|2200/2210/2220|2201/2211/2221|9/54|15|
|3|2300/2310/2320|2301/2311/2321|27/162|5|

初始化与mask使用根种子2000+100×fold+10×repeat；shuffle使用根种子+1。每模型从头1440更新，只保存最终检查点，无额外恢复检查更新、不选最好权重。搜索种子固定3000/3001/3002。共12训练、17280更新；423次神经求解、141次ALNS、141次原VNS，各严格60秒。经典控制每实例/搜索种子只运行一次。

本轮模型身份与数据角色分开：训练权限仅对应折所有train及该折教师；求解权限为本折validation和唯一train预热例，检查点来源可核对全train元数据但不据此扩大实例读取；读回审计每次仅一个validation任务。所有权限复用experiment_scope的Scope，不生成第二套守卫。

先完成12次训练，在任何新评估结果产生前锁定全部最终检查点身份；然后逐折运行。每个“实例×搜索种子”块包含3权重、ALNS和VNS五臂，按预登记循环起点与交替方向平衡。逐单元新任务/独立缓存，共同确定性在线初解。神经一张5090+指定单CPU、线程1；经典使用同CPU的CPU-only子进程，不运行GPU。

训练样本/掩码、真实模型初始化种子均记录；独立训练重复估计初始化/样本/掩码联合波动，搜索重复估计固定权重下的限时搜索波动，不增加独立几何样本量。教师池固定，不估计标签生成波动。

## 预算与运行上限

旧v4账本不改。新v5保留旧累计并登记12个新权重：基础fold0=12+3=15/15（一次性例外）；fold1=5/12；fold2/3=4/12。ALNS/VNS仍fold0各4/12、其他折各1/12，不增额度；预登记搜索重复归原配置。D/F及失败历史不退款、不迁额。当前15包含此次3项预留，不表示3项已运行完成。

每训练作业1800秒；每模型加载/JIT120秒；每求解60秒有效incumbent、75秒单元保护；独立读回评价7200秒；主进程总保护84000秒，排队另计。所有作业串行，CPU/线程1。任一主作业失败停止后续启动，原退出码/日志/已完成与未启动清单保留，零自动重试；不增加试跑。

资源修订：用户明确允许共享5090，不要求整卡空闲，也不以其他研究计算驻留或GPU利用率为拒绝条件。准入为空闲显存至少5120MiB、CPU采样利用率低于10%、可用RAM至少8GiB、磁盘至少15GiB；JAX不预分配，显存分配比例0.125（本卡约4076MiB）。启动前两次核验GPU UUID、CPU及容量，保留其他任务。启动时0卡空闲6076MiB、共享利用率80%，CPU87。有限作业内每5秒采样共享GPU显存/利用率/整卡功率，非周期自动化；整卡功率不等于本任务能耗。共享负载会影响限时训练完成率和搜索迭代量，实际耗时与负结果照常保留。

## 计时、核验和主要指标

沿timed_search.guided_search和classical_search：初始化、特征、传输、前向、修复、接受前独立审计计入60秒；1/10/60端点仅取审计完成在界内的解。加载/JIT、实例解析/评价器构建、越界、收尾审计、进程与导出分别披露。原子操作迟到不产生有效改善。

唯一主要指标：60秒基础MASKCO−ALNS的几何等权平均配对ΔU。按训练重复→搜索重复→实例→几何顺序平均；同一经典控制不复制成三条独立记录。另报绝对U及各成本、逐几何/实例差、训练均值波动与固定权重搜索波动、失败率、车辆数和完整CPU/GPU/RAM/显存及依赖记录。

全705单元及有效incumbent重新独立核验覆盖、容量、时间窗、连续等待、品质、回仓和金额，并核对端点。缺失不填0，矩阵不完整则主要指标NOT_COMPLETE；完整子集可描述，但不冒充完整结论。无论正负，完成后结束本轮，不追加实验。

## 实现与预检证据

最小种子参数化：crossfold.neural/classical/solve_fixed_case显式传search_seed；training_command显式传train_seed/shuffle_seed；run.py新增可选shuffle-seed，历史默认仍根种子+1；training_data.sample_schedule仅增加显式shuffle种子参数。新fixed_repeat执行器直接复用原ProfitMaskCO/Trainer、partial_batch、sample_schedule、严格求解器和独立评价，不做额外优化器更新。

10项数据无关测试通过：12个根种子唯一、root/mask/shuffle实际RNG、真实训练argv、mock实际1440步训练循环、三个求解方法种子传递、705单元唯一性、范围先拒绝后读取、主子进程失败不重试。实际ZIP239件SHA核对与本地validate_layout/依赖/worker导入通过；原实例/权重读取、真实初解、真实搜索与优化器更新均0。相同239件已在远端解压并逐件核对，validate_layout、依赖及真实worker导入和10项数据无关测试通过；原实例/权重读取及真实训练/搜索均0。另4项资源准入测试确认繁忙但显存足够的GPU可用，CPU/磁盘不足仍拒绝；随后单次启动主矩阵。

## 入口与待执行状态

[机器可读矩阵与源码锁](../../configs/static_delivery/fixed_adapt_repeat_execution_v1.json)；[累计账本v5](../../results/static_delivery/fixed_adapt_repeat_20261022/validation_configuration_registry_v5.json)；[主执行器](../../scripts/static_profit/fixed_repeat.py)；[资源与单次调度](../../tools/fixed_repeat_study.py)；[数据无关测试](../../scripts/tests/test_fixed_repeat.py)。

[实际ZIP本地预检](../../results/static_delivery/fixed_adapt_repeat_20261022/remote/repeat01/local_payload_preflight.json)；[数据包清单](../../results/static_delivery/fixed_adapt_repeat_20261022/remote/repeat01/payload_identity.json)；[传输范围核对](../../results/static_delivery/fixed_adapt_repeat_20261022/remote/repeat01/transfer_scope_review.json)；[远端账户归属](../../results/static_delivery/fixed_adapt_repeat_20261022/remote/repeat01/destination_identity.json)。

远端目标 `/home/hzeng/project/MASKCO-Main/C-VRP_Cold-chainVehicleRoutingProblem/research/fixed_adapt_repeat_20261022/repeat01`；既有SSH用户hzeng拥有该项目根，原dev09/collect01目录存在。数据包包含公开源码/基准和本项目未公开教师、协议及配置，不含凭据/private。用户已明确批准该具体数据包和目的地。原239件包保持不变；单独追加共享资源修订单，仅更改资源准入与显存分配，不更改预算、种子、矩阵、求解规则或零重试策略。

既有m1/WM/热图刷新/四标签替换STOP，偏好采集STOP_COLLECTION_V1，偏好训练NOT_TRAINED；GVNS不追加迭代。周期监控、正式测试、提交和推送关闭。

## 共享启动记录

[共享资源修订单](../../configs/static_delivery/fixed_adapt_repeat_shared_resource_amendment_v1.json)；[单次启动身份](../../results/static_delivery/fixed_adapt_repeat_20261022/remote/repeat01/started.json)；[远端预检](../../results/static_delivery/fixed_adapt_repeat_20261022/remote/repeat01/remote_payload_preflight.json)；[资源准入测试](../../results/static_delivery/fixed_adapt_repeat_20261022/shared_resource_tests.json)。

远端输出 `/home/hzeng/project/MASKCO-Main/C-VRP_Cold-chainVehicleRoutingProblem/research/fixed_adapt_repeat_20261022/repeat01/outputs/panel`；作业内共享负载在同作业outputs/shared_gpu_load.csv。启动前等待/上传/预检与主训练求解分别记录。

已执行单次启动命令：

```powershell
python -B C-VRP_Cold-chainVehicleRoutingProblem/tools/start_fixed_repeat_shared.py start
```

后续只读状态入口（不新建任务、不重启）：

```powershell
python -B C-VRP_Cold-chainVehicleRoutingProblem/tools/fixed_repeat_study.py status
```

## 定时监控与结果收尾授权

用户随后明确要求定时监控、结束后下载分析并总汇报。本聊天原监控automation已更新为“固定冷链MASKCO重复评估监控与总汇报”，ACTIVE，每15分钟检查既有repeat01；不新建重复监控，不重启训练或求解。无变化或无须处理的正常进展保持安静，阶段完成、失败与最终交付汇报。

结束后下载退出码、原日志和结果并核验SHA，确认12模型/705唯一单元及已有独立重算证明。完整时按训练→搜索→实例→几何顺序计算唯一主要ΔU；未完整则NOT_COMPLETE、缺失不填0，保留负结果与全部未启动项。分别分析训练/搜索波动和共享负载下实际完整成本，交付一次总汇报后记录已汇报并暂停监控。大权重按现行工具留远端时明确路径、SHA及未下载事实。

该监控授权只改变此前“周期监控关闭”的操作状态，不改变实验矩阵、预算、种子、运行上限、冻结文件或主失败零自动重试。正式测试、提交和推送继续关闭。

## 本轮结束

本次仅f0_r0有训练尝试，11个后续模型及705次求解均未启动。最后可见活动为XLA单线程编译597配置/30融合；没有训练进度或最终权重，不能确定实际更新数，也不能据此评价算法效益。子作业实测1801.008356秒，主执行器观测1801.444476秒，shell起止窗口1804秒。详细共享负载与资源见本轮总汇报。没有追加训练/搜索、修改运行上限、退款或重置预算；正式测试、提交和推送关闭。
