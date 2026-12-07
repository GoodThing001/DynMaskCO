# 经济位置排序阶段B：独立实现与执行准备

2026-10-24｜**PREPARED_NOT_AUTHORIZED**｜48项与9000秒资源范围均未启用

独立实现固定H/D/E位置排序，其余沿用共同在线初解、remove10/top8、真实净效益regret2、singleton、无全位置回退、严格改善EPS=1e-7与预算内独立审计。E直接调用阶段A的`propagate_fixed_departure`，没有残余动作特例或额外评分权重。锁定基础适配版及其12份终点不变。

## 交付入口

|文件|内容|
|---|---|
|[独立实现](/D:/PyCharm_/MASKCO-Main/C-VRP_Cold-chainVehicleRoutingProblem/scripts/static_profit/economic_shortlist_phaseB.py)|三套位置排序、完整修复、有效incumbent、调用计数、单CPU作业树、独立后处理与一次性判定|
|[测试白名单](/D:/PyCharm_/MASKCO-Main/C-VRP_Cold-chainVehicleRoutingProblem/scripts/tests/test_economic_shortlist_phaseB.py)|只用假状态、假时钟、mock oracle及配置元数据|
|[TEST_RESULTS.json](TEST_RESULTS.json)、[tests.log](tests.log)|显式白名单测试结果与原始输出|
|[EXECUTION_DRAFT.json](EXECUTION_DRAFT.json)|检查点、预热来源、调用/计时/资源上限、拟输出路径及准入缺口|
|[MATRIX_48_DRAFT.json](MATRIX_48_DRAFT.json)、[CSV](MATRIX_48_DRAFT.csv)|48个未启用单元；原方案的区组、臂与制度顺序|
|[SCOPE_DRAFT.json](SCOPE_DRAFT.json)|四个fold0/train原实例及检查点来源；不是ACTIVE策略|
|[范围、调用与资源预算](范围调用与资源预算草案.md)|调用口径、计时嵌套、9000秒分配及未来启动包络|
|[PREPARATION_STATUS.json](PREPARATION_STATUS.json)|本轮实际工作与关闭状态|

## 固定设计

实例为r101、r201、rc101、rc201，仅fold0/train，main_Product1、品质下限0.8、名义价值。搜索种子1000/1001；H/D/E三臂×fixed32/wall60两制度，共48项。三臂每次尝试都执行一次同权重前向，仅计算自身位置排序；D/E并非无神经网络的部署速度对照。

检查点只引用阶段A实际使用的dev09升级教师1440步基础权重，原路径和既有摘要逐项复制于EXECUTION_DRAFT。不是repeat03权重，也不从12份终点中选取。唯一预热输入是阶段A首上下文的原可见接口；新搜索从在线初解开始，不从该快照起步。

每插入一个客户即重新构造位置索引。E重新获取当前可见路线的规范基准排程；H/D不构造E摘要。精确选项按ΔU、route_id、position平分，regret2再按较小customer编号平分，singleton始终按原规则比较。完整候选评价与外层收益评价保留，只有严格改善才增加接受前独立审计。

fixed32必须在180秒保护内完成32次重建，以第32次后的最好解为终值；1/10/60秒端点均为NOT_REQUESTED。wall60只保留截止前审计完成的1/10/60秒incumbent。所有完整候选均保存，劣解不额外增加在线独立审计；完整候选和incumbent在后处理独立复算，不反馈搜索。

## 数据无关测试

显式白名单36项测试全部通过，原始输出与测试范围保存在TEST_RESULTS.json及tests.log。

测试覆盖top8与容量筛、singleton与精确ΔU平分、客户遗憾平分、每次插入后的索引/摘要更新、对象别名、迟到和未完成审计、固定次数与墙钟端点、缓存独立和调用计数。亲和性使用mock进程检查父进程、遥测子进程及线程设置，不探测真实服务器资源。

在抽象可控状态中，十客户修复的已有位置请求440、singleton请求55可达到；这不是对真实单元的调用保证。实际候选不足不补齐，缓存命中也计请求。已测试草案和越界角色在运行依赖、实例或权重读取前被拒绝。

显式复查命令仅运行这一个文件：

```powershell
python -B C-VRP_Cold-chainVehicleRoutingProblem/scripts/tests/test_economic_shortlist_phaseB.py -v
```

这不是路由性能测试；测试中的forward、route及时间均为mock回调或可控状态。实际模型前向、真实路线搜索和性能计时为0。

## 判定规则

唯一主要指标为wall60的E−H：每实例先平均两搜索种子，再对四实例等权。继续必须同时满足：48项完整且范围、作业树资源口径与独立审计通过；fixed32 E−H均值≥0U；wall60 E−H均值>1U且至少3/4实例为正；wall60 E−D均值>0U。

任一条件不满足即停止本版。主单元失败停止后续启动，零自动重试；超限、资源偏差、失败及未启动项单列，缺失不填0。通过也只支持提出后续验证申请，不替换METHOD_FINAL，不启用108项或正式测试。

## 尚未执行的资格与限制

本地数据无关测试通过不代表远端payload、依赖、GPU执行、真实数值等价、9000秒可完成性或收益已经通过。实际CPU/GPU尚未选择；未实时准入、上传、加载权重、预热或搜索。执行前还需独立授权48项及9000秒、固定实际资源/源码、完成真实payload布局及worker导入预检，并形成新的授权记录与范围策略。

资源不足只记录WAITING_RESOURCE并结束启动流程，不建立轮询、不降低5120MiB/4GiB/5GiB门槛。全作业树单CPU的实现已有mock测试，真实证据须由未来父启动器包络及采样日志确认；整卡利用率不是本任务能耗。当前不声称测得自有显存峰值或纯设备/传输独占耗时。

本轮原实例读取、权重加载、训练、前向、真实搜索、性能测量、资源准入、上传、register/start及新增预算均0。基础预算16/5/4/4、既有STOP、正式测试关闭和监控PAUSED保持；阶段A、锁定基础搜索器、冻结评价器、第三方及CC_Compare原件未修改。本轮准备交付后结束，等待阶段B明确执行授权。
