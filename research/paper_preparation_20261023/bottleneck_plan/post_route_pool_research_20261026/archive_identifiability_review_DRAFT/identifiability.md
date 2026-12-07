# 归档同源机制的可识别范围

**ARCHIVAL_MECHANISM_SIGNAL**。信号限定为：在固定源工作解、固定f0_r0权重和原B修复链下，不同**已访问移除集合**确实对应不同的完整净效益及三费用结果。归档可区分这项已访问候选生成差异；不能识别一个新移除策略的收益，也不能由此选择学习器、联合动作或新训练方案。

## 同源口径

主关联键包括原实例、主条件、f0_r0/seed2000/final1440、完整有向路线及其**原路线顺序**、原U及品质/距离/制冷金额。没有仅凭U相同或相同迭代号匹配。removed按已有客户集合比较；原removed顺序另外保留。源路线集合相同但路线次序不同，另列弱关系，不进入严格同源见证。发现1个这样的路线集合组；没有将它作为修复反事实。

金额直接取b02原score和post_ER原分解。distance_km仅因冻结c_d=1U/km记为距离费；不生成路线、不重排已有解、不重新排程。关联键和每行原引用见[same_source_evidence.csv](D:/PyCharm_/MASKCO-Main/research/paper_preparation_20261023/bottleneck_plan/post_route_pool_research_20261026/archive_identifiability_review_DRAFT/same_source_evidence.csv)；checkpoint原身份见[execution.json](D:/PyCharm_/MASKCO-Main/C-VRP_Cold-chainVehicleRoutingProblem/results/static_delivery/economic_destroy_region_20261025/b02/execution.json:662)；冻结距离单价见[publication_model_v1.json](D:/PyCharm_/MASKCO-Main/C-VRP_Cold-chainVehicleRoutingProblem/configs/static_delivery/publication_model_v1.json:62)。

本次关联24个wall60单元（四例×两个原种子×U/SR/ER），不把fixed32首32前缀再作为独立支持；前缀同一性直接继承[fixed32_wall_prefix_identity.json](D:/PyCharm_/MASKCO-Main/research/paper_preparation_20261023/bottleneck_plan/post_ER_review_20261026/fixed32_wall_prefix_identity.json)。原完整候选重复率、接受率、迟到/未完成数及STOP直接引用[机制复盘.md](D:/PyCharm_/MASKCO-Main/research/paper_preparation_20261023/bottleneck_plan/post_ER_review_20261026/机制复盘.md)，没有重新计算这些整体指标。

## 同源、不同removed：可区分的信号

共关联993个严格源组；其中606组具有多个removed且出现不同完整有向路线集合。它们是同状态内的归档分支组，不是606个独立实例。新关联按实例列出：

|原实例|同源多removed组|其中不同完整结果组|同源同mask再访组|
|---|---:|---:|---:|
|r101|144|144|640|
|r201|169|169|462|
|rc101|171|171|436|
|rc201|122|122|328|

来源：[association_facts.json](D:/PyCharm_/MASKCO-Main/research/paper_preparation_20261023/bottleneck_plan/post_route_pool_research_20261026/archive_identifiability_review_DRAFT/association_facts.json)的same_source_associations；每组原成员由CSV source_group、source_record、selection_record、candidate_record定位。比较保留原搜索1006/1007与R/RC依赖，不增加独立几何数。

### 四例共同初始源：三臂原独立审计端点

确定性选取每例首个含U的严格跨臂源组、seed1006/iteration1，三臂全部保留，不按收益择优。十二条记录均在预算内、原已接受，并各有显式audited_offer记录；原candidate行的independently_audited=false仍单列保留，审计依据来自同迭代/同路线/同金额的offer。

