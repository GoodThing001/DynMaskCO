# 数据与接口规格

## 固定范围与原件

主索引为上一轮的`archive_identifiability_review_DRAFT/same_source_evidence.csv`，相对本目录为`../post_route_pool_research_20261026/archive_identifiability_review_DRAFT/same_source_evidence.csv`。复用已有source_group及原文件引用，不重新分组或运行原归档脚本。

|字段/原件|本方案用途|
|---|---|
|relation=B02_OBSERVED_BRANCH|唯一主数据关系；旧16与池见证关系排除|
|case∈r101/r201/rc101/rc201，fold=0，role=train|四个原实例；R/RC两个历史可见几何|
|regime=wall60，arm=U，search_seed∈1006/1007|只取原均匀移除链；SR/ER不参与训练或选择模型|
|weight_identity=f0_r0:seed2000:step1440，condition=main_Product1/.8/value1|固定既有B身份，不打开检查点|
|source_group、source_record|沿用严格同源关联；从原cell的指定history记录读取source_routes|
|selection_record、removed|原已访问的十客户集合，与指定selection记录直接核对|
|completion_status=COMPLETE_RECORD|需有完整原候选；未完成和selection-only记录保留排除清单|
|attempt_within_budget=True、completion_counter_qualified=True|原完成资格；迟到和资格缺失不计主要评估|
|candidate_record|只读取原结果/标签及完整路线签名用于排重；不输入预测器|
|source_detail_record|指向post_ER的原完整ΔU与三费用gain；不重算路线|

固定同源定义继承原补证的完整有向路线、车辆顺序、条件、权重和源金额。source_group仅作为分组索引。两个种子中完全相同的源组可合并已访问集合，不同源组不能借用彼此候选；种子不是独立实例。

fixed32前缀、SR/ER候选、r02池端点、p07端点、旧16动作/repair轨迹均不进入模型数据。它们只支持研究动机和局限，不能扩充样本。

## 输入：四个事前可见拓扑量

模型唯一输入为`FeatureInput(source_routes, removed)`。令m=10，k_r为原路线r中将被移除的客户数：

|顺序|名称|固定定义|
|---|---|---|
|1|touched_route_fraction|Σ_r 1[k_r>0]/m|
|2|removed_route_HHI|Σ_r k_r²/m²|
|3|emptied_route_fraction|Σ_r 1[k_r=len(source_route_r)]/m|
|4|removed_adjacent_pair_fraction|源路线中两个端点都属于removed的相邻有向客户边数/(m−1)|

不执行移除或插入，不构造候选路线，不调用容量/时窗/品质评价器。纯token接口用小数组检查定义；未来真实数据适配另须核对原100客户精确覆盖与m=10，不能将token测试冒充真实预检。

客户ID只用于判断集合归属与源相邻关系，不作为数值、embedding或可记忆类别。特征在一致重命名客户后不变。case、几何ID、seed、source_group、源/候选文件名、时间、访问序号、组大小、arm及任意记录ID均不输入模型。源U虽在决策前可见，本固定配方也不使用它。

候选路线、候选金额、接受与审计标志、完成时间、原分支访问顺序和后续轨迹均禁止进入特征。接口拒绝额外键，而不是把这些字段作为隐藏上下文保留。

## 标签与追溯信息分开

每条标签保持原值：

- y=原完整candidate_U−原同源source_U，优先读取post_ER的delta_U。
- g_q、g_d、g_c为原quality_gain_U、distance_gain_U、refrigeration_gain_U，正数表示损失减少。
- 应有y=g_q+g_d+g_c，金额容差1e−7U；这是归档字段一致性判断，不是重新评分。
- 保留原source/candidate绝对U、品质损失、距离费、制冷费与车辆数，供最终分解。

原candidate_independently_audited和同迭代audited_offer分开保存，不将wall60未接受候选升级审计。主要离线标签允许原严格评价完整记录，必须披露各审计层级覆盖。审计层级不用于特征，也不根据“已接受/独立审计”筛出正标签。标签或金额缺失不填0；身份、同源、金额或重复标签存在无法解释的冲突时，本次数值申请应NOT_READY并停止，不挑一个有利版本。

## 候选集合与重复

A_g是源组g中合格、已访问的U候选，按removed集合去除完全重复分支。相同(source_group, removed集合)必须有相同的完整结果及金额（忽略车辆列表次序作业务路线签名，金额容差1e−7U），否则停止。重复观测合并保留全部原引用，不选最早、最晚、最高U或已接受版本。

不同removed若返回相同完整解，仍保留为两个不同输入。不能按终点去重来人为放大罕见好解的选择概率；其相关性通过源组等权及留出排重处理。每组少于4个不同removed则不在主要面板；排除依据仅是输入支持量，不依据标签差异。全零差、全负或平局组都保留，不能只留有改善的组。

## 四个留出与整组隔离

固定四次leave-one-case-out：每次三个原实例训练，一个实例评估；原项目fold0/train角色不变。不得随机拆CSV行。source_group及其所有种子、重复分支只在同一侧。

额外保守排重：完整有向路线的集合签名仅用于隔离，不作为特征。若训练源组的源路线签名与留出源路线签名重合，或任何训练候选终点签名与留出候选终点签名重合，排除该整个训练源组；评估侧不删有利或不利记录。签名直接用原tuple比较，不新增哈希。跨实例即使物理时窗不同，也按相同路线图案保守隔离。该处理可能大幅缩小训练支持，规模未知，不能因不足而放宽。

均值、标准差、目标尺度只能由排重后的三个训练实例计算。原case仅用于划分和报告；四个排序器及各自标准化参数不能互换，更不自动增加全数据重拟合。
