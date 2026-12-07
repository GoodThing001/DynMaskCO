# FRAGMENT_RELOC dev01 结果

- 状态：**COMPLETE**；业务判定：**RUN_H2**
- 有效单元：355/355；worker_exit=0；accounting=PASS
- checks：{"alns": false, "c60": false, "labelled": true, "ablation": true, "transport": false, "old_geometries": true}
- 机制接受：{"retained_accepts": 1, "dual_accepts": 0}
- 有接受的几何：['XTW-n129']

## 同批比较（XTW 几何等权，候选减比较臂）

|比较臂|净效益均差 U|改善几何|最差几何 U|20k 几何整簇 bootstrap 95% 描述区间 U|
|---|---:|---:|---:|---|
|OFS_C|+396.660|7|-217.456|[+9.938, +1015.638]|
|TAIL_LABELLED|+44.067|6|-254.891|[-56.647, +143.069]|
|TAIL_ABLATION|+22.556|6|-237.048|[-58.451, +101.850]|
|ALNS|-134.091|2|-503.037|[-260.739, +4.992]|

## 原几何保护（R/RC 空间族）

|族|比较臂|均差 U|
|---|---|---:|
|R|TAIL_LABELLED|+0.061|
|R|TAIL_ABLATION|-0.519|
|R|ALNS|+63.094|
|R|OFS_C|+25.624|
|RC|OFS_C|+46.412|
|RC|TAIL_LABELLED|-6.052|
|RC|TAIL_ABLATION|-4.208|
|RC|ALNS|+96.265|

## 逐几何端点差

|几何|ALNS|OFS_C|TAIL_ABLATION|TAIL_LABELLED|
|---|---:|---:|---:|---:|
|R|+63.094|+25.624|-0.519|+0.061|
|RC|+96.265|+46.412|-4.208|-6.052|
|XTW-n101|-85.591|+147.927|+9.942|+209.427|
|XTW-n106|-85.599|-76.070|-29.383|-94.032|
|XTW-n110|+375.291|+648.822|+97.232|+47.575|
|XTW-n115|-359.772|+256.417|+28.833|-139.329|
|XTW-n120|-139.400|+109.183|+93.406|+161.699|
|XTW-n125|-173.623|+3250.946|+265.163|+326.507|
|XTW-n129|-503.037|-217.456|-237.048|-254.891|
|XTW-n134|-103.642|-106.254|-25.551|-18.498|
|XTW-n139|+70.770|+66.469|-141.980|-58.176|
|XTW-n143|-358.853|-17.566|-7.587|+60.971|
|XTW-n148|-111.547|+300.840|+195.094|+243.490|

## 机制计数（逐几何，片段臂）

|几何|臂|cells|donor_complete|donor_domain_too_large|donor_feasible_cover|donor_no_feasible_cover|donor_skipped|donor_truncated|fragment_size_1_checked|fragment_size_2_checked|fragment_size_3_checked|route_requests|
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
|RC|TAIL_ABLATION|15|33||31|2|27|||4|29|9125|
|RC|TAIL_CANDIDATE|15|34|3|408|7||30|163|157|95|48813|
|R|TAIL_ABLATION|23|61||61||31|||15|46|13928|
|R|TAIL_CANDIDATE|23|64||545|||28|255|191|99|48443|
|XTW-n101|TAIL_CANDIDATE|3||7|49|2||12|4|19|28|21741|
|XTW-n101|TAIL_ABLATION|3|||||12|||||12|
|XTW-n106|TAIL_ABLATION|3|||||12|||||12|
|XTW-n106|TAIL_CANDIDATE|3||11|28|||12||3|25|29051|
|XTW-n110|TAIL_ABLATION|3|7|||7|5|||4|3|1436|
|XTW-n110|TAIL_CANDIDATE|3|6||5|70||6|27|30|18|11641|
|XTW-n115|TAIL_ABLATION|3|||||12|||||12|
|XTW-n115|TAIL_CANDIDATE|3||11|22|5||12||3|24|28905|
|XTW-n120|TAIL_ABLATION|3|||||12|||||12|
|XTW-n120|TAIL_CANDIDATE|3||12|19|||12|||19|41851|
|XTW-n125|TAIL_CANDIDATE|3|12||18|5|||17|5|1|710|
|XTW-n125|TAIL_ABLATION|3|12||6|6|||10|2||255|
|XTW-n129|TAIL_ABLATION|3|||||12|||||12|
|XTW-n129|TAIL_CANDIDATE|3||15|11|19||16|1|4|25|36191|
|XTW-n134|TAIL_ABLATION|3|||||12|||||12|
|XTW-n134|TAIL_CANDIDATE|3||12|19|||12|||19|57934|
|XTW-n139|TAIL_ABLATION|3|||||12|||||12|
|XTW-n139|TAIL_CANDIDATE|3||9|35|||12||10|25|24968|
|XTW-n143|TAIL_ABLATION|3|||||12|||||12|
|XTW-n143|TAIL_CANDIDATE|3||11|10|14||12|3|3|18|33077|
|XTW-n148|TAIL_CANDIDATE|3|1|11|24|||11|2|1|21|29698|
|XTW-n148|TAIL_ABLATION|3|2||2||10|||1|1|1618|

## 说明

- 若机制接受为 0，跨臂端点差不得归因于新增片段步骤（与 depot_cover 的零接受同口径）。
- 新几何确认未运行，总目标中的“新几何稳定优势”仍无证据；预训练重叠 UNKNOWN。
- 原 STOP、METHOD_FINAL、12 终点、基础 16/5/4/4 保持；正式测试/统一比较/周期监控/提交推送关闭。
