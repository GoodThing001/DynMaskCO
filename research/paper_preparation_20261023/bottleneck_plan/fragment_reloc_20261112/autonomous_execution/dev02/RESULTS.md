# FRAGMENT_RELOC dev02 结果

- 状态：**COMPLETE**；业务判定：**STOP_FIXED_RECIPE**
- 有效单元：355/355；worker_exit=0；accounting=PASS
- checks：{"alns": false, "c60": false, "labelled": false, "ablation": false, "transport": false, "old_geometries": true}
- 机制接受：{"retained_accepts": 0, "dual_accepts": 0}
- 有接受的几何：[]

## 同批比较（XTW 几何等权，候选减比较臂）

|比较臂|净效益均差 U|改善几何|最差几何 U|20k 几何整簇 bootstrap 95% 描述区间 U|
|---|---:|---:|---:|---|
|OFS_C|+407.479|8|-171.165|[+21.709, +1011.188]|
|TAIL_LABELLED|-1.405|7|-296.243|[-86.636, +78.234]|
|TAIL_ABLATION|-11.360|5|-158.739|[-55.590, +30.169]|
|ALNS|-49.860|6|-629.034|[-219.545, +109.448]|

## 原几何保护（R/RC 空间族）

|族|比较臂|均差 U|
|---|---|---:|
|R|TAIL_LABELLED|-8.763|
|R|TAIL_ABLATION|-2.961|
|R|ALNS|+79.582|
|R|OFS_C|+32.721|
|RC|OFS_C|+34.664|
|RC|TAIL_LABELLED|-3.851|
|RC|TAIL_ABLATION|-1.639|
|RC|ALNS|+143.621|

## 逐几何端点差

|几何|ALNS|OFS_C|TAIL_ABLATION|TAIL_LABELLED|
|---|---:|---:|---:|---:|
|R|+79.582|+32.721|-2.961|-8.763|
|RC|+143.621|+34.664|-1.639|-3.851|
|XTW-n101|+106.784|+174.143|+11.695|+38.471|
|XTW-n106|+121.413|-12.698|-82.777|+32.003|
|XTW-n110|+443.961|+895.219|-0.898|+90.735|
|XTW-n115|-398.811|-22.360|-75.733|-296.243|
|XTW-n120|-42.913|+147.299|+58.493|+149.936|
|XTW-n125|-629.034|+3186.928|+93.461|-148.932|
|XTW-n129|+2.052|+121.010|+64.490|+220.331|
|XTW-n134|+87.785|+58.685|-3.799|+24.396|
|XTW-n139|-28.877|+83.373|-67.584|-121.632|
|XTW-n143|-281.364|-171.165|-158.739|-68.354|
|XTW-n148|+70.545|+21.836|+36.435|+63.829|

## 机制计数（逐几何，片段臂）

|几何|臂|cells|donor_complete|donor_domain_too_large|donor_feasible_cover|donor_no_feasible_cover|donor_truncated|dual_no_feasible_cover|fragment_size_1_checked|fragment_size_2_checked|fragment_size_3_checked|route_requests|
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
|RC|TAIL_ABLATION|15|39|2|387|18|25||169|148|88|44723|
|RC|TAIL_CANDIDATE|15||||||||||5606|
|R|TAIL_ABLATION|23|73||568||23||270|197|101|50355|
|R|TAIL_CANDIDATE|23||||||20||||16469|
|XTW-n101|TAIL_CANDIDATE|3||||||||||6|
|XTW-n101|TAIL_ABLATION|3||8|43|2|12||1|16|28|22233|
|XTW-n106|TAIL_ABLATION|3||12|24||12||||24|31898|
|XTW-n106|TAIL_CANDIDATE|3||||||||||6|
|XTW-n110|TAIL_ABLATION|3|7||9|61|5||28|27|15|10261|
|XTW-n110|TAIL_CANDIDATE|3||||||9||||3096|
|XTW-n115|TAIL_ABLATION|3||12|24|2|12||||26|28849|
|XTW-n115|TAIL_CANDIDATE|3||||||||||6|
|XTW-n120|TAIL_ABLATION|3||12|18||12||||18|40414|
|XTW-n120|TAIL_CANDIDATE|3||||||||||6|
|XTW-n125|TAIL_CANDIDATE|3||||||3||||65|
|XTW-n125|TAIL_ABLATION|3|12||13|5|||15|3||373|
|XTW-n129|TAIL_ABLATION|3||12|4|18|12||||22|33772|
|XTW-n129|TAIL_CANDIDATE|3||||||||||6|
|XTW-n134|TAIL_ABLATION|3||12|15||12||||15|72851|
|XTW-n134|TAIL_CANDIDATE|3||||||||||6|
|XTW-n139|TAIL_ABLATION|3||10|39||12||4|9|26|25324|
|XTW-n139|TAIL_CANDIDATE|3||||||||||6|
|XTW-n143|TAIL_ABLATION|3||12|7|13|12||||20|35225|
|XTW-n143|TAIL_CANDIDATE|3||||||||||6|
|XTW-n148|TAIL_CANDIDATE|3||||||||||876|
|XTW-n148|TAIL_ABLATION|3|2|9|24|3|10||4|2|21|28697|

## 说明

- 若机制接受为 0，跨臂端点差不得归因于新增片段步骤（与 depot_cover 的零接受同口径）。
- 新几何确认未运行，总目标中的“新几何稳定优势”仍无证据；预训练重叠 UNKNOWN。
- 原 STOP、METHOD_FINAL、12 终点、基础 16/5/4/4 保持；正式测试/统一比较/周期监控/提交推送关闭。
