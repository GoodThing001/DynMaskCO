# 实际入口、资格与回收契约

## 绝对路径

|对象|路径|
|---|---|
|本地Python|D:\AA_Py\A_Anaconda\python.exe|
|本地调度|D:\PyCharm_\MASKCO-Main\research\paper_preparation_20261023\bottleneck_plan\route_block_economic_split_prepared_20261109\runtime\dispatch.py|
|禁用计划|D:\PyCharm_\MASKCO-Main\research\paper_preparation_20261023\bottleneck_plan\route_block_economic_split_prepared_20261109\plan_DISABLED.json|
|未来授权记录|D:\PyCharm_\MASKCO-Main\research\paper_preparation_20261023\bottleneck_plan\route_block_economic_split_prepared_20261109\authorization_once.json|
|未来执行活动账|D:\PyCharm_\MASKCO-Main\research\paper_preparation_20261023\bottleneck_plan\route_block_economic_split_prepared_20261109\execution_activity_once.json|
|远端项目|/home/hzeng/project/MASKCO-Main|
|远端Python|/home/hzeng/envs/MASKCO_env/bin/python|
|独占远端根|/home/hzeng/project/MASKCO-Main/_rbs01r|
|远端工作目录|/home/hzeng/project/MASKCO-Main/_rbs01r/w|
|工作器|/home/hzeng/project/MASKCO-Main/_rbs01r/w/C-VRP_Cold-chainVehicleRoutingProblem/scripts/static_profit/canonical_split_entry.py|
|获批计划|/home/hzeng/project/MASKCO-Main/_rbs01r/w/execution.json|
|获批scope|/home/hzeng/project/MASKCO-Main/_rbs01r/w/scope.json|
|检查点目录|/home/hzeng/project/MASKCO-Main/C-VRP_Cold-chainVehicleRoutingProblem/research/fixed_adapt_repeat_20261022/repeat02/outputs/panel/training/f0_r0/checkpoint|
|scope许可对象|/home/hzeng/project/MASKCO-Main/C-VRP_Cold-chainVehicleRoutingProblem/research/fixed_adapt_repeat_20261022/repeat02/outputs/panel/training/f0_r0/checkpoint/checkpoint.json|
|工作器catalog|/home/hzeng/project/MASKCO-Main/_rbs01r/w/checkpoint_catalog.json|
|远端输出|/home/hzeng/project/MASKCO-Main/_rbs01r/outputs|
|远端日志、退出码|/home/hzeng/project/MASKCO-Main/_rbs01r/run.log、run.exit|
|远端打包|/home/hzeng/project/MASKCO-Main/_rbs01r/recovery/evidence.zip|
|本地批次|D:\PyCharm_\MASKCO-Main\C-VRP_Cold-chainVehicleRoutingProblem\results\static_delivery\route_block_economic_split_20261109\attempt01|
|本地回收|D:\PyCharm_\MASKCO-Main\_rbs01\recovered|

Windows本地路径使用Path；远端地址使用PurePosixPath。脚本UTF-8/LF，Python始终-B -X utf8。启动与加载按真实目录解析，不依赖调用者工作目录。catalog作为载荷根成员，资格和加载共用checkpoint_record→checkpoint_metadata，冻结加载器不修改。

## 资格、加载与资源

未来调度读取原连接配置，凭据不输出。唯一资源准入检查原5090 GPU空闲显存≥5120MiB、可用RAM≥4GiB、磁盘≥10GiB；从允许CPU中选一个逻辑CPU，记录共享GPU实际设备与负载，不清空其他作业。真实远端依赖导入由preflight_command完成，未通过直接停止。

taskset和单线程环境在数值库导入前生效。神经工作器JAX_PLATFORMS=cuda、CUDA_VISIBLE_DEVICES为获准共享GPU，XLA预分配关闭；ALNS子进程仅CPU。不能将本批表述为全部方法纯CPU。

调用链：dispatch.execute→资源准入及preflight→tmux job.sh→canonical_split_entry.main/run→一次load→Backend.solve→solve_neural→block_search.run_online_cell→原C→block_core.refine。ALNS由同一工作器唯一子分支启动，父子使用同一rbs_budget整数。

准入只检查依赖、原配置与角色、清单及检查点元数据/可读性；实际权重加载和两次既定预热前向只发生在正式工作器load。加载失败也保存已知计数与原异常，不能另起加载测试后重启。

## 时限与完成状态

本地活动从execute入口开始，包含计划、连接、传输、等待自有工作器、回收和报告。1800秒传输/资格/加载共用；实际工作器进入时建立perf_counter硬截止，跨机器传剩余秒数。搜索60秒、单元68秒、矩阵外层附加2432秒、远端审计3600秒、本地打包到报告3600秒以及共享928秒同时受36000秒累计保护。

正常局部/全局算法截止返回已有合格incumbent。请求池、资源保护、68秒、程序异常和独立审计不一致都传播，停止下一行。controller_status.json是单元完成的权威状态；已保存候选不等于完成，超时不能先计成功后继续。

生产者load/search/post独立写收据，汇总receipts.jsonl再逐项与原件重建；请求、缓存、直接计算、底层尝试、独立复算和前向分别核对。缺失为UNKNOWN。decision为NOT_COMPLETE、非零退出、费用无法重建或回收未闭合时，整体不能COMPLETE。

## 退出、封包、回收

run.exit是工作器结束依据。异常分支仅管理本批owned.pid对应的进程组，校验命令和进程组身份后TERM并确认退出；关闭SSH不等于退出。无本批部署则回收NOT_APPLICABLE；已部署但无数值输出仍可回收部署/启动原件，不伪造成数值结果。

确认退出与最终状态/费用落盘后，collector只创建一次recovery目录及evidence.zip。archive成员和包外传输回执分开。下载后finalize_delivery核对成员及身份，保留包内最终状态；不静默覆盖任何已回收目录或成员。

collector、下载、核对、报告共用本地3600秒，不重置。远端审计与本地回收总预留7200秒在线不可借用。失败回收仍属同次控制器，不是数值重试。first_error、worker_error、numerical_exit、recovery_error和最终费用状态分别保存。

远端资格仍为PENDING；本轮仅人工替身验收此调用链。
