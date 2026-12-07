# 独立几何条件下的经济教师蒸馏：研究准入包

2026-10-31。**研究准备完成，但数据/证据准入未满足。DATA_ADMISSION_NOT_MET；RESEARCH_ONLY_NO_RUN。** 本目录全部未启用，不构成训练或搜索启动令。

现有作者VRPTWQ的56份实例仅四组几何；47份纳入冻结运行域。四组均已开发可见，并在不同合法折的训练池中出现。12份终点的元数据明确记录了这种训练来源。原Solomon是这些坐标的父来源，新增窗口、种子、旋转或重新分折都不能提供独立确认几何。

核对本地候选及公开来源说明后，本轮没有确认同时符合100客户、20吨、K≤100、原冷链字段/单位且可分离train、development、confirmation的独立几何集合。该结论限定于已核对来源，不声称所有公开数据均不存在。来源缺失及必须另批的变化见[DATA_ADMISSION](D:/PyCharm_/MASKCO-Main/research/paper_preparation_20261023/bottleneck_plan/data_teacher_protocol_prepared_20261031/DATA_ADMISSION.md)。

教师研究也有明确前史：基础已经使用经济教师，全池ALNS升级已经完成；fold0共228条、38实例、六条件，已存升级平均+5232.722217 U，228/228改善。旧四标签替换仅改4/228，学生60秒−13.887784 U并停止。这些记录没有证明新独立数据上仍存在足够的全池教师提升空间。

唯一保留的研究处理为C0/C1同数据、同骨架、同损失与优化器、同样本曝光及原B在线修复，只改变预先规定的教师质量档。未来C1拟从C0路线追加一次固定60秒冻结ALNS，不搜索教师算法。新数据全池教师须先过覆盖、提升与独立审计门槛，才允许六次配对学生训练。具体训练更新数、实例清单、矩阵和总预算尚不具备定额条件，未生成execution、ACTIVE scope、register/start或作业脚本。

## 交付入口

|文件|内容|
|---|---|
|[geometry_exposure.csv](D:/PyCharm_/MASKCO-Main/research/paper_preparation_20261023/bottleneck_plan/data_teacher_protocol_prepared_20261031/geometry_exposure.csv)|112行：56份作者数据与56份原Solomon父文件；几何、窗口、历史角色、实际可见性及训练来源分列|
|[DATA_ADMISSION.md](D:/PyCharm_/MASKCO-Main/research/paper_preparation_20261023/bottleneck_plan/data_teacher_protocol_prepared_20261031/DATA_ADMISSION.md)|数据资格结论、来源字段/单位/规模/许可与缺口|
|[TEACHER_EVIDENCE.md](D:/PyCharm_/MASKCO-Main/research/paper_preparation_20261023/bottleneck_plan/data_teacher_protocol_prepared_20261031/TEACHER_EVIDENCE.md)|合法train教师证据、原全池升级与新处理的区别|
|[PROTOCOL_AMENDMENT_DRAFT.md](D:/PyCharm_/MASKCO-Main/research/paper_preparation_20261023/bottleneck_plan/data_teacher_protocol_prepared_20261031/PROTOCOL_AMENDMENT_DRAFT.md)|新协议必须审批的差异|
|[paired_training_and_confirmation_DRAFT.md](D:/PyCharm_/MASKCO-Main/research/paper_preparation_20261023/bottleneck_plan/data_teacher_protocol_prepared_20261031/paired_training_and_confirmation_DRAFT.md)|唯一配对设计、一次开发、一次独立确认、候选门槛|
|[BUDGET_APPLICATION_DRAFT.md](D:/PyCharm_/MASKCO-Main/research/paper_preparation_20261023/bottleneck_plan/data_teacher_protocol_prepared_20261031/BUDGET_APPLICATION_DRAFT.md)|历史实账、可推导数量与无法定额的原因|
|[CONTINUOUS_EXECUTION_DRAFT.md](D:/PyCharm_/MASKCO-Main/research/paper_preparation_20261023/bottleneck_plan/data_teacher_protocol_prepared_20261031/CONTINUOUS_EXECUTION_DRAFT.md)|未来一次审批的条件链及失败停止规则|

补充证据为[checkpoint_training_sources.csv](D:/PyCharm_/MASKCO-Main/research/paper_preparation_20261023/bottleneck_plan/data_teacher_protocol_prepared_20261031/checkpoint_training_sources.csv)、[teacher_evidence_summary.csv](D:/PyCharm_/MASKCO-Main/research/paper_preparation_20261023/bottleneck_plan/data_teacher_protocol_prepared_20261031/teacher_evidence_summary.csv)、[metadata_provenance.json](D:/PyCharm_/MASKCO-Main/research/paper_preparation_20261023/bottleneck_plan/data_teacher_protocol_prepared_20261031/metadata_provenance.json)及[preparation_costs.json](D:/PyCharm_/MASKCO-Main/research/paper_preparation_20261023/bottleneck_plan/data_teacher_protocol_prepared_20261031/preparation_costs.json)。

## 下一次需要解决的准入事项

需要原始来源提供可追溯且满足当前口径的新几何，并锁定几何隔离的三个角色及许可；否则只能提出新的数据范围/单位/问题协议申请。放宽100客户、增加确定性物理映射或改变任务类型都不是当前授权。未知字段不补造，原outer-test不转train，不回到旧四例试跑。

数据成立后还需以新train全池为对象，批准唯一教师生成与质量门槛、样本曝光、六次训练、完整矩阵与各池上限，才能提交可执行的一次性审批包。当前草案不满足该条件。

## 冻结与证据边界

METHOD_FINAL、固定适配版、12份1440终点、基础16/5/4/4、所有旧STOP及历史失败保持；不改选档案Q或M-D。旧D已经包含有向输入、后继监督、Q/K和骨干训练，不重新命名为新路线。六对比方法不修改、不运行、不统一排名。

本轮数值预算/数值调用均为0；只读取元数据、已有评分和说明，进行表格算术及文档编写。未加载权重、调用模型、训练、拟合、生成标签、评价路线、搜索、性能测试、连接实验服务器或登记作业；仅核对公开网页元数据，未下载实例。正式101—110、原outer-test、CPU资格与108项继续关闭，监控PAUSED，无提交推送。