|实例|严格源组|同一源U|U的完整ΔU|SR的完整ΔU|ER的完整ΔU|证据行|
|---|---|---:|---:|---:|---:|---|
|r101|S00001|215369.684416|+1038.916985|+835.221585|+1124.836840|[E000001](D:/PyCharm_/MASKCO-Main/research/paper_preparation_20261023/bottleneck_plan/post_route_pool_research_20261026/archive_identifiability_review_DRAFT/same_source_evidence.csv:2) / [E002003](D:/PyCharm_/MASKCO-Main/research/paper_preparation_20261023/bottleneck_plan/post_route_pool_research_20261026/archive_identifiability_review_DRAFT/same_source_evidence.csv:2004) / [E004095](D:/PyCharm_/MASKCO-Main/research/paper_preparation_20261023/bottleneck_plan/post_route_pool_research_20261026/archive_identifiability_review_DRAFT/same_source_evidence.csv:4096)|
|r201|S00238|214049.004034|+1235.464577|+949.157009|+1069.012775|[E012383](D:/PyCharm_/MASKCO-Main/research/paper_preparation_20261023/bottleneck_plan/post_route_pool_research_20261026/archive_identifiability_review_DRAFT/same_source_evidence.csv:12384) / [E014400](D:/PyCharm_/MASKCO-Main/research/paper_preparation_20261023/bottleneck_plan/post_route_pool_research_20261026/archive_identifiability_review_DRAFT/same_source_evidence.csv:14401) / [E015867](D:/PyCharm_/MASKCO-Main/research/paper_preparation_20261023/bottleneck_plan/post_route_pool_research_20261026/archive_identifiability_review_DRAFT/same_source_evidence.csv:15868)|
|rc101|S00528|252943.365473|+1071.270239|+889.283319|+889.283319|[E023126](D:/PyCharm_/MASKCO-Main/research/paper_preparation_20261023/bottleneck_plan/post_route_pool_research_20261026/archive_identifiability_review_DRAFT/same_source_evidence.csv:23127) / [E025248](D:/PyCharm_/MASKCO-Main/research/paper_preparation_20261023/bottleneck_plan/post_route_pool_research_20261026/archive_identifiability_review_DRAFT/same_source_evidence.csv:25249) / [E027337](D:/PyCharm_/MASKCO-Main/research/paper_preparation_20261023/bottleneck_plan/post_route_pool_research_20261026/archive_identifiability_review_DRAFT/same_source_evidence.csv:27338)|
|rc201|S00785|251213.950187|+1671.452607|+1473.806131|+1473.806131|[E035217](D:/PyCharm_/MASKCO-Main/research/paper_preparation_20261023/bottleneck_plan/post_route_pool_research_20261026/archive_identifiability_review_DRAFT/same_source_evidence.csv:35218) / [E037071](D:/PyCharm_/MASKCO-Main/research/paper_preparation_20261023/bottleneck_plan/post_route_pool_research_20261026/archive_identifiability_review_DRAFT/same_source_evidence.csv:37072) / [E038966](D:/PyCharm_/MASKCO-Main/research/paper_preparation_20261023/bottleneck_plan/post_route_pool_research_20261026/archive_identifiability_review_DRAFT/same_source_evidence.csv:38967)|

这些结果表明同一源解下，已访问不同removed的结果并不相同，且没有一个臂在这四个源解上统一占优。rc101/rc201的SR与ER首次removed只是顺序不同、集合相同，完整结果相同，不能当成两个不同子集的证据。

对应的三费用gain（源损失减候选损失；正数有利）为：

|实例|臂|品质gain/U|距离gain/U|制冷gain/U|完整ΔU|原记录|
|---|---|---:|---:|---:|---:|---|
|r101|U|+1144.483714|-96.293023|-9.273707|+1038.916985|[E000001](D:/PyCharm_/MASKCO-Main/research/paper_preparation_20261023/bottleneck_plan/post_route_pool_research_20261026/archive_identifiability_review_DRAFT/same_source_evidence.csv:2)|
|r101|SR|-226.603912|+931.184914|+130.640583|+835.221585|[E002003](D:/PyCharm_/MASKCO-Main/research/paper_preparation_20261023/bottleneck_plan/post_route_pool_research_20261026/archive_identifiability_review_DRAFT/same_source_evidence.csv:2004)|
|r101|ER|+519.735573|+513.454954|+91.646313|+1124.836840|[E004095](D:/PyCharm_/MASKCO-Main/research/paper_preparation_20261023/bottleneck_plan/post_route_pool_research_20261026/archive_identifiability_review_DRAFT/same_source_evidence.csv:4096)|
|r201|U|+1363.933119|-118.249921|-10.218621|+1235.464577|[E012383](D:/PyCharm_/MASKCO-Main/research/paper_preparation_20261023/bottleneck_plan/post_route_pool_research_20261026/archive_identifiability_review_DRAFT/same_source_evidence.csv:12384)|
|r201|SR|+648.526569|+263.136140|+37.494300|+949.157009|[E014400](D:/PyCharm_/MASKCO-Main/research/paper_preparation_20261023/bottleneck_plan/post_route_pool_research_20261026/archive_identifiability_review_DRAFT/same_source_evidence.csv:14401)|
|r201|ER|+1378.906493|-276.698684|-33.195034|+1069.012775|[E015867](D:/PyCharm_/MASKCO-Main/research/paper_preparation_20261023/bottleneck_plan/post_route_pool_research_20261026/archive_identifiability_review_DRAFT/same_source_evidence.csv:15868)|
|rc101|U|+1048.522111|+8.530089|+14.218039|+1071.270239|[E023126](D:/PyCharm_/MASKCO-Main/research/paper_preparation_20261023/bottleneck_plan/post_route_pool_research_20261026/archive_identifiability_review_DRAFT/same_source_evidence.csv:23127)|
|rc101|SR|+829.338528|+63.874920|-3.930129|+889.283319|[E025248](D:/PyCharm_/MASKCO-Main/research/paper_preparation_20261023/bottleneck_plan/post_route_pool_research_20261026/archive_identifiability_review_DRAFT/same_source_evidence.csv:25249)|
|rc101|ER|+829.338528|+63.874920|-3.930129|+889.283319|[E027337](D:/PyCharm_/MASKCO-Main/research/paper_preparation_20261023/bottleneck_plan/post_route_pool_research_20261026/archive_identifiability_review_DRAFT/same_source_evidence.csv:27338)|
|rc201|U|+1293.826190|+303.030997|+74.595421|+1671.452607|[E035217](D:/PyCharm_/MASKCO-Main/research/paper_preparation_20261023/bottleneck_plan/post_route_pool_research_20261026/archive_identifiability_review_DRAFT/same_source_evidence.csv:35218)|
|rc201|SR|+1290.859068|+142.413885|+40.533178|+1473.806131|[E037071](D:/PyCharm_/MASKCO-Main/research/paper_preparation_20261023/bottleneck_plan/post_route_pool_research_20261026/archive_identifiability_review_DRAFT/same_source_evidence.csv:37072)|
|rc201|ER|+1290.859068|+142.413885|+40.533178|+1473.806131|[E038966](D:/PyCharm_/MASKCO-Main/research/paper_preparation_20261023/bottleneck_plan/post_route_pool_research_20261026/archive_identifiability_review_DRAFT/same_source_evidence.csv:38967)|

