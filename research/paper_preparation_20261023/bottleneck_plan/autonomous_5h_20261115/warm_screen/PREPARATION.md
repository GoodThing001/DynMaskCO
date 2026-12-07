# post-LABELLED暖启动ALNS配对回放

状态 PREPARED_NOT_SUBMITTED。五小时自主授权内新假设，阶段上限900秒，全局绝对截止2026-11-15 13:03:50 UTC。

33个源状态来自旧B(12200–12202)的EJECTION单元。剔除tail.ejection.history对应的附加历史后，取最后一个native LABELLED接受状态；如无native历史，则在主history中查找elapsed≤55且净效益等于tail.base_net_benefit_U的状态。全部源状态有原独立审计收据。每起点CONTROL/WARM两臂，合计66次，每臂4秒，块内次序轮换、独立缓存。

CONTROL执行原扩展路线重插→SWAP最多2秒。WARM先执行短ALNS最多2秒，再执行同样RR→SWAP。三个算子都受同一4秒绝对截止约束。短ALNS使用冻结timed_search.classical_search与profit_search.alns_search普通接口，通过ExitStack临时绑定task.initial到本次归档incumbent，task.role保持validation，initial_routes参数保持None。三个destroy、两种repair、SA及RouletteWheel均来自冻结原实现。

ALNS固定seed20261115、最多100次迭代和32次净效益改善。首次lazyimports位于4秒计时内。SearchClock.start/utc/deadline同步绑定外层origin与暖阶段绝对截止；内部alns_search在实际进入时重新计算剩余时间，留0.1秒给审计。task.route在暖阶段绝对截止及400,000请求软上限处停止。classical_search的真实failure即使被closing截止覆盖也会向外传播。仅导出原SearchClock.events中截止前已独立审计且严格改善输入的状态。late final不会作为接受依据。

初始归档校验审计位于4秒回放前，时长在terminal.timing.initial_audit_outside_replay_s单列，所有请求仍借记同一单元；暖启动内部initial/候选/closing审计全部发生在共享时钟及同一instrumented task中。无需子进程票据合并，route和independent实际接口沿用原instrument计账。每单元核心800,000、独立5,000、后审计50状态，足以覆盖暖阶段400k与RR/SWAP各180k及审计。

推进门槛为WARM−CONTROL均差≥15 U、至少6/11几何改善、最差≥−25 U，数值/账目完整且全部门槛满足才选WARM。报告decision=WARM_SCREEN_COMPLETE，selected=WARM或BASE。比较对象均为同一post-LABELLED起点，4秒筛查结果用于在线候选选择。

全阶段请求准备20,000、核心52,800,000、关闭及后审计336,600、独立662,000，合计53,818,600。worker650秒，shell710秒，资格90秒，回收100秒，阶段900秒。CPU-only，0权重、0前向、0训练。

人工验收调用真实frozen classical ALNS正常API与人工100客户Task，执行1次迭代，记录4,550严格请求与570独立复算，与instrument计账一致。另验证真实validation身份、固定seed、暖截止后的独立审计排除、真实错误被closing WarmStop覆盖后仍传播，以及66起点预算。真实路线评价与服务器连接均为0。

```powershell
python -B -X utf8 research/paper_preparation_20261023/bottleneck_plan/autonomous_5h_20261115/warm_screen/dispatch.py
```
