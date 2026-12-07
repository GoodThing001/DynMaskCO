# FRAGMENT_RELOC dev03 结果

- 状态：**COMPLETE**；业务判定：**STOP_FIXED_RECIPE**
- 有效单元：355/355；worker_exit=0；accounting=PASS
- checks：{"alns": false, "c60": false, "labelled": true, "ablation": true, "transport": false, "old_geometries": true}
- 机制接受：{"retained_accepts": 0, "dual_accepts": 0}
- 有接受的几何：[]

## 同批比较（XTW 几何等权，候选减比较臂）

|比较臂|净效益均差 U|改善几何|最差几何 U|20k 几何整簇 bootstrap 95% 描述区间 U|
|---|---:|---:|---:|---|
|OFS_C|+444.943|9|-144.774|[+75.106, +1058.085]|
|TAIL_LABELLED|+24.744|8|-103.510|[-22.974, +74.684]|
|TAIL_ABLATION|+50.673|8|-124.920|[-16.707, +118.731]|
|ALNS|-193.756|3|-648.698|[-363.317, -24.078]|

## 原几何保护（R/RC 空间族）

|族|比较臂|均差 U|
|---|---|---:|
|R|TAIL_LABELLED|-13.418|
|R|TAIL_ABLATION|-27.619|
|R|ALNS|+36.782|
|R|OFS_C|+7.552|
|RC|OFS_C|+43.088|
|RC|TAIL_LABELLED|-5.404|
|RC|TAIL_ABLATION|-6.956|
|RC|ALNS|+114.973|

## 逐几何端点差

|几何|ALNS|OFS_C|TAIL_ABLATION|TAIL_LABELLED|
|---|---:|---:|---:|---:|
|R|+36.782|+7.552|-27.619|-13.418|
|RC|+114.973|+43.088|-6.956|-5.404|
|XTW-n101|+23.241|+180.844|+67.251|+170.536|
|XTW-n106|+3.977|+100.949|+12.491|-103.510|
|XTW-n110|+356.560|+612.126|-30.590|+0.718|
|XTW-n115|-648.698|+181.343|-112.361|-53.772|
|XTW-n120|-305.352|-144.774|+50.610|+3.484|
|XTW-n125|-584.851|+3346.655|+217.007|-61.726|
|XTW-n129|-291.510|+220.052|+80.317|+63.601|
|XTW-n134|-63.042|+137.018|+152.766|+158.721|
|XTW-n139|-94.599|-28.080|-124.920|+82.054|
|XTW-n143|-488.904|+135.711|+3.383|+6.767|
|XTW-n148|-38.139|+152.533|+241.450|+5.316|

## 机制计数（逐几何，片段臂）

|几何|臂|cells|donor_complete|donor_domain_too_large|donor_feasible_cover|donor_no_feasible_cover|donor_truncated|dual_no_feasible_cover|fragment_size_1_checked|fragment_size_2_checked|fragment_size_3_checked|route_requests|
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
|RC|TAIL_ABLATION|15|36||373|23|24||166|145|85|45064|
|RC|TAIL_CANDIDATE|15||||||18||||161044|
|R|TAIL_ABLATION|23|68|1|578||28||268|202|108|51324|
|R|TAIL_CANDIDATE|23||||||32||||125121|
|XTW-n101|TAIL_CANDIDATE|3||||||||||59838|
|XTW-n101|TAIL_ABLATION|3||8|42|4|12||3|15|28|21210|
|XTW-n106|TAIL_ABLATION|3||10|30||12|||6|24|27606|
|XTW-n106|TAIL_CANDIDATE|3||||||||||66050|
|XTW-n110|TAIL_ABLATION|3|6||6|69|6||27|30|18|12475|
|XTW-n110|TAIL_CANDIDATE|3||||||12||||7119|
|XTW-n115|TAIL_ABLATION|3||12|24|2|12||||26|30961|
|XTW-n115|TAIL_CANDIDATE|3||||||12||||66938|
|XTW-n120|TAIL_ABLATION|3||12|20||12||||20|38540|
|XTW-n120|TAIL_CANDIDATE|3||||||||||68582|
|XTW-n125|TAIL_CANDIDATE|3||||||3||||55|
|XTW-n125|TAIL_ABLATION|3|12||13|5|||15|3||372|
|XTW-n129|TAIL_ABLATION|3||12|6|16|12||||22|33971|
|XTW-n129|TAIL_CANDIDATE|3||||||12||||67186|
|XTW-n134|TAIL_ABLATION|3||12|15||12||||15|70842|
|XTW-n134|TAIL_CANDIDATE|3||||||||||100926|
|XTW-n139|TAIL_ABLATION|3||9|38||12||3|9|26|24416|
|XTW-n139|TAIL_CANDIDATE|3||||||||||65742|
|XTW-n143|TAIL_ABLATION|3||12|13|11|12|||4|20|33298|
|XTW-n143|TAIL_CANDIDATE|3||||||12||||70534|
|XTW-n148|TAIL_CANDIDATE|3||||||4||||42888|
|XTW-n148|TAIL_ABLATION|3|1|9|36||11||9|8|19|28241|

## 说明

- 若机制接受为 0，跨臂端点差不得归因于新增片段步骤（与 depot_cover 的零接受同口径）。
- 新几何确认未运行，总目标中的“新几何稳定优势”仍无证据；预训练重叠 UNKNOWN。
- 原 STOP、METHOD_FINAL、12 终点、基础 16/5/4/4 保持；正式测试/统一比较/周期监控/提交推送关闭。
