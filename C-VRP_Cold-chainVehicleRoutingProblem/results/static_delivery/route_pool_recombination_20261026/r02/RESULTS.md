# 同轨迹完整路线池重组P1 — r02

状态：**COMPLETE**；一次性判定：**STOP_FIXED_30S_ROUTE_POOL_RULE**。退出码0，完整单元8/8；主要四实例等权R30−归档B60为 **-16.077351 U**。不拼接r01结果。

## 修复与回归

仅补充实际审计汇总的`equivalent_loss_cost_U=fsum(quality_loss_value_U,distance_cost_U,refrigeration_cost_U)`。模型、工作器、池、顺序、选项和判据原字节继承；其余载荷变化仅为r02路径及授权身份。新增1项无数据回归已通过：用mock oracle走实际audit_endpoint、真实JSON保存与归档archived_amounts接口，对照全部字段及原工作器的金额字典相减。未读取真实实例或调用真实路线评价、求解器、权重、前向。继承6项集成检查，不重跑。r01及其NOT_COMPLETE/成本原件保持。

## 逐池结果

|实例/归档种子|状态|B30/U|归档B60/U|R30/U|R30−B30/U|R30−B60/U|
|---|---|---:|---:|---:|---:|---:|
|r101/1006|PASS|221508.391825|221542.351409|221508.391825|+0.000000|-33.959584|
|r101/1007|PASS|221501.345086|221566.278262|221501.345086|+0.000000|-64.933176|
|r201/1006|PASS|222096.666078|222101.132047|222096.666078|+0.000000|-4.465969|
|r201/1007|PASS|222084.130884|222084.130884|222084.130884|+0.000000|+0.000000|
|rc101/1006|PASS|260304.372166|260333.760335|260310.769677|+6.397512|-22.990658|
|rc101/1007|PASS|260367.957924|260370.227348|260367.957924|+0.000000|-2.269424|
|rc201/1006|PASS|259836.804135|259836.804135|259836.804135|+0.000000|+0.000000|
|rc201/1007|PASS|259821.205822|259821.205822|259821.205822|+0.000000|+0.000000|

|实例|完整单元|双种子平均R30−B30/U|双种子平均R30−B60/U|
|---|---:|---:|---:|
|r101|2|+0.000000|-49.446380|
|r201|2|+0.000000|-2.232984|
|rc101|2|+3.198756|-12.630041|
|rc201|2|+0.000000|+0.000000|

继续门槛保持：完整八项与资格审计全部通过；各R30≥B30−1e−7U；四实例平均R30−B60>0U；至少3/4实例双种子平均>1U。搜索种子只在实例内平均，不作为独立实例。未认证界为null；原生Optimal仅保留原生状态，不宣称局部域最优或空间泛化。

品质价值损失、距离费、制冷费、车辆数及各自相对B30/B60差额见paired_results.csv；完整原分解、选列及首次来源见analysis_summary.json。每池返回路线及选列来源另存download/outputs/pools/<id>/decoded_endpoint.json。B60为原归档后30秒机会成本参照，本离线诊断不是同批在线60秒比较。p07成员判断只记录实际改善组合；持平或未返回时为空，不把空值解释成骨架外收益。

## 资格、调用与原件

保存证明回读：**PASS**。实际B30采纳、返回向量/info/最终primal bound一致性先通过，再审计唯一实际端点；未以B30替代。严格请求320/800、独立复算320/800、新审计状态8/8，原生调用8/8。各池passModel/setSolution/run各一次，提交后未重新装模或clear。B30/B60原审计继承，没有重审。

逐路线覆盖、容量、时窗、连续等待、规范出库、完成品质、回仓与金额按冻结严格/独立接口检查，证明字段与请求计数回读核对，无重复路线评价。原生日志、原始返回向量、完整B30向量、全部源池及审计原件已回收，ZIP共126件，SHA通过：`f53f2122c9f8780e703ac2f1dbbfaf8f38fb77b8253e2f1c238d5dde8087de14`。

## 资源与耗时

一次资源准入，CPU1/数值线程1/GPU关闭，自有父子进程同一亲和性；实际CPU Intel(R) Xeon(R) Platinum 8455C。可用RAM148.953GiB、磁盘221.455GiB，树RSS峰值122.805MiB；观察OS线程合计2，不是使用多个逻辑CPU。Python3.10.19、NumPy2.2.6、SciPy1.15.3、psutil7.2.1，隔离绑定222cce7+storage_guard_v1只读复用。

部署7.620199秒，主进程2.693544秒，至报告观测27.822秒，600秒保护内=True。完整单元装模/提交合计0.029259秒；原生调用0.080964秒；求解及原始返回0.100184秒；资格/审计/导出1.249675秒。逐池5/10/20秒上限保持，原生9秒＋返回预留1秒，未借用收尾延长求解；预检、准入、实际job.sh读回及bash -n原件保留。历史r01额外1次求解/42严格＋42独立复算单列，不退款、不混入本批。

## 状态边界

失败记录：`null`。缺失不填0；若未完成，不作业务门槛结论。完整但不满足门槛则按STOP_FIXED_30S_ROUTE_POOL_RULE停止固定30秒池配方，不加时、扩池、换种子或修改截点。全部通过也只支持另行申请P2，不自动执行。

METHOD_FINAL、12终点、基础16/5/4/4及全部旧STOP不变；新增validation0，正式测试、CPU资格、108项关闭，监控PAUSED，无提交推送。本批报告后停止。

已执行入口：

```text
python -B C-VRP_Cold-chainVehicleRoutingProblem/tools/route_pool_P1_r02_prepare.py
python -B research/paper_preparation_20261023/bottleneck_plan/route_pool_P1_r02_execution_20261026/test_audit_amount_contract.py
python -B C-VRP_Cold-chainVehicleRoutingProblem/tools/route_pool_P1_r02_transport.py execute
python -B C-VRP_Cold-chainVehicleRoutingProblem/tools/route_pool_P1_r02_transport.py status
python -B C-VRP_Cold-chainVehicleRoutingProblem/tools/route_pool_P1_r02_transport.py pull
python -B research/paper_preparation_20261023/bottleneck_plan/route_pool_P1_r02_execution_20261026/report_recovery.py
```

以上prepare/execute/pull为独占单次入口，不能用于覆盖重跑。复查直接读取analysis_summary.json、paired_results.csv、case_means.csv及download原件。