原文件逐条引用：

- [r101_1006_wall60_U candidate](D:/PyCharm_/MASKCO-Main/C-VRP_Cold-chainVehicleRoutingProblem/results/static_delivery/economic_destroy_region_20261025/b02/outputs/candidates/r101_1006_wall60_U.jsonl:2)；[E000001](D:/PyCharm_/MASKCO-Main/research/paper_preparation_20261023/bottleneck_plan/post_route_pool_research_20261026/archive_identifiability_review_DRAFT/same_source_evidence.csv:2)；原独立offer：D:/PyCharm_/MASKCO-Main/C-VRP_Cold-chainVehicleRoutingProblem/results/static_delivery/economic_destroy_region_20261025/b02/outputs/candidates/r101_1006_wall60_U.jsonl:3；原源状态：D:/PyCharm_/MASKCO-Main/C-VRP_Cold-chainVehicleRoutingProblem/results/static_delivery/economic_destroy_region_20261025/b02/outputs/cells/r101_1006_wall60_U.json#history/0;iteration=0
- [r101_1006_wall60_SR candidate](D:/PyCharm_/MASKCO-Main/C-VRP_Cold-chainVehicleRoutingProblem/results/static_delivery/economic_destroy_region_20261025/b02/outputs/candidates/r101_1006_wall60_SR.jsonl:2)；[E002003](D:/PyCharm_/MASKCO-Main/research/paper_preparation_20261023/bottleneck_plan/post_route_pool_research_20261026/archive_identifiability_review_DRAFT/same_source_evidence.csv:2004)；原独立offer：D:/PyCharm_/MASKCO-Main/C-VRP_Cold-chainVehicleRoutingProblem/results/static_delivery/economic_destroy_region_20261025/b02/outputs/candidates/r101_1006_wall60_SR.jsonl:3；原源状态：D:/PyCharm_/MASKCO-Main/C-VRP_Cold-chainVehicleRoutingProblem/results/static_delivery/economic_destroy_region_20261025/b02/outputs/cells/r101_1006_wall60_SR.json#history/0;iteration=0
- [r101_1006_wall60_ER candidate](D:/PyCharm_/MASKCO-Main/C-VRP_Cold-chainVehicleRoutingProblem/results/static_delivery/economic_destroy_region_20261025/b02/outputs/candidates/r101_1006_wall60_ER.jsonl:2)；[E004095](D:/PyCharm_/MASKCO-Main/research/paper_preparation_20261023/bottleneck_plan/post_route_pool_research_20261026/archive_identifiability_review_DRAFT/same_source_evidence.csv:4096)；原独立offer：D:/PyCharm_/MASKCO-Main/C-VRP_Cold-chainVehicleRoutingProblem/results/static_delivery/economic_destroy_region_20261025/b02/outputs/candidates/r101_1006_wall60_ER.jsonl:3；原源状态：D:/PyCharm_/MASKCO-Main/C-VRP_Cold-chainVehicleRoutingProblem/results/static_delivery/economic_destroy_region_20261025/b02/outputs/cells/r101_1006_wall60_ER.json#history/0;iteration=0
- [r201_1006_wall60_U candidate](D:/PyCharm_/MASKCO-Main/C-VRP_Cold-chainVehicleRoutingProblem/results/static_delivery/economic_destroy_region_20261025/b02/outputs/candidates/r201_1006_wall60_U.jsonl:2)；[E012383](D:/PyCharm_/MASKCO-Main/research/paper_preparation_20261023/bottleneck_plan/post_route_pool_research_20261026/archive_identifiability_review_DRAFT/same_source_evidence.csv:12384)；原独立offer：D:/PyCharm_/MASKCO-Main/C-VRP_Cold-chainVehicleRoutingProblem/results/static_delivery/economic_destroy_region_20261025/b02/outputs/candidates/r201_1006_wall60_U.jsonl:3；原源状态：D:/PyCharm_/MASKCO-Main/C-VRP_Cold-chainVehicleRoutingProblem/results/static_delivery/economic_destroy_region_20261025/b02/outputs/cells/r201_1006_wall60_U.json#history/0;iteration=0
- [r201_1006_wall60_SR candidate](D:/PyCharm_/MASKCO-Main/C-VRP_Cold-chainVehicleRoutingProblem/results/static_delivery/economic_destroy_region_20261025/b02/outputs/candidates/r201_1006_wall60_SR.jsonl:2)；[E014400](D:/PyCharm_/MASKCO-Main/research/paper_preparation_20261023/bottleneck_plan/post_route_pool_research_20261026/archive_identifiability_review_DRAFT/same_source_evidence.csv:14401)；原独立offer：D:/PyCharm_/MASKCO-Main/C-VRP_Cold-chainVehicleRoutingProblem/results/static_delivery/economic_destroy_region_20261025/b02/outputs/candidates/r201_1006_wall60_SR.jsonl:3；原源状态：D:/PyCharm_/MASKCO-Main/C-VRP_Cold-chainVehicleRoutingProblem/results/static_delivery/economic_destroy_region_20261025/b02/outputs/cells/r201_1006_wall60_SR.json#history/0;iteration=0
- [r201_1006_wall60_ER candidate](D:/PyCharm_/MASKCO-Main/C-VRP_Cold-chainVehicleRoutingProblem/results/static_delivery/economic_destroy_region_20261025/b02/outputs/candidates/r201_1006_wall60_ER.jsonl:2)；[E015867](D:/PyCharm_/MASKCO-Main/research/paper_preparation_20261023/bottleneck_plan/post_route_pool_research_20261026/archive_identifiability_review_DRAFT/same_source_evidence.csv:15868)；原独立offer：D:/PyCharm_/MASKCO-Main/C-VRP_Cold-chainVehicleRoutingProblem/results/static_delivery/economic_destroy_region_20261025/b02/outputs/candidates/r201_1006_wall60_ER.jsonl:3；原源状态：D:/PyCharm_/MASKCO-Main/C-VRP_Cold-chainVehicleRoutingProblem/results/static_delivery/economic_destroy_region_20261025/b02/outputs/cells/r201_1006_wall60_ER.json#history/0;iteration=0
- [rc101_1006_wall60_U candidate](D:/PyCharm_/MASKCO-Main/C-VRP_Cold-chainVehicleRoutingProblem/results/static_delivery/economic_destroy_region_20261025/b02/outputs/candidates/rc101_1006_wall60_U.jsonl:2)；[E023126](D:/PyCharm_/MASKCO-Main/research/paper_preparation_20261023/bottleneck_plan/post_route_pool_research_20261026/archive_identifiability_review_DRAFT/same_source_evidence.csv:23127)；原独立offer：D:/PyCharm_/MASKCO-Main/C-VRP_Cold-chainVehicleRoutingProblem/results/static_delivery/economic_destroy_region_20261025/b02/outputs/candidates/rc101_1006_wall60_U.jsonl:3；原源状态：D:/PyCharm_/MASKCO-Main/C-VRP_Cold-chainVehicleRoutingProblem/results/static_delivery/economic_destroy_region_20261025/b02/outputs/cells/rc101_1006_wall60_U.json#history/0;iteration=0
- [rc101_1006_wall60_SR candidate](D:/PyCharm_/MASKCO-Main/C-VRP_Cold-chainVehicleRoutingProblem/results/static_delivery/economic_destroy_region_20261025/b02/outputs/candidates/rc101_1006_wall60_SR.jsonl:2)；[E025248](D:/PyCharm_/MASKCO-Main/research/paper_preparation_20261023/bottleneck_plan/post_route_pool_research_20261026/archive_identifiability_review_DRAFT/same_source_evidence.csv:25249)；原独立offer：D:/PyCharm_/MASKCO-Main/C-VRP_Cold-chainVehicleRoutingProblem/results/static_delivery/economic_destroy_region_20261025/b02/outputs/candidates/rc101_1006_wall60_SR.jsonl:3；原源状态：D:/PyCharm_/MASKCO-Main/C-VRP_Cold-chainVehicleRoutingProblem/results/static_delivery/economic_destroy_region_20261025/b02/outputs/cells/rc101_1006_wall60_SR.json#history/0;iteration=0
- [rc101_1006_wall60_ER candidate](D:/PyCharm_/MASKCO-Main/C-VRP_Cold-chainVehicleRoutingProblem/results/static_delivery/economic_destroy_region_20261025/b02/outputs/candidates/rc101_1006_wall60_ER.jsonl:2)；[E027337](D:/PyCharm_/MASKCO-Main/research/paper_preparation_20261023/bottleneck_plan/post_route_pool_research_20261026/archive_identifiability_review_DRAFT/same_source_evidence.csv:27338)；原独立offer：D:/PyCharm_/MASKCO-Main/C-VRP_Cold-chainVehicleRoutingProblem/results/static_delivery/economic_destroy_region_20261025/b02/outputs/candidates/rc101_1006_wall60_ER.jsonl:3；原源状态：D:/PyCharm_/MASKCO-Main/C-VRP_Cold-chainVehicleRoutingProblem/results/static_delivery/economic_destroy_region_20261025/b02/outputs/cells/rc101_1006_wall60_ER.json#history/0;iteration=0
- [rc201_1006_wall60_U candidate](D:/PyCharm_/MASKCO-Main/C-VRP_Cold-chainVehicleRoutingProblem/results/static_delivery/economic_destroy_region_20261025/b02/outputs/candidates/rc201_1006_wall60_U.jsonl:2)；[E035217](D:/PyCharm_/MASKCO-Main/research/paper_preparation_20261023/bottleneck_plan/post_route_pool_research_20261026/archive_identifiability_review_DRAFT/same_source_evidence.csv:35218)；原独立offer：D:/PyCharm_/MASKCO-Main/C-VRP_Cold-chainVehicleRoutingProblem/results/static_delivery/economic_destroy_region_20261025/b02/outputs/candidates/rc201_1006_wall60_U.jsonl:3；原源状态：D:/PyCharm_/MASKCO-Main/C-VRP_Cold-chainVehicleRoutingProblem/results/static_delivery/economic_destroy_region_20261025/b02/outputs/cells/rc201_1006_wall60_U.json#history/0;iteration=0
- [rc201_1006_wall60_SR candidate](D:/PyCharm_/MASKCO-Main/C-VRP_Cold-chainVehicleRoutingProblem/results/static_delivery/economic_destroy_region_20261025/b02/outputs/candidates/rc201_1006_wall60_SR.jsonl:2)；[E037071](D:/PyCharm_/MASKCO-Main/research/paper_preparation_20261023/bottleneck_plan/post_route_pool_research_20261026/archive_identifiability_review_DRAFT/same_source_evidence.csv:37072)；原独立offer：D:/PyCharm_/MASKCO-Main/C-VRP_Cold-chainVehicleRoutingProblem/results/static_delivery/economic_destroy_region_20261025/b02/outputs/candidates/rc201_1006_wall60_SR.jsonl:3；原源状态：D:/PyCharm_/MASKCO-Main/C-VRP_Cold-chainVehicleRoutingProblem/results/static_delivery/economic_destroy_region_20261025/b02/outputs/cells/rc201_1006_wall60_SR.json#history/0;iteration=0
- [rc201_1006_wall60_ER candidate](D:/PyCharm_/MASKCO-Main/C-VRP_Cold-chainVehicleRoutingProblem/results/static_delivery/economic_destroy_region_20261025/b02/outputs/candidates/rc201_1006_wall60_ER.jsonl:2)；[E038966](D:/PyCharm_/MASKCO-Main/research/paper_preparation_20261023/bottleneck_plan/post_route_pool_research_20261026/archive_identifiability_review_DRAFT/same_source_evidence.csv:38967)；原独立offer：D:/PyCharm_/MASKCO-Main/C-VRP_Cold-chainVehicleRoutingProblem/results/static_delivery/economic_destroy_region_20261025/b02/outputs/candidates/rc201_1006_wall60_ER.jsonl:3；原源状态：D:/PyCharm_/MASKCO-Main/C-VRP_Cold-chainVehicleRoutingProblem/results/static_delivery/economic_destroy_region_20261025/b02/outputs/cells/rc201_1006_wall60_ER.json#history/0;iteration=0

