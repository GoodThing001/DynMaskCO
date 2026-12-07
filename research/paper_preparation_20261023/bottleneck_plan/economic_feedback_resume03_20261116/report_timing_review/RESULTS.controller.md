# 经济改进归档与状态反馈实验结果

执行状态 **NOT_COMPLETE**；判定 **NOT_COMPLETE**。登记至关账1611.478/18880秒。

## A：同快照、同候选、固定迭代

NOT_COMPLETE

## B：同60秒开发

NOT_RUN

## C：独立几何确认

NOT_RUN

## 费用与交付状态

A的22共同前缀/候选与66分叉按不同票据记账；B/C为完整在线求解。不同工作类型不相加为独立样本量。0训练、0权重加载、0前向。

阶段经过秒数：`{"A": 1358.7629756000024}`。

完整阶段账本中的请求费用（包含缓存访问，不等同于底层计算次数）：
```json
{
  "prep_strict": 1100,
  "core_strict": 37325347,
  "post_closing_strict": 25041,
  "independent": 49697,
  "forward_attempts": 0
}
```

未完整回收阶段费用为UNKNOWN；未运行阶段为NOT_RUN，不填作零收益。达到业务门槛才开启下一阶段；METHOD_FINAL与论文就绪均为false。

## 解释范围

两个best分别表示ALNS内部状态与最终经济档案。固定候选分叉改变内部反馈，在线比较则衡量含候选生成、审计和缓存处理的完整策略。同一随机起点不保证分叉后逐步随机调用一致。
A固定迭代不替代同时间结果；开发几何与保留几何分开。冻结面板数量没有检出25 U效应的预定功效保证，bootstrap区间为描述性区间。

机制与来源见[文献核查](../economic_feedback_20261116/LITERATURE_REVIEW.md)、[设计与精度审阅](../economic_feedback_20261116/DESIGN_PRECISION_REVIEW.md)及[执行方案](执行方案.md)。
