# 归档移除候选排序：a02

状态：**NOT_READY**。

拟合启动/完成：0/0，原上限8次。

数值工作墙钟：0.001758秒。

## 数据准入

合格观测0条；同mask去重后0候选；源组0，至少4候选的组0。

|留出实例|有效评估源组|隔离后各训练实例源组|支持量|
|---|---:|---|---|
|r101|19|{'r201': 20, 'rc101': 20, 'rc201': 20}|FAIL|

原身份、金额及重复标签检查：PASS；金额容差1e−7U。

数据支持未达到锁定门槛，未拟合、未计算排序收益；主要指标为空，不作配方效果判定。


## 证据范围与成本

仅四个历史可见fold0/train实例的已访问U/wall60候选。停止式访问、候选数不等和去重后的选择偏差保留。
随机基线是已访问不同removed的均匀期望；a(y)只表示回顾性改善机会，不是在线收益。
来源、去重、隔离及原审计层级见admission.json、group_coverage.csv、admitted_candidates.jsonl和source_provenance.json。
未重新评分或独立复算路线，原严格与独立offer身份分开保留。
运行资源见resource_record.json/resource_observation.json；阶段、实际调用数见result.json和progress.jsonl。
METHOD_FINAL、12终点、16/5/4/4、旧STOP保持；正式测试关闭、监控PAUSED。