原b02快照[economic_destroy_worker.py](D:/PyCharm_/MASKCO-Main/C-VRP_Cold-chainVehicleRoutingProblem/results/static_delivery/economic_destroy_region_20261025/b02/source_snapshot/economic_destroy_worker.py:73)记录同一repair包装与candidate保存，84—92行固定B插入索引并只替换移除接口；[timed_search.py](D:/PyCharm_/MASKCO-Main/C-VRP_Cold-chainVehicleRoutingProblem/scripts/static_profit/timed_search.py:72)保留同一热图—repair—严格改善链，[profit_search.py](D:/PyCharm_/MASKCO-Main/C-VRP_Cold-chainVehicleRoutingProblem/scripts/static_profit/profit_search.py:104)固定sorted(removed)、regret2和稳定选择。源码仅作文本阅读，没有导入。

这能把“已访问removed的完整结果差异”与“换修复算法/换接受规则”区分开。它仍包括removed改变部分输入和热图后的下游作用，不能进一步分解为移除集合、热图质量或逐步regret分别贡献多少。跨臂原时间并不相同，在线选择成本也不同，不能把表内候选ΔU当作新策略的同时间收益。

### 同一U轨迹内的非改善与改善分支

各单元采用“最早出现的合格源组、最早两个不同removed且不同完整结果”作描述性见证，不取最大收益。下表两条分支开始前工作解相同；首条未接受，工作解保留后才产生次条。

