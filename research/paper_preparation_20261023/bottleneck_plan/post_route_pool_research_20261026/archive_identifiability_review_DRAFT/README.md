# 归档同源机制补证

**ARCHIVAL_MECHANISM_SIGNAL：原归档能够区分固定B重建器下，不同已访问移除集合的完整经济结果；尚不能识别新的修复序列效果或新策略的同时间收益。**

## 交付

|文件|用途|
|---|---|
|[same_source_evidence.csv](D:/PyCharm_/MASKCO-Main/research/paper_preparation_20261023/bottleneck_plan/post_route_pool_research_20261026/archive_identifiability_review_DRAFT/same_source_evidence.csv)|46,677条关联行，含b02原分支、旧16首次动作对接和池见证路线出处；缺失为空|
|[identifiability.md](D:/PyCharm_/MASKCO-Main/research/paper_preparation_20261023/bottleneck_plan/post_route_pool_research_20261026/archive_identifiability_review_DRAFT/identifiability.md)|严格同源定义、具体见证、三费用、修复反事实与域外见证边界|
|[source_gaps.md](D:/PyCharm_/MASKCO-Main/research/paper_preparation_20261023/bottleneck_plan/post_route_pool_research_20261026/archive_identifiability_review_DRAFT/source_gaps.md)|原归档未提供或本次未推算的字段与反事实|
|[decision.md](D:/PyCharm_/MASKCO-Main/research/paper_preparation_20261023/bottleneck_plan/post_route_pool_research_20261026/archive_identifiability_review_DRAFT/decision.md)|一次性决定及停止边界|
|[association_facts.json](D:/PyCharm_/MASKCO-Main/research/paper_preparation_20261023/bottleneck_plan/post_route_pool_research_20261026/archive_identifiability_review_DRAFT/association_facts.json)|文本处理计数、原文件清单、原记录ID及阶段成本|
|[cross_arm_initial_witnesses.json](D:/PyCharm_/MASKCO-Main/research/paper_preparation_20261023/bottleneck_plan/post_route_pool_research_20261026/archive_identifiability_review_DRAFT/cross_arm_initial_witnesses.json)|四例首源seed1006/iteration1的十二条已审计分支，三臂全部保留|

source_group=Sxxxxx只是本次文本关联的顺序号，不是新权重身份、哈希或评价真值。csv_evidence_id可直接定位CSV数据行（E000001位于第2行），每行另有原文件行号或JSON记录ID。CSV的source/candidate U和三费用来自原记录；POOL_WITNESS行的金额属于该条原路线而非完整解，由relation区分。

## 覆盖

仅fold0/train的r101/r201/rc101/rc201、冻结主条件。b02/r02/p07沿1006/1007；旧16上下文沿1000/1001、t10/t50。b02固定f0_r0/seed2000/final1440；旧16状态来自WM/dev09，关联的B排序明确使用原f0_r0缓存身份记录，不把dev09 H_priority混入。

本次只补同源关系：993个严格源组，606组具有多removed及不同完整结果，7组跨臂仍同源；旧16×B/R的32条实际完整轨迹可连接首次动作，但不是32个独立反事实。没有重算整体重复率、接受率、STOP或审计；fixed32相同前缀直接引用原证明，不重复计入。原阶段状态和审计层级参见identifiability.md的原件链接。

## 本轮实际文本处理成本

标准库脚本绑定本地CPU0、单线程，CUDA_VISIBLE_DEVICES为空、JAX_PLATFORMS=cpu；没有导入项目模块、评价器、JAX、Torch或第三方库。主关联读取/解析4.106069秒，关联（不含已计读取）122.814371秒，CSV导出2.857976秒，主脚本墙钟129.780451秒。阶段定义为程序内text I/O/JSON解析、关联及导出，不是模型推理或算法性能测量；主脚本外的人工阅读与交互时间没有统一端到端计时。

主脚本峰值工作集889.828MiB，低于2GiB；导出CSV约64.86MiB。最终输出及文档阶段成本见processing_completion.json；上限仍100MiB/1200秒，没有延长或重试主关联。复核程序只回读本次新事实文件及小量文本见证，没有重新运行旧summarize/replay/audit/prepare/transport。

新增权重读取、模型前向、拟合/训练、路线评价/审计、求解、repair回放、搜索、标签采集和远端连接均0。路线仅转为已存tuple/集合做相等或差集比较，没有生成新路线或排程。完整指令材料的阅读范围记录在association_facts.json processing.source_files；辅助源码仅文本读取。

## 原件与状态

历史文件、METHOD_FINAL、12终点、16/5/4/4、冻结对比方法及全部旧STOP不变。没有新增ACTIVE策略或数值预算，正式测试关闭、监控PAUSED，无提交推送。补证交付后停止，不自动进入实现、采集、训练、回放或搜索。
