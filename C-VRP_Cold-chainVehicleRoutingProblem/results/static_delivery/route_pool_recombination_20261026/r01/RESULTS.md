# 同轨迹完整路线池重组 P1 — r01

状态：**NOT_COMPLETE**，退出1。已调用1/8次求解；唯一实际端点完成严格及独立审计，但该池导出未完成，工作器完成池数0/8。后七池未启动，主要指标为null，不作继续/停止业务判定。

## 原因与保留证据

工作器在归档金额对照中读取`strict_score['equivalent_loss_cost_U']`，审计汇总未提供该字段，触发KeyError。发生在实际端点独立审计完成之后、pool_result保存之前。失败原件、完整返回向量、原生日志、审计及计数全部保留；没有修复重启、追加求解或以B30替代返回端点。六项新增集成检查已通过，但未覆盖审计汇总与归档金额接口的完整字段契约。

## 已存端点（仅描述）

|实例/归档种子|本批状态|B30/U|归档B60/U|实际端点/U|端点−B30/U|端点−B60/U|
|---|---|---:|---:|---:|---:|---:|
|r101/1006|AUDITED_ENDPOINT_WORKER_EXPORT_FAILED|221508.391825|221542.351409|221508.391825|+0.000000|-33.959584|
|r101/1007|NOT_STARTED|221501.345086|221566.278262|—|—|—|
|r201/1006|NOT_STARTED|222096.666078|222101.132047|—|—|—|
|r201/1007|NOT_STARTED|222084.130884|222084.130884|—|—|—|
|rc101/1006|NOT_STARTED|260304.372166|260333.760335|—|—|—|
|rc101/1007|NOT_STARTED|260367.957924|260370.227348|—|—|—|
|rc201/1006|NOT_STARTED|259836.804135|259836.804135|—|—|—|
|rc201/1007|NOT_STARTED|259821.205822|259821.205822|—|—|—|

第一池三项成本为品质损失11014.905465736U、距离费8627.494178747U、制冷费1849.208530513U，车辆42。其端点与B30净效益持平；这一单项不替代八池主要结果，不据此判配方有效或无效。未启动端点和差值均为null，CSV留空，不填0。完整B30/B60三项原分解及已审计端点分解保留于analysis_summary.json。

## 采纳、返回与审计

第一池完整B30仅passModel/setSolution各1次，同一对象run1次，提交后没有重新装模或clear。原生消息确认B30目标21491.608175，较完整向量目标误差4.5402e−9U。实际返回向量目标与info目标一致，与最终primal bound差4.5402e−9U；通过原1e−7U门槛。原生报告Optimal仅保留求解器身份；未认证上界为null，不扩展为局部域最优结论。

唯一返回组合覆盖100原客户；严格路线请求42、独立复算42，完整审计状态1，B30/B60重审0。覆盖、容量、连续等待、时窗、规范出库、完成品质、回仓和金额沿冻结评价/独立接口检查。逐路线记录位于download/outputs/pools/r101_1006_wall60_U/endpoint_independent_routes.jsonl。未执行任何新增权重加载、前向、训练或在线MASKCO搜索。

## 时间、资源与回收

部署、实际读回、bash -n和唯一远端导入预检通过，部署7.460540秒。唯一资源准入通过：可用RAM 151.161GiB，磁盘221.512GiB。Intel Xeon Platinum8455C，CPU1，自有父/子进程均绑定同一逻辑CPU，数值线程1、GPU关闭；两个进程合计观察到2个OS线程，非两核并行。峰值树RSS 86.156MiB。

Python3.10.19、NumPy2.2.6、SciPy1.15.3、psutil7.2.1；隔离绑定222cce7+storage_guard_v1只读复用。第一池原生调用0.029778秒，求解及原始返回阶段0.036121秒；主进程1.263844秒。异常前装模阶段及完整进度时间戳见current_stage/progress原件，失败阶段没有补造完成时间。

56件原件已回收，ZIP SHA通过：`1a6d1cbc8207188a9f0947dd46b9b477733c8cb2b6a89da72c126700b13206a8`。当前部署至报告观测129.698秒，600秒总保护内=True；收尾未恢复求解。回收报告阶段未单独保存起始时刻，因此120秒收尾子限资格记为未核实，不补称全部分阶段限额通过。原始载荷和56件回收原件均不修改。

## 状态与交接

八池P1未完成，后续7项维持未启动。P2未启动；只有另行明确授权才可修复金额接口并在新的独占批次执行，旧批次不得追溯改为COMPLETE。历史失败和已发生1次求解/84路线请求保留。

METHOD_FINAL、12终点、16/5/4/4及全部旧STOP保持，新增validation0；正式测试、108项和CPU资格关闭，监控PAUSED，无提交推送。本批回收报告后停止。

复查已执行命令：

```text
python -B research/paper_preparation_20261023/bottleneck_plan/route_pool_P1_execution_20261026/build_payload.py
python -B research/paper_preparation_20261023/bottleneck_plan/route_pool_P1_execution_20261026/test_integration.py
python -B C-VRP_Cold-chainVehicleRoutingProblem/tools/route_pool_P1_transport.py execute
python -B C-VRP_Cold-chainVehicleRoutingProblem/tools/route_pool_P1_transport.py status
python -B C-VRP_Cold-chainVehicleRoutingProblem/tools/route_pool_P1_transport.py pull
python -B research/paper_preparation_20261023/bottleneck_plan/route_pool_P1_execution_20261026/report_recovery.py
```

前三个执行/打包命令和pull均为独占单次入口，不用于覆盖重跑。复查以直接读取analysis_summary.json、paired_partial.csv及download原件为准。