|实例/种子|源组|迭代A/B|同一源U|A完整ΔU|B完整ΔU|B−A/U|原证据|
|---|---|---|---:|---:|---:|---:|---|
|r101/1006|S00009|9/10|219809.043490|-53.090045|+177.717812|+230.807856|[E000009](D:/PyCharm_/MASKCO-Main/research/paper_preparation_20261023/bottleneck_plan/post_route_pool_research_20261026/archive_identifiability_review_DRAFT/same_source_evidence.csv:10) / [E000010](D:/PyCharm_/MASKCO-Main/research/paper_preparation_20261023/bottleneck_plan/post_route_pool_research_20261026/archive_identifiability_review_DRAFT/same_source_evidence.csv:11)|
|r101/1007|S00116|9/10|218425.683280|-11.428134|+248.353011|+259.781146|[E006283](D:/PyCharm_/MASKCO-Main/research/paper_preparation_20261023/bottleneck_plan/post_route_pool_research_20261026/archive_identifiability_review_DRAFT/same_source_evidence.csv:6284) / [E006284](D:/PyCharm_/MASKCO-Main/research/paper_preparation_20261023/bottleneck_plan/post_route_pool_research_20261026/archive_identifiability_review_DRAFT/same_source_evidence.csv:6285)|
|r201/1006|S00259|22/23|221084.206806|-47.943936|+172.729552|+220.673489|[E012404](D:/PyCharm_/MASKCO-Main/research/paper_preparation_20261023/bottleneck_plan/post_route_pool_research_20261026/archive_identifiability_review_DRAFT/same_source_evidence.csv:12405) / [E012405](D:/PyCharm_/MASKCO-Main/research/paper_preparation_20261023/bottleneck_plan/post_route_pool_research_20261026/archive_identifiability_review_DRAFT/same_source_evidence.csv:12406)|
|r201/1007|S00390|9/10|218466.211169|-26.979611|+578.466594|+605.446205|[E017257](D:/PyCharm_/MASKCO-Main/research/paper_preparation_20261023/bottleneck_plan/post_route_pool_research_20261026/archive_identifiability_review_DRAFT/same_source_evidence.csv:17258) / [E017258](D:/PyCharm_/MASKCO-Main/research/paper_preparation_20261023/bottleneck_plan/post_route_pool_research_20261026/archive_identifiability_review_DRAFT/same_source_evidence.csv:17259)|
|rc101/1006|S00536|9/10|257532.277249|-227.431165|+621.057499|+848.488664|[E023134](D:/PyCharm_/MASKCO-Main/research/paper_preparation_20261023/bottleneck_plan/post_route_pool_research_20261026/archive_identifiability_review_DRAFT/same_source_evidence.csv:23135) / [E023135](D:/PyCharm_/MASKCO-Main/research/paper_preparation_20261023/bottleneck_plan/post_route_pool_research_20261026/archive_identifiability_review_DRAFT/same_source_evidence.csv:23136)|
|rc101/1007|S00674|12/13|257653.536285|+0.000000|+132.920735|+132.920735|[E029416](D:/PyCharm_/MASKCO-Main/research/paper_preparation_20261023/bottleneck_plan/post_route_pool_research_20261026/archive_identifiability_review_DRAFT/same_source_evidence.csv:29417) / [E029417](D:/PyCharm_/MASKCO-Main/research/paper_preparation_20261023/bottleneck_plan/post_route_pool_research_20261026/archive_identifiability_review_DRAFT/same_source_evidence.csv:29418)|
|rc201/1006|S00800|16/17|258850.457066|-13.461559|+136.206809|+149.668368|[E035232](D:/PyCharm_/MASKCO-Main/research/paper_preparation_20261023/bottleneck_plan/post_route_pool_research_20261026/archive_identifiability_review_DRAFT/same_source_evidence.csv:35233) / [E035233](D:/PyCharm_/MASKCO-Main/research/paper_preparation_20261023/bottleneck_plan/post_route_pool_research_20261026/archive_identifiability_review_DRAFT/same_source_evidence.csv:35234)|
|rc201/1007|S00891|12/13|256983.912441|-66.261544|+517.497560|+583.759104|[E040967](D:/PyCharm_/MASKCO-Main/research/paper_preparation_20261023/bottleneck_plan/post_route_pool_research_20261026/archive_identifiability_review_DRAFT/same_source_evidence.csv:40968) / [E040968](D:/PyCharm_/MASKCO-Main/research/paper_preparation_20261023/bottleneck_plan/post_route_pool_research_20261026/archive_identifiability_review_DRAFT/same_source_evidence.csv:40969)|

