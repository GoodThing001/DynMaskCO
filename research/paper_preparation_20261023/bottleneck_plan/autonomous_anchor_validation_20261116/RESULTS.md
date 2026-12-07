# 固定经济ALNS锚点验证结果

状态 **COMPLETE**；判定 **STOP_ANCHOR_CONFIRMATION**。
登记至关账15832.627/18000秒；未用2167.372秒。

## 固定锚点开发对照

COMPLETE；RUN_CONFIRMATION；完成66/66；计账PASS。

阶段墙钟：4150.307797199996秒。

| 比较 | 几何等权均差U | 改善几何 | 最差U | 描述95%区间U |
|---|---:|---:|---:|---|
| STANDARD−ALNS | +56.436216 | 9/11 | -81.356647 | [+7.828267, +112.814797] |

逐种子宏均差：
- 22200：STANDARD−ALNS +75.205998 U
- 22201：STANDARD−ALNS +75.794852 U
- 22202：STANDARD−ALNS +18.307798 U

门槛：
```json
{
  "mean_ge25": true,
  "improved_ge8_of11": true,
  "each_seed_positive": true
}
```

组件顺序贡献（不等同消融效应）：

| 臂 | 组件 | 记录数 | 零请求 | 平均请求 | 平均直接收益U |
|---|---|---:|---:|---:|---:|
| STANDARD | long | 66 | 0 | 5112.5 | 7.247245 |
| STANDARD | native | 66 | 24 | 173.7 | 46.313985 |
| STANDARD | rr | 66 | 36 | 1999.9 | 0.416009 |
| STANDARD | swap | 66 | 47 | 1230.3 | 0.942643 |

## 固定锚点独立几何确认

COMPLETE；STOP_ANCHOR_CONFIRMATION；完成54/54；计账PASS。

阶段墙钟：3377.9790957000005秒。

| 比较 | 几何等权均差U | 改善几何 | 最差U | 描述95%区间U |
|---|---:|---:|---:|---|
| STANDARD−ALNS | +60.529508 | 7/9 | -74.134425 | [+5.088334, +117.449575] |

逐种子宏均差：
- 22300：STANDARD−ALNS +122.631613 U
- 22301：STANDARD−ALNS -0.288099 U
- 22302：STANDARD−ALNS +59.245011 U

门槛：
```json
{
  "mean_ge25": true,
  "improved_ge7_of9": true,
  "each_seed_positive": false,
  "interval_lower_positive": true
}
```

组件顺序贡献（不等同消融效应）：

| 臂 | 组件 | 记录数 | 零请求 | 平均请求 | 平均直接收益U |
|---|---|---:|---:|---:|---:|
| STANDARD | long | 54 | 2 | 4529.7 | 10.061411 |
| STANDARD | native | 54 | 21 | 54.7 | 31.216007 |
| STANDARD | rr | 54 | 29 | 2603.1 | 5.455028 |
| STANDARD | swap | 54 | 41 | 905.7 | 0.000000 |

## 费用与适用范围

已完整计账阶段请求合计228109854次（含缓存访问）；全作业计账完整性COMPLETE。
```json
{
  "prep_strict": 2000,
  "core_strict": 227745257,
  "post_closing_strict": 117656,
  "independent": 244941,
  "forward_attempts": 0
}
```

0训练、0权重加载、0前向。两阶段均为STANDARD与同期ALNS配对，先几何内平均种子再几何等权。未运行阶段为NOT_RUN。
STANDARD固定为FULL+RESET_BOTH+SPLIT，不含RR预留或重热。未选择或晋级失败候选；无学习骨干调用，不归因于MASKCO学习贡献；无同期LATE，不推断超过LATE。保留几何确认独立于本轮开发；正式outer-test关闭，METHOD_FINAL与论文就绪均为false。
本报告费用仅为固定锚点验证周期；五小时总费用见主目录GOAL_RESULTS.md。三个周期使用统一绝对截止，不重置预算；全部原始失败和历史STOP保留。

逐几何和稳定性诊断见[FINAL_DIAGNOSIS.md](FINAL_DIAGNOSIS.md)。
