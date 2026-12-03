> **repeat02最终状态：FAILED_INCOMPLETE_RESOURCE_ADMISSION，主要指标NOT_COMPLETE。** fold0/1共6个模型各完成1440更新，剩余6模型及705求解未启动。第7模型前GPU可用5031 MiB低于登记5120 MiB（差89 MiB），主退出1，未重试。主墙钟3小时8分7秒；356件输出和6件根文件SHA通过，23件源码身份一致，12个权重/优化器文件保留远端。预算16/5/4/4不变，已结束并暂停监控。[最终报告](../../results/static_delivery/fixed_adapt_repeat02_20261022/RESULTS.md)；[检查点目录与SHA](../../results/static_delivery/fixed_adapt_repeat02_20261022/checkpoint_catalog.json)。下方运行/监控开启为历史状态；正式测试、提交和推送关闭。

# 固定适配重复评估 repeat02 执行记录

状态：**STARTED_ONCE**。用户明确授权的显式恢复批次；repeat01保留`FAILED_INCOMPLETE_NO_PERFORMANCE_DATA`，原退出码、日志和账本不变。repeat02不是额外试训，f0_r0是12个目标模型之一。

最近一次只读观察：f0_r0编译准备250.700秒（目标图未命中并在该阶段完成编译）；单CPU加载195.347秒，目标图实际命中。已完成120/1440更新，训练计时130.650秒；完成模型0/12、求解0/705，尚无本批性能结论。该数字是进度快照，不是完成或ETA。后续状态以远端日志和显式status入口为准。

## 矩阵与预算

原研究问题、教师池、骨干、CE、AdamW、训练default、推理highest、mask20、remove10/top8、精确修复、严格改善和独立评价不变。训练根2000+100×fold+10×repeat，mask同根、shuffle根+1；搜索3000/3001/3002。

4折×3个从头训练权重，各1440更新，仅保存最终权重。先完成并保存f0_r0、seed2000，再顺序完成其余11模型；全部12模型身份锁定后才执行原705单元顺序：神经423、ALNS141、原VNS141，各严格60秒。经典控制不按权重复制。无历史性能结果混入。

新账本v6从原v5追加f0_r0重新尝试1项，基础累计**16/5/4/4**；fold0历史12+原例外3+本次1=16。其他11个未启动模型沿用原预留，不重复收费或退款；ALNS/VNS及其他方法额度不变。失败仍计费，不以新目录或批次重置。

唯一主要指标仍为60秒基础MASKCO−ALNS几何等权平均配对ΔU，按训练重复→搜索重复→实例→四几何汇总。四个几何已具有历史开发可见性；仅是条件性重复评估，正式101—110与outer-test关闭。缺失不填0，未完整则主要结论NOT_COMPLETE。

## 每模型阶段与计时

|阶段|执行资源|保护|内容|
|---|---|---:|---|
|编译准备|1—4个当前可用逻辑CPU、同一共享5090|1800秒|同折教师与首批构造、同种子初始化、原Trainer._step.lower和compile；更新0|
|加载|指定单CPU、同一GPU的新进程|300秒|从0初始化、教师及原随机流、lower和持久缓存读取；要求目标jit_update实际命中|
|训练|相同指定单CPU、同一GPU|1800秒|重新逐批构造特征、传输、原Trainer.step、1440次原更新、同步、指标与即时进度|
|保存/导出|相同指定单CPU|300秒|最终参数变化确认、权重及优化器、1440步指标和检查点元数据|

加载成功后，将该Trainer自身原更新图编译得到的可执行对象直接绑定至其`_step`，原Trainer.step函数保持不变，训练阶段不走目标图JIT分派。加载实际命中证据为目标图日志与JAX缓存命中事件；准备与加载逐模型分别记录，不能假定种子间必然命中。训练期间若出现目标图缓存编译请求则停止。

更新数从0开始。首步及120/240/…/1440步立即flush/fsync进度；保存完成即时记录。更新及同步完成后检查截止，迟到的第1440步也不能进入成功导出。每个阶段另有父进程保护，保留原返回码及保护原因；任何主阶段失败停止后续启动，零自动重试，不追加诊断、种子或补跑。

