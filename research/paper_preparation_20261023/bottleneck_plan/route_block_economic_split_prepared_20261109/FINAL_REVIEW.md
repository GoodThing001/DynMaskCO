# 最终入口、候选池、时间和预算复核

LOCAL_ACCEPTANCE / PREPARED_NOT_AUTHORIZED。本轮交付是固定包准备；远端资格PENDING。

|复核对象|实际实现与结论|
|---|---|
|唯一入口|dispatch.py run→canonical_split_entry.main/run→solve_neural→block_search；ALNS同一父入口子分支，非零退出先合并消耗再传播|
|原C与冻结模块|c_search、split_core、split_records、swap_split_core与OFS锁定副本逐字节一致；新增路径仅本包|
|8＋8池|candidate_pool按完整排列去重，距离前8＋剩余均匀无放回8；小池全取、同分字典序、非正分不删除|
|D/G公平域|同一候选函数和无臂局部随机种子；同输入同池，不消费B随机流；各单元缓存隔离|
|显式序列|explicit_split直接向enumerate_arcs和dag_partition传入π'；pair仅子集，原切点回退；不重新规范排序|
|经济排序|所需全部pair按评分截止完成才登记值；UNKNOWN不是0；正分优先，其余距离回退；实际访问顺序变化单列作为机制暴露|
|触发边界|原C触发序号必须增加1且为1—8；第9/10次不调用，无模块接受递归|
|计时|同步后任务构造前60秒；C返回立即t_C，局部t_C+0.5、评分t_C+0.15，虚拟迟到审计不进入history|
|原子越界|记录实际耗时和overrun，正常截断保留此前已接受解；请求/审计/外层保护传播为失败|
|资格与加载|传输、资格和加载共用1800秒；真实工作器本机进入时起算硬截止；跨机只传剩余额度|
|矩阵与预算|304项全部DISABLED，四臂每位置19次；单元/阶段/全局整数一致，父子同源；68秒包含60秒及单元收尾|
|失败与回收|失败不启动下一行；权威controller_status只有一个；确认退出后一次封包，成员身份核对，原失败和回收失败分列|
|费用闭合|独立生产者收据与阶段、汇总核对；UNKNOWN或非零退出不能COMPLETE；本地覆盖的远端墙钟不重复相加|
|累计准备|活动起点与首段证据见activity_start.json，关账见activity.json；旧专项成本和余额均不转入|

人工验收覆盖明细与每个用例的有效通过记录见LOCAL_ACCEPTANCE.json。原始验收记录保留，源码变化只重跑受影响用例，没有重复真实搜索或性能试验。

实际资格将检查原服务器、Python、项目模块、CPU/GPU资源、冻结配置、fold、FREEZE_LOCK和原检查点；本地导入和人工验收不代表上述条件已在远端通过。

未来完整执行命令见CONTINUE_DISABLED.txt和EXEC_TOOL_REQUEST_DISABLED.json。只有另获明确数值授权后才允许调用。失败或触限停止，不修改固定配方或追加版本。
