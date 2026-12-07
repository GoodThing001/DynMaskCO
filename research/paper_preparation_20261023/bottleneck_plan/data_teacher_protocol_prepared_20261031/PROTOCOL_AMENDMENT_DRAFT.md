# 新协议差异申请草案

**DRAFT / NOT_AUTHORIZED / DATA_ADMISSION_NOT_MET。** 原冻结协议未修改。本文件不能作为执行合同。

权威基线为[publication_model_v1.json](D:/PyCharm_/MASKCO-Main/C-VRP_Cold-chainVehicleRoutingProblem/configs/static_delivery/publication_model_v1.json)、[科研冻结审查](D:/PyCharm_/MASKCO-Main/C-VRP_Cold-chainVehicleRoutingProblem/docs/static_delivery_research_20261021/科研冻结审查_v1.md)及[METHOD_FINAL](D:/PyCharm_/MASKCO-Main/research/paper_preparation_20261023/main_model_locked_handoff_20261024/METHOD_FINAL.json)。

## 保持的内容

100原客户、20,000kg、K≤100、多车总净效益U；恰好一次覆盖、容量、客户服务开始硬窗、服务完成品质、回仓硬约束；连续等待和规范最晚可行出库；分钟、kg、km、K与U。价格5/3 U/kg、距离1 U/km、制冷0.0972 U/车分钟及原三个品质动力学/阈值情景保留为研究设定，不改称新数据实测商品参数。

学生仍为16层编码/6层解码、width256、8头、原16通道partial输入、原对称热图、mask20、客户行均值CE、原AdamW（lr/wd均1e−4、clip1）、default训练/highest推理。在线仍为一次热图、均匀remove10/top8/fallback=False、精确regret2/singleton和严格改善>1e−7；原审计/时钟规则保持。两臂同架构、同数据量、同条件、同更新数、同B修复。

## 必须明确审批的变化

|条款|现行冻结身份|拟申请及当前缺口|
|---|---|---|
|数据范围|作者固定commit的56文件/47纳入、四历史可见几何|申请新增独立原始100客户几何；当前没有合格来源、清单或数量，不能启用|
|单位/来源映射|作者已定义km/kg/min、20吨、服务与窗口口径|若新来源无这些字段，不能直接套系数；任何映射须逐字段给来源及推导。需造窗口/需求/服务时，该来源不准入本方案|
|业务结构|单仓静态必送、完整返仓|不得以删除多仓/拒单/取送/库存/cross-dock约束完成适配；若坚持使用不同任务，须独立问题协议，当前路线不自动覆盖|
|数据角色|四折历史train/validation，正式outer-test关闭|新train、development、confirmation按独立几何一次封存；旧outer-test不转train。旧四组只保留历史证据|
|教师处理|全池经济VNS短预算＋ALNS1秒已升级|固定C0质量档与C1追加60秒单算法档，全新合法train全池；独立质量准入先于学生训练|
|训练终点|原12份1440锁定终点|新增六次独立训练，三根配对；仅一个按样本曝光导出的新终点，不覆盖12旧终点|
|评估与锁定|旧几何开发条件性证据；旧STOP均保持|一次development通过才封存三根C1并一次confirmation，不从根/中间点选优。候选25U、几何改善比例与最差界需单独批准|
|成本|基础16/5/4/4及各活动历史实账|新增教师、六训练和在线矩阵各自申请独立累计保护；原账不退款/清零，不把旧剩余自动转给本包|
|对比|冻结六方法，四个神经对照fold0单根旧训练|仅ALNS作为本研究冻结同批参照，DIST为相同B骨架距离排序控制；其他方法不修改运行，不与不对齐旧分数统一排名|

## 需要交回审批的具体材料

完整来源及许可、未经本项目生成/裁剪的原件清单、原有几何关系与实际暴露记录、逐字段单位/硬约束映射、几何级三角色和封存责任；随后提供具体样本数量与曝光步数、教师生成/质量门槛、六模型种子与矩阵顺序、确认门槛、每阶段时间/调用池/资源及失败分支。当前缺口不能用空实例名或null预算伪装成可启动配置。

仅当新来源在维持本问题定义的情况下成立，才建议补齐并提交一份新协议审批包。若只能改变客户数或补造业务字段，应先决定是否另立问题；本包不推荐直接突破这些边界。

正式101—110、原outer-test、CPU资格和108项不自动解锁。数据准备或未来开发候选均不替换METHOD_FINAL；所有旧STOP、失败、六对比源码/检查点和监控PAUSED保持，不提交推送。