阶段内耗时、子进程完整墙钟、阶段间启动/收尾开销和整个主作业墙钟分别保留。最坏分项保护为12×4200+705×75+12×120+4×30+7200=**112035秒**；主保护**120000秒**，剩余7965秒覆盖冻结审计、调度、进程启动及收尾。排队、部署及预检另计；不宣称这些分项是实际训练速度或预计完成时间。

## 资源与部署

远端目录：`/home/hzeng/project/MASKCO-Main/C-VRP_Cold-chainVehicleRoutingProblem/research/fixed_adapt_repeat_20261022/repeat02`。

独立tmux：`maskco_fixed_adapt_repeat02`。启动使用GPU0，UUID `GPU-923b857e-1d9c-df7c-6ce1-1f4518cbcf84`；单CPU为9。共享GPU，不以利用率或其他任务驻留作为拒绝条件；入场可用显存5774 MiB、共享利用率100%。显存准入≥5120 MiB、RAM≥8 GiB、磁盘≥15 GiB；初始指定CPU需两次快照占用均<10%。每模型编译再次选择最多4个可用核并保存快照。JAX显存比例0.125、预分配关闭，OMP/BLAS线程1，autotune_level=4。

在服务器内只读复用原239件数据包，上传7件新增执行代码、显式测试及登记文件，不重新外传教师或原数据。诊断持久缓存复制至repeat02独立缓存后使用；诊断原缓存和封存保持不变。组合运行包246件逐件SHA、本地与远端实际解压布局、依赖、入口及24项无数据测试通过；真实实例读取、权重读取、初始化路线、搜索和优化器更新均0。测试覆盖原种子与705矩阵、只编译、范围门禁、预编译分派、精确计数、假时钟及失败停止。

作业内有限资源采样保留自有进程树内存/显存及共享GPU负载；它不创建或恢复周期自动化。整卡功率包含其他任务，不能当作本任务能耗。不停止或抢占其他研究任务。

## 证据与入口

[执行配置及源码锁](../../configs/static_delivery/fixed_adapt_repeat02_execution_v1.json)；[累计预算v6](../../results/static_delivery/fixed_adapt_repeat02_20261022/validation_configuration_registry_v6.json)；[实际包身份](../../results/static_delivery/fixed_adapt_repeat02_20261022/remote/repeat02/payload_identity.json)；[远端预检](../../results/static_delivery/fixed_adapt_repeat02_20261022/remote/repeat02/remote_preflight.json)；[启动身份](../../results/static_delivery/fixed_adapt_repeat02_20261022/remote/repeat02/started.json)。

已执行命令（项目根目录）：

```powershell
python -B C-VRP_Cold-chainVehicleRoutingProblem/tools/repeat02_study.py register
python -B C-VRP_Cold-chainVehicleRoutingProblem/tools/repeat02_study.py stage-local
python -B C-VRP_Cold-chainVehicleRoutingProblem/tools/repeat02_study.py deploy
python -B C-VRP_Cold-chainVehicleRoutingProblem/tools/repeat02_study.py start
python -B C-VRP_Cold-chainVehicleRoutingProblem/tools/repeat02_study.py status
```

最终完整性须同时满足退出0、12个1440步最终检查点身份锁、705唯一单元、`PASS_FULL_705`及全部有效incumbent独立重算。覆盖、容量、时间窗、连续等待、品质、回仓和金额仍由原冻结评价器独立重算。失败保留原件与未完成/未启动项，不用局部结果代替完整主要指标。

既有m1、WM、热图刷新、四标签替换STOP；偏好采集STOP_COLLECTION_V1、训练NOT_TRAINED；GVNS不追加迭代。正式测试、周期监控、提交和推送保持关闭。

## 2026-10-23监控授权

用户明确要求未结束则启用定时监控，结束后汇报。原automation已更新为repeat02每15分钟heartbeat并设为ACTIVE，不新增重复监控。仅观察现有批次；完成或失败后下载原件、核验及分析，报告一次后暂停。实质阶段变化和失败通知，状态未变保持安静。当前3/12模型完成，第4个模型f1_r0已完成首步，0/705求解。主失败零自动重试、原预算与冻结边界不变；正式测试、提交和推送仍关闭。
