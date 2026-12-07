# 固定骨架完整B启动解诊断 — p06_5090

状态：**COMPLETE**；原存在性判据：**UNKNOWN**。完成8/8上下文，0/4实例有相对同源B超过1U的独立审计见证，原门槛为至少3/4。七条实际返回端点与B业务值持平，一条下降213.746033U；后者存在原生报告primal bound与返回解目标不一致的现象，详见已知问题。

## 运行采纳与真实端点

本批仅增加完整B启动解：原选项→唯一passModel→同p05归一化核对→完整setSolution→读回→同一原生对象唯一run。八条的列映射、矩阵、目标和局部域从p05归档只读加载，没有重建或剪枝；提交后没有重新passModel或clear。

成功提交8条，原生MIP采纳通过8条。采纳以各目录native_highs.log中的明确可行启动消息、消息目标与完整B成本点乘差≤1e−7、同一对象实际运行及info.valid共同核验。runtime_adoption.json保存原文、目标差和真实状态；不能由setSolution或读回独自推断。

|上下文|B最小化模型目标|passModel状态|setSolution状态|
|---|---:|---|---|
|r101_1006_wall60_U_iteration1071|21491.608174995461|HighsStatus.kWarning|HighsStatus.kOk|
|r101_1007_wall60_U_iteration1165|21498.654913972998|HighsStatus.kWarning|HighsStatus.kOk|
|r201_1006_wall60_U_iteration946|20903.333921686379|HighsStatus.kWarning|HighsStatus.kOk|
|r201_1007_wall60_U_iteration1033|20915.869115796446|HighsStatus.kWarning|HighsStatus.kOk|
|rc101_1006_wall60_U_iteration1112|27028.961167614860|HighsStatus.kWarning|HighsStatus.kOk|
|rc101_1007_wall60_U_iteration902|26965.375409105112|HighsStatus.kWarning|HighsStatus.kOk|
|rc201_1006_wall60_U_iteration956|27496.529198740001|HighsStatus.kWarning|HighsStatus.kOk|
|rc201_1007_wall60_U_iteration1035|27512.127511246952|HighsStatus.kWarning|HighsStatus.kOk|

只有采纳资格通过后，才对唯一实际返回向量解码并严格/独立审计。所有returned_endpoint.npz来自run之后getSolution的原始col_value，没有用B兜底或替换端点。先按原规范出库评分；原生模型时刻不是业务审计时刻。

|实例/归档种子|同源B U|实际端点 U|端点−B U|车辆数|原生求解秒|
|---|---:|---:|---:|---|---:|
|r101/1006|221508.391825|221508.391825|0.000000|42→42|119.033|
|r101/1007|221501.345086|221501.345086|0.000000|43→43|119.013|
|r201/1006|222096.666078|222096.666078|0.000000|40→40|119.011|
|r201/1007|222084.130884|222084.130884|0.000000|41→41|119.049|
|rc101/1006|260304.372166|260090.626132|-213.746033|37→36|119.015|
|rc101/1007|260367.957924|260367.957924|0.000000|38→38|119.014|
|rc201/1006|259836.804135|259836.804135|0.000000|39→39|119.028|
|rc201/1007|259821.205822|259821.205822|0.000000|39→39|119.020|

## 业务成本

差值均为实际端点减同源B，单位U。ΔU=−Δ品质价值损失−Δ距离费−Δ制冷费，分解残差最大1.637e-11U。绝对值、最小品质、逐实例和逐上下文数据见context_results.csv；缺失为null。

|实例/归档种子|Δ品质损失|Δ距离费|Δ制冷费|
|---|---:|---:|---:|
|r101/1006|0.000000|0.000000|0.000000|
|r101/1007|0.000000|0.000000|0.000000|
|r201/1006|0.000000|0.000000|0.000000|
|r201/1007|0.000000|0.000000|0.000000|
|rc101/1006|232.113174|-7.260974|-11.106167|
|rc101/1007|0.000000|0.000000|0.000000|
|rc201/1006|0.000000|0.000000|0.000000|
|rc201/1007|0.000000|0.000000|0.000000|

## 资格、调用与时间

9件最小载荷实际读回一致；job.sh无CR/BOM、末尾LF、bash -n及真实导入/路径预检通过。唯一资源准入，CPU1、数值线程1、GPU禁用；可用RAM139.998GiB、磁盘222.771GiB。Python3.10.19、NumPy2.2.6、SciPy1.15.3、HiGHS1.8.0/222cce7、psutil7.2.1，未更换环境或安装highspy。CPU型号字段为空，不作推测。

原p05服务器10项检查与准备阶段唯一无求解回归只读继承，没有重跑或增加性能试跑。完整状态审计16/16，严格路线请求637/1600、独立复算637/1600；最大路线字段差1.819e-12、整解金额差0.000e+00U。覆盖、容量、时窗、连续等待、完成品质、回仓、方向和金额由原冻结严格评价器及独立审计完成，本地分析不再次评价路线。

