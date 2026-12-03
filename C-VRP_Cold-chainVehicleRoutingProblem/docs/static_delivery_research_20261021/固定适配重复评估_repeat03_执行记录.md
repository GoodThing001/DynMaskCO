# 固定适配重复评估：repeat03显式续接

状态：用户于2026-10-23批准执行。现行配置为`configs/static_delivery/fixed_adapt_repeat03_execution_v1.json`，运行状态见`results/static_delivery/fixed_adapt_repeat03_20261022/current_run_state.json`。repeat01、repeat02失败状态和原件保留。

## 模型与预算

|来源|模型|训练根种子|处理|
|---|---|---|---|
|repeat02|f0_r0/r1/r2|2000/2010/2020|原路径只读引用，各1440更新，不再训练|
|repeat02|f1_r0/r1/r2|2100/2110/2120|原路径只读引用，各1440更新，不再训练|
|repeat03|f2_r0/r1/r2|2200/2210/2220|各从0训练1440更新|
|repeat03|f3_r0/r1/r2|2300/2310/2320|各从0训练1440更新|

mask种子等于训练根，shuffle为根+1。教师使用repeat02工作区内对应折的既有合法池，原地只读复用；继承权重按repeat02的`checkpoint_catalog.json`映射到原目录。远端预检逐份核对元数据、种子、训练步数、教师身份、default精度证明，以及权重和优化器文件的实际SHA；不反序列化或推进优化器。

基础谱系累计仍为**16/5/4/4**，账本直接引用repeat02的`validation_configuration_registry_v6.json`及其原SHA。本次配置收费0，沿用剩余6个模型原预留。运行尝试、成功训练数和累计配置数分别登记；失败不退款、不重置。既有6模型成功、6模型未启动、求解0/705是续接基线。

## 执行与资源

每个新模型沿用原`staged_repeat.prepare_or_train`与Trainer更新函数：编译准备最多4个可用逻辑CPU/1800秒；单CPU初始化、lower和实际缓存加载300秒；准确1440更新1800秒；保存导出300秒。训练含逐批特征、传输、更新和同步，首步、每120步及保存立即刷新。复制repeat02持久编译缓存到本批独立目录，逐模型保留实际命中证据；单CPU加载未实际命中即失败停止。

共享5090，不停止其他任务。实际GPU UUID和指定训练/求解单CPU见`remote/repeat03/resource_runtime.json`。门槛保持显存≥5120 MiB、可用内存≥8 GiB、磁盘≥15 GiB、指定逻辑CPU利用率<10%；编译准备从既有主机CPU许可中选最多4个利用率<10%的逻辑CPU。线程均为1，JAX预分配关闭，比例0.125，自动调优level4。

新模型或每折求解进程启动前检查资源。不足则写`WAITING_RESOURCE`，每60秒复查；资源探测及等待累计最多43200秒。达到上限写`WAITING_RESOURCE_LIMIT`和剩余清单。排队不占子进程阶段和求解预算，单列并计入端到端墙钟。运行阶段失败即停止后续启动，零自动重试。

沿用120000秒有效执行外层余量，另加43200秒排队额度，主保护**163200秒**。新任务分项上限：训练25200、求解705×75=52875、加载1440、折进程余量120、独立审计7200，合计86835秒；余量不用于增加训练步数、求解秒数或实验单元。独立tmux为`maskco_fixed_adapt_repeat03`，输出为远端`research/fixed_adapt_repeat_20261022/repeat03/outputs`。

## 求解与分析

六个新模型保存完成后，12个最终检查点路径、元数据SHA和文件SHA形成`checkpoint_lock_before_evaluation.json`；之后才执行原705单元：基础423，ALNS141，原VNS141。原705单元、分块平衡顺序、搜索种子3000/3001/3002、共享在线初解、独立缓存和60秒严格计分保持不变。

本批代码仅增加续接、资源排队及检查点路径解析。模型、CE、AdamW、教师、mask20、remove10/top8、精确修复、严格改善接受及独立评价均不变。正式101—110和outer-test关闭；周期监控保持暂停，不提交或推送。

完整需满足12份1440步检查点身份锁、705个唯一有效单元和独立复算`PASS_FULL_705`。唯一主要指标仍按训练重复→搜索重复→实例→四几何等权汇总60秒基础MASKCO−ALNS的配对ΔU；不选择最好权重、不复制经典结果、不混入历史成绩。训练及搜索波动、逐几何表现、品质/距离/制冷分解及车辆数按原方案交付。未完整则主要指标`NOT_COMPLETE`，缺失不填0。

