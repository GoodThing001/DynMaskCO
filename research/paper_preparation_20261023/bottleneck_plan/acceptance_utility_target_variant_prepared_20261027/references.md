# 数据、划分、尺度及置换引用

本次只读既有参数/索引元数据，未打开admitted_candidates.jsonl生成真实目标或特征数组。原记录参数齐备，可形成单因素方案。

原准入：[admission.json](D:/PyCharm_/MASKCO-Main/C-VRP_Cold-chainVehicleRoutingProblem/results/static_delivery/archival_removal_ranking_20261026/a02/admission.json)。
固定数据：[admitted_candidates.jsonl](D:/PyCharm_/MASKCO-Main/C-VRP_Cold-chainVehicleRoutingProblem/results/static_delivery/archival_removal_ranking_20261026/a02/admitted_candidates.jsonl)，仅原group_supported=true。
锁定协议：[validation_protocol.md](D:/PyCharm_/MASKCO-Main/research/paper_preparation_20261023/bottleneck_plan/archival_removal_ranking_plan_20261026/validation_protocol.md)。

|留出|训练组/候选|评估组/候选|固定原s_y|原置换种子|
|---|---:|---:|---:|---:|
|r101|109/11650|37/4214|53.57027093838218|41000|
|r201|109/11929|37/3935|61.08191004127718|41001|
|rc101|98/11941|48/3923|50.18157644707273|41002|
|rc201|122/12072|24/3792|57.705035270532875|41003|

完整mean/std值、训练/评估source_group清单、参数路径及JSON字段见reference_inventory.json；表格机器引用见split_scale_references.csv。没有新增估计值或a(y)尺度。

## 候选顺序与映射语义

a02 source_snapshot/run_archival_removal_ranking_v1.py第248行以refs[0]排序组内候选，第310行按source_group排序训练组，第330—332行保存并使用order映射。此处仅文本阅读，不执行该入口。
a02 group_metrics.csv每组R行的selected_evidence_ids列包含原组内全体候选的有序refs[0]。未来读取原admitted记录时按这些ID对接，而不是按当前磁盘行次序或收益重排。字段中的候选数、索引长度、原S置换长度及双射均能从既有元数据直接核对。
π_g[j]=order[j]意味着训练位置j使用原顺序第order[j]条监督；A不置换，S_A使用同一映射作用于a(y)。随机种子只作原来源身份，不再次调用random.shuffle。原同源、同mask去重及隔离结论继承，不重构路线签名或重新判准入。

## 原对照及上界

逐组控制来自[group_metrics.csv](D:/PyCharm_/MASKCO-Main/C-VRP_Cold-chainVehicleRoutingProblem/results/static_delivery/archival_removal_ranking_20261026/a02/group_metrics.csv)；逐实例控制来自[case_metrics.csv](D:/PyCharm_/MASKCO-Main/C-VRP_Cold-chainVehicleRoutingProblem/results/static_delivery/archival_removal_ranking_20261026/a02/case_metrics.csv)，L/R/F/O对应行号见reference_inventory.json。
原负结论：[REPORT.md](D:/PyCharm_/MASKCO-Main/C-VRP_Cold-chainVehicleRoutingProblem/results/static_delivery/archival_removal_ranking_20261026/a02/REPORT.md)，D_accept(L−R)=−0.703518U，STOP保持。
表示上界：[README.md](D:/PyCharm_/MASKCO-Main/research/paper_preparation_20261023/bottleneck_plan/four_feature_ceiling_review_20261026/README.md)，T−R=9.387277U、T−L=10.090795U仅引用，不重算；不能证明训练目标导致旧失败。

当前引用清单核对仅限元数据的可用性和对应关系，不是重新准入、效果复算、拟合测试或数值试跑。没有新增接口，因而本轮没有运行人工或旧测试。关键引用若后续缺失，则NOT_READY，不通过生成新统计或置换恢复。
