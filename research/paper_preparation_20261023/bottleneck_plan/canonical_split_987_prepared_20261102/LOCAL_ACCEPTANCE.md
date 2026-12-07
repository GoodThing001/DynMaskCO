# 本地实际入口验收

**PASS_LOCAL_INTERFACES，REMOTE_QUALIFICATION_PENDING。** 25个不同接口用例均通过；受影响部分的后续回归与原日志一并保存在`regression/`。实际用例源码为`D:/PyCharm_/MASKCO-Main/_ces01/runtime/test_canonical_split.py`。

|合同|实际覆盖|
|---|---|
|矩阵与来源|直接继承987行、新槽位ID/source_slot_id/行序，423 S_C＋423 B＋141 ALNS，12终点、三搜索种子和四折validation角色|
|正常入口|实际CLI check-local通过；正常run拒绝未授权plan且不创建outputs；控制器未授权不触碰运输|
|数值绑定|C仅为显示名，实际神经求解接收mode=S_C；三个Split模块与旧实际版本逐字节一致|
|折编排|实际run用接口替身走987行，按fold块各加载r0/r1/r2一次，顺序一致，无旧接入，离折释放|
|预算|父进程显式传入987预算；逐池临界值、单元独立/前向保护，ALNS收到真实剩余池及同一批准预算|
|合账|实际ALNS父入口的成功、异常及父保护路径，各只合账一次；子入口外层异常也保存已发生费用|
|落盘|真实记录器首次创建、进度覆盖、成功终点、失败history；实际load/solve_neural失败保存生产费用和唯一receipt|
|未知项|缺生产记录、计数字段或累计启动数保持UNKNOWN，已知非零费用保留，不KeyError、不以0补缺|
|退出码|实际报告CLI业务STOP为0，工作器非零传递为非零，交付不完整为非零；控制器启动前故障非零|
|观察隔离|只读断连不发送停机信号、不调用回收重试、不重启工作器；独立观察入口拒绝未授权计划|
|业务判定|987项不完整不能通过；共享ALNS、25U、3/4几何、最差−25U及三个训练重复一致性边界|
|实际装包|真实package_payload无重复成员，所有打包模块等于当前源码；打包入口实际check-local通过|
|回收链|实际collector在目录w读取manifest；无outputs时保留根日志；实际finish_delivery完成归档→下载替身→核对→解压→报告|
|shell静态合同|新job字节LF、无BOM、正确Python/worker_entry/plan路径，保留rc=$?、run.exit、exit "$rc"|
|累计时间|内存计划替身验证扣除准备耗时、交付预留1800秒、新UTC起点；旧过期截止被拒绝，磁盘scope仍为DRAFT|

完整987条结果夹具使用任意抽象分值和结构化节点标记；没有物理坐标、需求、时窗或真实路线评价。归档B记录仅读取整数计数/金额用于接口核对。未生成客户实例，也未把测试动作数作为实验样本。

本地归档/解压试验使用Windows Python标准库。没有在Linux服务器上执行bash、信号、依赖、资源或权重资格检查，不能据本地PASS声称这些已通过。实际GPU性能、加载/JIT耗时和987项是否能在预算内完成仍待未来授权运行。