原生调用计数：{"passModel": 8, "setSolution": 8, "getSolution": 16, "run": 8, "solve": 0, "presolve": 0, "clear": 0}。显式presolve方法调用0；原选项presolve=on在原生run内部生效，其成本包含在求解时间内。未产生权重加载、网络前向、训练或在线MASKCO搜索。

|阶段|秒数|
|---|---:|
|已完成上下文的载入/B审计/装模与提交阶段|2.531491|
|其中B严格/独立审计|0.542185|
|其中归档解码映射载入|0.428455|
|其中选项/模型归一化/完整B提交读回合计|1.500234|
|原生run，含内部预处理|952.182827|
|求解阶段，含返回/日志采纳核对及导出|952.222935|
|其中采纳日志与目标检查|0.003545|
|端点审计阶段|1.202801|
|数值工作器完整墙钟|955.996685|
|启动器完整墙钟|958.135907|

子项存在包含关系，不叠加为总时间。启动解准备中的选项、passModel/归一化、setSolution/读回只记录合计，没有虚构内部子项耗时。峰值工作器树RSS 215.570MiB，最大观测OS线程1；所有阶段原保护保持。准备回收/端到端时钟另见postprocessing_record.json。

## 已知问题：采纳B与最终端点保持是两件事

`rc101_1006_wall60_U_iteration1112`的原生日志明确记录启动解可行，模型目标为27028.9611676，与提交B目标27028.96116761486相差1.4861e−8，满足原采纳门槛。运行末尾却同时报告：primal bound=27028.9611676、Solution status=feasible、返回解objective=27242.7072005；getInfo的objective_function_value为27242.70720053611。唯一实际返回向量独立审计可行，业务U=260090.62613231075，比B低213.74603340774775U。

因此本批证明的是启动阶段明确采纳B，不是证明原生返回接口始终保留不劣于B的完整端点。没有用B替换此端点，也没有把primal bound当作一份新的业务路线。该日志还记录2次内部Repair LPs；仅凭这一同现记录不能确定不一致的原因。原因保持UNKNOWN，不归因为MASKCO或经济信号无效。

八条原生run状态均保留为HighsStatus.kWarning，模型状态均为kTimeLimit，没有改写为kOk。原定采纳消息/目标/有效info门槛及业务审计均通过，8项有限执行完整；返回目标一致性异常另列，不能把执行完整解读为原生接口全部语义已认证。所有逐条消息、目标、最终primal bound、info目标和业务值见adoption_objective_records.csv、native_endpoint_consistency.json。最大启动消息目标差4.695175448432565e−8，低于1e−7。

## 判据与证据范围

同八条已见训练停滞状态，按每实例任一>1U见证、至少3/4实例判定；不把八条视为空间独立样本。未认证界全部valid_upper_U=null，无见证保持UNKNOWN，不宣称局部最优。即使出现宽局部域改善，也不能单独区分top8限制和regret2组合影响，也不代表60秒在线收益或泛化。

p05原件与COMPLETE/UNKNOWN保持。CSV中的p06减p05端点仅作跨批描述；两批不是同时随机配对对照，不据此宣称热启动因果效应。旧p01—p05成本与本批成本分别保留，不退款、不覆盖。

## 原件与复查

回收137件原件，整包SHA256为`40cf018db0eadf24019de00e7a152b38acb103f9bd6c1a49d49cea807379ab96`，download_verification.json通过。逐条原生日志、提交/采纳证明、实际端点、B/端点成本和独立审计在download/outputs/contexts/；matrix等大模型原件仍引用p05归档。report_summary.json、context_results.csv、case_results.csv为只读后处理结果。

实际执行命令仅作记录，不要求重跑：

```powershell
python -B C-VRP_Cold-chainVehicleRoutingProblem/tools/fixed_skeleton_gap_p06_transport.py execute
python -B C-VRP_Cold-chainVehicleRoutingProblem/tools/fixed_skeleton_gap_p06_transport.py status
python -B C-VRP_Cold-chainVehicleRoutingProblem/tools/fixed_skeleton_gap_p06_transport.py pull
```

失败原件：null；未启动项：[]。主失败零自动重试，不补齐或替换端点。原始启动器自动报告保留为原件，本报告以实际服务器身份、采纳门禁及核验记录为准。

本批结束，不追加求解、强界认证或新实验。METHOD_FINAL、12终点、16/5/4/4、冻结对比与全部STOP保持；新增validation0、正式测试关闭、监控PAUSED，无提交推送。

完成回收与本地报告时，端到端实测1140.714秒，低于2400秒保护；准备、回收、等待及分析的保守合计182.578秒，低于600秒保护。