这些A行仅有原在线严格评价，B行另有原独立audited_offer；不能把两侧都写成独立审计对照。原审计层级、接受、完成时间和预算资格均在CSV原样列出。更强的审计覆盖来自上一节共同初始源十二条，而不是对这些A行补做审计。

严格跨臂源组仅7个：四例初始源，以及r101/1007、rc101/1006、rc201/1006各一个SR/ER仍同源的后继组。其他已经分叉的轨迹没有强行配对。逐组文件引用见association_facts.json exact_source_cross_arm_groups。

## 同源、同removed：没有修复决策反事实

在本次同源/同mask关联中，没有发现**不同完整路线集合**。这只描述已保存的重复输入输出；不证明未访问的重建不存在更优解。b02 candidate没有十步选择日志，因而也不能从“相同终点”倒推出每一步完全相同。没有发现“固定同源同mask，只换某次修复决策并得到另一完整经济终点”的已存对照。

证据为CSV source_group+removed+candidate_record关联及association_facts.json same_source_same_mask_different_outputs（空列表）；原逐点修复语义见profit_search.py:104—127。这里只补同源关联，不重算旧重复率。

## 首次动作可以接上实际终点，但没有替代分支终点

16个旧上下文的B/R各一条十步轨迹，共32条，首次动作与实际完整终点可以无歧义连接。选定客户的首步top8与run03中**B/f0_r0**的shortlists一致，首步所选ΔU或singleton值可在原动作表定位；final与该记录最后一步after一致。关联结果见association_facts.json first_action_joins。

