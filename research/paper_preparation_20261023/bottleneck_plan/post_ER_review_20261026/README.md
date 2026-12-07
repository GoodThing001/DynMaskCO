# post_ER_review_20261026

只读机制复盘完成；未启动b03或任何数值实验，ER维持STOP。

- [机制复盘](D:/PyCharm_/MASKCO-Main/research/paper_preparation_20261023/bottleneck_plan/post_ER_review_20261026/机制复盘.md)
- [证据表](D:/PyCharm_/MASKCO-Main/research/paper_preparation_20261023/bottleneck_plan/post_ER_review_20261026/证据表.csv) / [JSON证据](D:/PyCharm_/MASKCO-Main/research/paper_preparation_20261023/bottleneck_plan/post_ER_review_20261026/evidence.json)
- [原调研方向及STOP覆盖](D:/PyCharm_/MASKCO-Main/research/paper_preparation_20261023/bottleneck_plan/post_ER_review_20261026/原方向核对.md)
- [唯一假设与待审批P0草案](D:/PyCharm_/MASKCO-Main/research/paper_preparation_20261023/bottleneck_plan/post_ER_review_20261026/后续方案_DRAFT.md)
- [全量汇总](D:/PyCharm_/MASKCO-Main/research/paper_preparation_20261023/bottleneck_plan/post_ER_review_20261026/summary.json)

|数据文件|内容|
|---|---|
|reconstruction_details.csv|47,386条完整候选的同工作解差额、接受、集中度、时间及来源|
|unit_metrics48.csv / per_case_metrics24.csv / macro_metrics6.csv|逐单元、逐实例、四实例等权|
|stage_unit_metrics.csv / stage_macro_metrics.csv|重建序号、时间、路线数、HHI分组及支持数|
|stage_within_unit_associations.csv / association_macro_by_time.csv|按时间的单元内关联，不是因果效应|
|novelty_unit_metrics.csv / novelty_macro_metrics12.csv|同源同移除集首次/重复提案的辅助描述|
|mask_support48.csv|不同移除集合和锚点数|
|unknowns48.csv|21轮未完成、1条迟到和字段缺失|
|fixed32_wall_prefix_identity.json|768对首32候选相同，不是独立重复|
|archived_contexts8_DRAFT.json|八条旧U停滞上下文，仅摘录未评价|

分析入口review_archive.py、supplement_archive.py和build_documents.py只导入标准库并读取归档，采用独立写出、不覆盖。复查表格和来源指针，无需求解器或网络。association_macro_by_time.csv为读取相关表后的直接描述汇总。

只读结果不足以选定新在线算法。唯一待证伪假设及P0数学准备仍待批准，未提交数值矩阵；预算16/5/4/4、METHOD_FINAL、12终点、全部STOP与监控PAUSED保持。
