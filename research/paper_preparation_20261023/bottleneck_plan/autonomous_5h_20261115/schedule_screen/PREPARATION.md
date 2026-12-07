# 尾段调度配对诊断

状态 PREPARED_NOT_SUBMITTED。阶段上限1,200秒，继承五小时授权绝对截止2026-11-15 13:03:50 UTC。仅由主协调器决定提交。

33个归档B扩展版单元分别取history中elapsed_s≤50与≤55的最后已独立审计incumbent，生成66次回放。对应10秒和5秒，归档起点至同一绝对60秒。初始审计发生在回放计时前，费用进入同一单元core/independent池，时长和计数分别保存在timing.initial_audit_outside_replay_s与initial_audit_counts。源50的较低或相同初值保留在端点配对中，报告单列起点差与各模块增益。

运行模块直接复用root的ejection_worker.py、candidate.py、reinsertion.py。每单元执行LABELLED→扩展撤线→SWAP，SWAP截止为min(整个尾段截止,实际进入SWAP时刻+2秒)。native内部持续收到整个尾段绝对截止，调用中最多留0.04秒给单组原生搜索，所有最终接受仍经过Python严格评价与独立审计。无单独重启native时钟。

计账使用pilot_worker.TailQuota连接单元父Pools，并由ofs_accounting.instrument包裹task。各层实际route请求只由instrument调用一次bridge.route，bridge再借记parent；独立审计同样一层桥接。native枚举计数由native_screen直接更新parent.operations，严格Python接受验证由已instrument task计入正常池。worker结束前按原online worker方式回填cache/compute统计。后审计覆盖初始状态与最多12个接受状态，配置允许15状态。

每单元核心严格805,000、独立1,500、关闭100，后审计严格及独立各1,500。全阶段准备20,000、核心53,130,000、关闭及后审计105,600、独立200,000，合计53,455,600。生产native前缀上限33,000,000，人工原生资格4调用最多20,000前缀另记。0权重加载、0前向、0训练。

资格程序在单核CPU环境编译regroup.so，并调用native_tail.qualify验证ABI与人工覆盖。worker上限930秒，外壳950秒，资格100秒、回收100秒；阶段总保护1,200秒。初始准入30秒，66单元各12秒外层保护，后审计100秒。生产会话仅单次提交，同期在线开发比较占用CPU0时应等待该比较完成。

local_acceptance.json验证源截断、防止55秒之后tail泄漏、66单元495秒名义回放、池算术，以及通过假算子检查各层截止与一请求一次借记。真实路线评价0，服务器数值任务0，native资格待提交前执行。

输出probe/schedule_components.csv含起点净效益、native/撤线/SWAP增益及各阶段状态；summary.json比较S50减S55端点，归档ALNS仅描述性。预置探索筛选为均差≥15U、至少6/11改善、最差≥−25U，最终推进由主协调器结合当前在线结果决定。

执行命令

```powershell
python -B -X utf8 research/paper_preparation_20261023/bottleneck_plan/autonomous_5h_20261115/schedule_screen/dispatch.py
```