|原上下文|首次客户/route/position|首步插入ΔU|该B完整终点U|对应关系|原JSONL行|
|---|---|---:|---:|---|---|
|r101_1000_t10|64 / 20 / 1|+1286.241281|221524.332715|明确对接|D:/PyCharm_/MASKCO-Main/research/paper_preparation_20261023/bottleneck_plan/repair_reuse_replay_20261025/r03/outputs/records.jsonl:1|
|r101_1000_t50|34 / 32 / 1|+2173.294628|221425.215434|明确对接|D:/PyCharm_/MASKCO-Main/research/paper_preparation_20261023/bottleneck_plan/repair_reuse_replay_20261025/r03/outputs/records.jsonl:4|
|r101_1001_t10|2 / 42 / 0|+986.684667|221393.894018|明确对接|D:/PyCharm_/MASKCO-Main/research/paper_preparation_20261023/bottleneck_plan/repair_reuse_replay_20261025/r03/outputs/records.jsonl:5|
|r101_1001_t50|55 / 17 / 2|+256.090508|221441.552955|明确对接|D:/PyCharm_/MASKCO-Main/research/paper_preparation_20261023/bottleneck_plan/repair_reuse_replay_20261025/r03/outputs/records.jsonl:8|
|r201_1000_t10|32 / 23 / 1|+3553.666499|221954.753021|明确对接|D:/PyCharm_/MASKCO-Main/research/paper_preparation_20261023/bottleneck_plan/repair_reuse_replay_20261025/r03/outputs/records.jsonl:9|
|r201_1000_t50|66 / 21 / 1|+3854.572791|221953.400039|明确对接|D:/PyCharm_/MASKCO-Main/research/paper_preparation_20261023/bottleneck_plan/repair_reuse_replay_20261025/r03/outputs/records.jsonl:12|
|r201_1001_t10|57 / 8 / 1|+1093.851245|222048.989639|明确对接|D:/PyCharm_/MASKCO-Main/research/paper_preparation_20261023/bottleneck_plan/repair_reuse_replay_20261025/r03/outputs/records.jsonl:13|
|r201_1001_t50|39 / 16 / 0|+4862.875071|222119.919447|明确对接|D:/PyCharm_/MASKCO-Main/research/paper_preparation_20261023/bottleneck_plan/repair_reuse_replay_20261025/r03/outputs/records.jsonl:16|
|rc101_1000_t10|10 / 10 / 0|+4775.079351|260162.947987|明确对接|D:/PyCharm_/MASKCO-Main/research/paper_preparation_20261023/bottleneck_plan/repair_reuse_replay_20261025/r03/outputs/records.jsonl:17|
|rc101_1000_t50|19 / 21 / 0|+6289.360140|260176.859770|明确对接|D:/PyCharm_/MASKCO-Main/research/paper_preparation_20261023/bottleneck_plan/repair_reuse_replay_20261025/r03/outputs/records.jsonl:20|
|rc101_1001_t10|26 / 8 / 1|+4539.805261|260367.880064|明确对接|D:/PyCharm_/MASKCO-Main/research/paper_preparation_20261023/bottleneck_plan/repair_reuse_replay_20261025/r03/outputs/records.jsonl:21|
|rc101_1001_t50|59 / 20 / 0|+2929.403028|260386.447486|明确对接|D:/PyCharm_/MASKCO-Main/research/paper_preparation_20261023/bottleneck_plan/repair_reuse_replay_20261025/r03/outputs/records.jsonl:24|
|rc201_1000_t10|33 / 22 / 0|+1493.080277|259714.061185|明确对接|D:/PyCharm_/MASKCO-Main/research/paper_preparation_20261023/bottleneck_plan/repair_reuse_replay_20261025/r03/outputs/records.jsonl:25|
|rc201_1000_t50|30 / 21 / 2|+1504.579900|259863.828115|明确对接|D:/PyCharm_/MASKCO-Main/research/paper_preparation_20261023/bottleneck_plan/repair_reuse_replay_20261025/r03/outputs/records.jsonl:28|
|rc201_1001_t10|30 / 20 / 2|+1504.579900|259835.748382|明确对接|D:/PyCharm_/MASKCO-Main/research/paper_preparation_20261023/bottleneck_plan/repair_reuse_replay_20261025/r03/outputs/records.jsonl:29|
|rc201_1001_t50|28 / 20 / 1|+1476.688945|259865.724882|明确对接|D:/PyCharm_/MASKCO-Main/research/paper_preparation_20261023/bottleneck_plan/repair_reuse_replay_20261025/r03/outputs/records.jsonl:32|

这些插入ΔU是相对当时不完整解的单次增量，不能与完整工作解的ΔU相混。旧状态来自WM/dev09归档，状态与removed由[plan.json](D:/PyCharm_/MASKCO-Main/research/paper_preparation_20261023/economic_shortlist_diagnostic_20261024/plan.json)锁定；本次B排序来自既有f0_r0缓存，依据[cache_reuse_verification.json](D:/PyCharm_/MASKCO-Main/C-VRP_Cold-chainVehicleRoutingProblem/results/static_delivery/economic_action_readout_20261025/run03/outputs/P1/cache_reuse_verification.json)和[identity_readout_checks.json](D:/PyCharm_/MASKCO-Main/C-VRP_Cold-chainVehicleRoutingProblem/results/static_delivery/economic_action_readout_20261025/run03/outputs/P1/identity_readout_checks.json)，没有使用dev09 H_priority冒充f0_r0结果。