成本汇总包含repeat01失败、编译诊断、repeat02、repeat03；分别列出排队、编译、缓存加载、更新、导出、加载/JIT、求解、审计和收尾。本批完整求解结果与旧结果保持分开；四个历史可见几何上的条件性重复观察不支持未见空间泛化结论。

## 已执行预检与入口

本地、远端真实解压目录的布局、依赖和worker导入通过；显式白名单30项数据无关测试通过，原实例、权重读取、初解构造、更新和搜索计数均为0。继承检查点核对是单独的只读证据步骤，见`remote/repeat03/inherited_preflight.json`。

```powershell
python -B C-VRP_Cold-chainVehicleRoutingProblem/tools/repeat03_study.py register
python -B C-VRP_Cold-chainVehicleRoutingProblem/tools/repeat03_study.py stage-local
python -B C-VRP_Cold-chainVehicleRoutingProblem/tools/repeat03_study.py deploy
```

增量传输10件、68141字节，不含凭据、教师路线文件或权重；运行包基于服务器原有包重建，实际教师读取指向repeat02。新增测试覆盖继承模型训练拒绝、旧路径映射、累计排队、12小时停止及主阶段失败后不再启动。既有阶段、种子及原工作器测试沿用显式白名单。

`start`仅可执行一次，实际启动证据以`remote/repeat03/started.json`为准。`status`只观察现有作业，`pull`只回收结束后的原件与SHA；均不触发补跑。权重/优化器大文件如留在远端，汇总明确列路径、SHA与未下载事实。

## 单次启动记录

已执行`python -B C-VRP_Cold-chainVehicleRoutingProblem/tools/repeat03_study.py start`及只读`status`。UTC 2026-10-23T01:57:16创建启动记录；GPU0 UUID `GPU-923b857e-1d9c-df7c-6ce1-1f4518cbcf84`，指定CPU18。启动快照显存5573 MiB。随后执行器进入`WAITING_RESOURCE`：首模型f2_r0尚未启动，指定CPU的总利用率高于10%；每60秒复查，显存门槛保持不变。继承6、已新训练0/6、求解0/705。实际进展以状态JSON和远端日志为准。

复查已执行入口：

```powershell
python -B C-VRP_Cold-chainVehicleRoutingProblem/tools/repeat03_study.py status
```

## 周期监控授权

用户于2026-10-23开启repeat03周期监控。原heartbeat `automation`已更新为ACTIVE，每15分钟检查既有repeat03；不新建重复任务、不启动或恢复主作业。结束后回收原件、核验、分析并总汇报一次，写已汇报标记后暂停。该授权替代本记录此前周期监控关闭状态，其他实验边界和预算不变。

用户于2026-10-23调整repeat03监控：不再每15或30分钟检查/汇报，原automation下一次定于北京时间2026-10-24 01:00；若仍正常运行，静默改为02:00再查，此后按预计完成时刻安排、间隔至少1小时。仅异常与最终交付通知，完成后暂停原automation。预算、资源准入、实验与零自动重试边界不变。该安排覆盖此前每15分钟周期监控。

用户最新要求：repeat03原automation改为每6小时检查一次，保持ACTIVE；覆盖此前每15分钟及预计完成时刻01:00/02:00安排。不额外缩短轮询间隔，正常推进和排队不通知，仅异常或最终总汇报通知，汇报后暂停。实验、预算、资源准入和零自动重试边界不变。

repeat03于北京时间2026-10-24 00:40:08正常结束，退出0；继承6模型、新训练6模型、共12个1440步检查点锁与705单元全部完成。独立审计PASS_FULL_705，重算60,128个有效incumbent；72冻结首尾一致。主要几何宏平均MASKCO−ALNS为−119.0165 U，基础259363.9246 U、ALNS259482.9411 U、原VNS259243.4269 U；47例均值对ALNS 4胜43负，对原VNS 39胜8负。完整报告为扩展内`results/static_delivery/fixed_adapt_repeat03_20261022/RESULTS.md`；2221件输出与6根原件SHA通过、21源码/计划/账本身份一致，自有工作器已退出。24件权重/优化器大文件（两批各12）留原远端路径，目录与SHA见checkpoint_catalog.json。本轮结束不追加实验，预算16/5/4/4不变；正式测试、提交和推送关闭。

repeat03总汇报已交付，reported_once标记已保存，原automation已PAUSED；不重复通知，不启动后续实验。
