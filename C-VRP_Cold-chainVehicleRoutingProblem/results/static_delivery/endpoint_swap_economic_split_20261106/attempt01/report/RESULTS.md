# 经济Split首末客相邻换位：fold0/train开发比较

**COMPLETE / STOP_FIXED_RECIPE**

完成且独立审计单元 304/304；搜索启动 304。C为原S_C，T为联合切分换位，F为切分后换位。

每例先平均8200/8201配对差，再在RC的15例、R的23例内分别等权。

### T_minus_C

|几何|净效益U|品质损失U|往返仓km|客户间km|制冷费U|车辆数|
|---|---:|---:|---:|---:|---:|---:|
|RC|-1.015836|12.026800|20.131585|-30.959475|-0.183073|-0.033333|
|R|0.883573|-12.461542|20.091591|-9.716555|1.202933|0.152174|

### T_minus_F

|几何|净效益U|品质损失U|往返仓km|客户间km|制冷费U|车辆数|
|---|---:|---:|---:|---:|---:|---:|
|RC|2.013758|-4.384897|27.939833|-27.216221|1.647527|0.033333|
|R|3.220556|16.345203|-9.564217|-6.362580|-3.638963|-0.021739|

### T_minus_ALNS

|几何|净效益U|品质损失U|往返仓km|客户间km|制冷费U|车辆数|
|---|---:|---:|---:|---:|---:|---:|
|RC|105.327551|-282.858945|292.266035|-129.260665|14.526024|1.233333|
|R|25.068198|-207.751819|251.757011|-88.237483|19.164093|1.391304|

### C_minus_ALNS

|几何|净效益U|品质损失U|往返仓km|客户间km|制冷费U|车辆数|
|---|---:|---:|---:|---:|---:|---:|
|RC|106.343387|-294.885744|272.134451|-98.301190|14.709097|1.266667|
|R|24.184626|-195.290277|231.665420|-78.520927|17.961159|1.239130|

RC改善实例：7/15；RC最差实例差额 -77.59530728892423 U。

门槛：`{"RC_net_ge25": false, "RC_positive_cases_ge8": false, "RC_worst_ge_minus25": false, "RC_T_minus_F_positive": true, "RC_depot_le_minus25": false, "RC_total_distance_decreased": true, "R_net_ge_minus10": true, "matrix_audit_cost_complete": true}`。

换位及边界：`{"S_C": {"final_selected_swaps": 0, "accepted_swap_events": 0, "changed_boundaries": 0, "variant_oracle_seconds": 0.0, "feasible_variant_routes": 0, "better_variant_routes": 0}, "T": {"final_selected_swaps": 12, "accepted_swap_events": 375, "changed_boundaries": 382, "variant_oracle_seconds": 9.739428349304944, "feasible_variant_routes": 33542, "better_variant_routes": 19681}, "F": {"final_selected_swaps": 6, "accepted_swap_events": 361, "changed_boundaries": 0, "variant_oracle_seconds": 0.10986414505168796, "feasible_variant_routes": 1588, "better_variant_routes": 200}, "ALNS": {"final_selected_swaps": 0, "accepted_swap_events": 0, "changed_boundaries": 0, "variant_oracle_seconds": 0.0, "feasible_variant_routes": 0, "better_variant_routes": 0}}`。

逐实例与完整原件分别见 paired_by_case.csv、matrix_status_304.csv 和回收目录。缺失记录保持UNKNOWN。

METHOD_FINAL、12终点、16/5/4/4及历史STOP保持；本次仅开发结论，不开启正式测试或周期监控。