B/R是同一修复决策的工程等价记录，原等价结论直接继承[equivalence.json](D:/PyCharm_/MASKCO-Main/research/paper_preparation_20261023/bottleneck_plan/repair_reuse_replay_20261025/r03/outputs/equivalence.json)和[README.md](D:/PyCharm_/MASKCO-Main/research/paper_preparation_20261023/bottleneck_plan/repair_reuse_replay_20261025/r03/README.md)。Q/T/S没有P2完整搜索结果，首次其他可行动作只保存了单步真值，没有“换该动作后继续九步”的完整终点。把这些未执行分支补成相同终点或0收益都没有依据。

## 唯一池域外改善见证：两条旧路线换成三条已有路线

rc101/1006的r02端点比B30高6.397512U、比原B60低22.990658U；原p07成员判定false。完整B30与p07源路线逐元组相同，p07实际返回仍与B持平且判据UNKNOWN。引用：D:/PyCharm_/MASKCO-Main/C-VRP_Cold-chainVehicleRoutingProblem/results/static_delivery/route_pool_recombination_20261026/r02/download/outputs/pools/rc101_1006_wall60_U/pool_result.json；D:/PyCharm_/MASKCO-Main/C-VRP_Cold-chainVehicleRoutingProblem/results/static_delivery/fixed_skeleton_gap_20261026/p07_5090/download/inputs/archived_contexts8_DRAFT.json#id=rc101_1006_wall60_U_iteration1112；D:/PyCharm_/MASKCO-Main/C-VRP_Cold-chainVehicleRoutingProblem/results/static_delivery/fixed_skeleton_gap_20261026/p07_5090/download/outputs/contexts/rc101_1006_wall60_U_iteration1112/context_result.json。

相对B30，唯有以下五条既有路线进入/退出；其他路线未变。这里列的是已有tuple的集合差，不生成联合动作或新路线。

|角色|归档有向路线|池列|首次history/iteration|首次秒数|路线原U|品质损失|距离费|制冷费|原列出处|
|---|---|---:|---|---:|---:|---:|---:|---:|---|
|DROPPED_FROM_B30|[66, 56]|35|1/1|0.107014|5443.366794|217.765372|140.999970|31.201197|D:/PyCharm_/MASKCO-Main/C-VRP_Cold-chainVehicleRoutingProblem/results/static_delivery/route_pool_recombination_20261026/r02/download/inputs/pools/rc101_1006_wall60_U.json#columns/35|
|DROPPED_FROM_B30|[91, 80]|120|13/15|0.679772|4070.264049|149.404951|87.648864|26.015470|D:/PyCharm_/MASKCO-Main/C-VRP_Cold-chainVehicleRoutingProblem/results/static_delivery/route_pool_recombination_20261026/r02/download/inputs/pools/rc101_1006_wall60_U.json#columns/120|
|ADDED_TO_RETURN|[56, 91]|166|30/66|1.879553|4976.372754|196.837943|129.991466|30.131170|D:/PyCharm_/MASKCO-Main/C-VRP_Cold-chainVehicleRoutingProblem/results/static_delivery/route_pool_recombination_20261026/r02/download/inputs/pools/rc101_1006_wall60_U.json#columns/166|
|ADDED_TO_RETURN|[66]|167|30/66|1.879553|2490.937862|66.840641|91.268834|17.619331|D:/PyCharm_/MASKCO-Main/C-VRP_Cold-chainVehicleRoutingProblem/results/static_delivery/route_pool_recombination_20261026/r02/download/inputs/pools/rc101_1006_wall60_U.json#columns/167|
|ADDED_TO_RETURN|[80]|34|1/1|0.107014|2052.717738|46.708744|53.310412|13.929772|D:/PyCharm_/MASKCO-Main/C-VRP_Cold-chainVehicleRoutingProblem/results/static_delivery/route_pool_recombination_20261026/r02/download/inputs/pools/rc101_1006_wall60_U.json#columns/34|

新组合使用[56,91]、[66]（原history30/iteration66、1.879553秒）和[80]（原history1/iteration1、0.107014秒），替代B30中的[66,56]和[91,80]。所有路线均来自该池自己的前30秒归档，未从其他池或后30秒扩充；成本直接来自列内cost_source的原独立审计行。并非证明这三条路线由同一个十客户修复同时提出。

|金额/车辆|B30原值|R30原值|R30−B30|
|---|---:|---:|---:|
|净效益|260304.372166|260310.769677|+6.397512|
|品质价值损失|15477.328132|15420.545136|-56.782996|
|距离费|9711.217513|9757.139391|+45.921878|
|制冷费|1840.415522|1844.879129|+4.463607|
|车辆数|37.000000|38.000000|+1.000000|

品质损失减少约56.7830U，被距离费增加约45.9219U和制冷费增加约4.4636U部分抵消；车辆37→38没有单独奖励。该有限见证不能证明一个廉价k-opt、非贪心回插或片段生成器能够取得它，也没有支付在线30+30预算的收益证据。r02原STOP和p07 UNKNOWN直接保留。

## 推断边界

信号仅支持“已访问移除/候选生成存在同源的经济结果异质性”。未访问子集、替代修复序列、可学习性、达到这些分支的概率与在线机会成本均未识别。四例只属于两个历史可见R/RC几何，搜索重复不增加独立实例；不做优胜显著性检验，不把已访问最高值写成新策略收益。既有整体接受率、重复率、STOP和审计结论沿原报告引用，未重算。
