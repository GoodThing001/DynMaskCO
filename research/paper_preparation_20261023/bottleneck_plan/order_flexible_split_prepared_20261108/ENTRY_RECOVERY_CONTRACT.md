# 实际入口与回收合同

本地唯一调度入口：
`D:/PyCharm_/MASKCO-Main/research/paper_preparation_20261023/bottleneck_plan/order_flexible_split_prepared_20261108/runtime/dispatch.py`

未来远端工作器：
`/home/hzeng/project/MASKCO-Main/_ofs01r/w/C-VRP_Cold-chainVehicleRoutingProblem/scripts/static_profit/canonical_split_entry.py`

远端Python：`/home/hzeng/envs/MASKCO_env/bin/python`。本地Python：`D:/AA_Py/A_Anaconda/python.exe`。所有Python命令使用 `-B -X utf8`，Linux脚本LF。工作器模块保留项目相对层级，project_paths在隔离w根解析原扩展及MASKCO目录；路径不依赖调用者工作目录。

远端输出 `/home/hzeng/project/MASKCO-Main/_ofs01r/outputs`，远端一次归档 `/home/hzeng/project/MASKCO-Main/_ofs01r/recovery/evidence.zip`。本地交付目录为 `D:/PyCharm_/MASKCO-Main/C-VRP_Cold-chainVehicleRoutingProblem/results/static_delivery/order_flexible_split_20261108/attempt01`；回收展开目录 `D:/PyCharm_/MASKCO-Main/_ofs01/recovered`。这些数值目录本轮均不创建。已有目标一律停止，不换目录重试。

## 检查点与载荷

唯一检查点为f0_r0，训练种子2000、1440步，原repeat02目录：
`/home/hzeng/project/MASKCO-Main/C-VRP_Cold-chainVehicleRoutingProblem/research/fixed_adapt_repeat_20261022/repeat02/outputs/panel/training/f0_r0/checkpoint`

许可artifact.path是该目录下的checkpoint.json，加载目录是上述目录，权重为weights.npz，优化器不读取。资格和加载共同调用checkpoint_record，再经冻结checkpoint_metadata核对许可及训练来源。清单源为原fixed_adapt_repeat03_20261022/checkpoint_catalog.json，未来部署到w/checkpoint_catalog.json并由资格程序消费；原目录与摘要没有改写。

冻结源码依赖来自已成功批次使用的feasible_archive_campaign_20261030/attempt01/payload.zip。未来才构建执行载荷，补入本包实际runtime、38个允许实例、冻结配置、FREEZE_LOCK及fold定义。DEPENDENCY_MAP.json列出静态核对的文件位置；本地测试只导入无数据入口，真实JAX/Flax、ALNS库、GPU资源及检查点远端可读性均为PENDING。

## 资格、运行和失败

未来调度必须经工具级require_escalated批准。调度器核对本地验收的实际源码，读取新的明确批准文件，建立新的活动会话。只连接原配置一次，执行资源与真实依赖、目录、许可和检查点资格；共享5090显存至少5120MiB、RAM至少4GiB、磁盘至少10GiB，选择一个逻辑CPU，记录CPU和GPU共享负载，不等待资源或修改共享环境。

加载前固定单CPU、单线程与GPU后端。神经臂一个共享GPU，ALNS子进程设置CPU后端和空CUDA可见设备。加载/JIT包含原两次前向一致性检查，单独计费；正常加载后380项按固定顺序一次运行。每单元独立缓存、随机流和时钟。

任何资格、工程、审计、资源或请求保护失败停止下一单元。原始异常栈、阶段、退出码、当前费用与可用轨迹落盘；正常0.5/60秒截止返回已审计incumbent。失败收据也进入费用重建，不能当作完整数值结果。原失败和回收失败分开保存。

唯一tmux会话为order_flexible_split_20261108_once。启动脚本记录自有进程组PID及最终run.exit；确认run.exit后才封包。观测失败时只允许确认或终止该组，必要恢复连接仅用于停止确认与回收。没有退出证明不封包。打包一次，下载后校验已消费的载荷/归档成员身份；本地验证与报告在有硬超时的自有子进程中完成。失败报告子进程非零不等于允许重试。

下载核对、独立审计、费用闭合、矩阵完整全部成立才作最终业务判定。完整业务STOP允许控制器退出0；NOT_COMPLETE或回收失败必须非零。FINALIZE原件、包外传输回执和本地activity_close分别保存，不覆盖包内最终状态。

未来调度在读取执行计划和建立输出目录之前先新建execution_activity_once.json；计划解析失败或目标已存在也保留本次首因和实耗。该记录只能由本次会话更新，存在时拒绝再次执行。每个单元的controller_status.json是完成状态依据；候选已保存但外层保护不合格时仍为NOT_COMPLETE。

本轮状态仅LOCAL_ACCEPTANCE / PREPARED_NOT_AUTHORIZED；本地验收不代表远端资格或研究收益。
