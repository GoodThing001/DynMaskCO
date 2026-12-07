# 规范经济Split后的整车客户分流：fold0/train开发比较

**COMPLETE / STOP_FIXED_RECIPE**

完成且独立审计单元 304/304；本批新增搜索 303，历史加本批累计 305。首项C搜索沿用attempt01且在本批独立审计，历史失败M另计。

每例先平均8300/8301配对差，再在RC的15例、R的23例内分别等权。

### M_minus_C

|几何|净效益U|品质损失U|往返仓km|客户间km|制冷费U|车辆数|
|---|---:|---:|---:|---:|---:|---:|
|RC|-12.956202|158.152289|-150.055032|16.798998|-11.940053|-0.633333|
|R|-0.542306|61.994053|-70.269100|14.711424|-5.894071|-0.413043|

### M_minus_J

|几何|净效益U|品质损失U|往返仓km|客户间km|制冷费U|车辆数|
|---|---:|---:|---:|---:|---:|---:|
|RC|-0.067122|103.991361|-98.839535|2.346178|-7.430881|-0.500000|
|R|2.272015|28.328252|-35.206923|8.424242|-3.817586|-0.304348|

### M_minus_ALNS

|几何|净效益U|品质损失U|往返仓km|客户间km|制冷费U|车辆数|
|---|---:|---:|---:|---:|---:|---:|
|RC|239.870597|-313.092727|255.274314|-187.517828|5.465645|0.800000|
|R|144.921406|-332.067507|360.362177|-189.660354|16.444277|2.043478|

### C_minus_ALNS

|几何|净效益U|品质损失U|往返仓km|客户间km|制冷费U|车辆数|
|---|---:|---:|---:|---:|---:|---:|
|RC|252.826799|-471.245016|405.329345|-204.316826|17.405698|1.433333|
|R|145.463712|-394.061560|430.631277|-204.371778|22.338349|2.456522|

RC改善实例：6/15；RC最差实例差额 -98.70762080996064 U。

门槛：`{"RC_net_ge25": false, "RC_positive_cases_ge8": false, "RC_worst_ge_minus25": false, "RC_M_minus_J_positive": false, "RC_depot_le_minus25": true, "RC_vehicles_decreased": true, "R_net_ge_minus10": true, "matrix_audit_cost_complete": true}`。

分流调用与接受：`{"S_C": {"calls": 0, "accepted": 0, "truncated": 0, "full_candidates": 0, "feasible_full_candidates": 0, "call_seconds": 0.0, "changed_receivers": 0}, "M": {"calls": 608, "accepted": 389, "truncated": 91, "full_candidates": 25220, "feasible_full_candidates": 25161, "call_seconds": 177.85841465368867, "changed_receivers": 778}, "J": {"calls": 608, "accepted": 329, "truncated": 0, "full_candidates": 1644, "feasible_full_candidates": 1644, "call_seconds": 34.455524486489594, "changed_receivers": 658}, "ALNS": {"calls": 0, "accepted": 0, "truncated": 0, "full_candidates": 0, "feasible_full_candidates": 0, "call_seconds": 0.0, "changed_receivers": 0}}`。

逐实例与完整原件分别见 paired_by_case.csv、matrix_status_304.csv 和回收目录。缺失记录保持UNKNOWN。

METHOD_FINAL、12终点、16/5/4/4及历史STOP保持；本次仅开发结论，不开启正式测试或周期监控。
