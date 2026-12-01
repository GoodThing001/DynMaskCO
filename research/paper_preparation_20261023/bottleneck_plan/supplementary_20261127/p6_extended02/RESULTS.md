# P6 九情景冷链敏感性

九案例、九情景、三个搜索种子、三方法，共 729 个 60 秒端点完成独立复算；27 个区组共同初解一致，648 条基准路线情景复评完成，全部进程退出 0。

案例内平均三种子，来源内三案例等权，三来源等权。区间按来源分层重采样案例 10,000 次。

| 情景 | ORDER_SPLIT−ALNS_NATIVE ΔU [95% 区间] | ORDER_SPLIT_D−ALNS_NATIVE ΔU | ORDER_SPLIT−ORDER_SPLIT_D ΔU |
|---|---:|---:|---:|
| base | +12.218 [-53.199, +52.724] | -8.039 | +20.258 |
| slow_decay | +9.385 [-16.594, +29.915] | -63.794 | +73.179 |
| fast_decay | +14.918 [-2.080, +30.696] | +20.823 | -5.905 |
| quality_085 | +31.855 [+10.973, +50.366] | +35.179 | -3.324 |
| value_half | +5.861 [-7.382, +19.296] | -80.948 | +86.809 |
| value_double | -33.391 [-113.223, +30.996] | -63.143 | +29.752 |
| refrigeration_double | +9.805 [-11.738, +33.261] | +2.799 | +7.006 |
| distance_double | -42.102 [-191.854, +51.131] | -98.452 | +56.350 |
| ambient_303 | +12.466 [-9.351, +45.725] | +16.650 | -4.184 |

## 旧路线复评与重规划

| 情景 | 方法 | 旧路线可行 / 27 | 恢复可行数 | 有可行配对案例 / 9 | 条件重规划 ΔU |
|---|---|---:|---:|---:|---:|
| slow_decay | ORDER_SPLIT | 27 | 0 | 9 | +128.547 |
| slow_decay | ORDER_SPLIT_D | 27 | 0 | 9 | +62.911 |
| slow_decay | ALNS_NATIVE | 27 | 0 | 9 | +95.208 |
| fast_decay | ORDER_SPLIT | 18 | 9 | 6 | +20.741 |
| fast_decay | ORDER_SPLIT_D | 18 | 9 | 6 | +30.892 |
| fast_decay | ALNS_NATIVE | 18 | 9 | 6 | +43.310 |
| quality_085 | ORDER_SPLIT | 18 | 9 | 6 | -0.077 |
| quality_085 | ORDER_SPLIT_D | 18 | 9 | 6 | -4.601 |
| quality_085 | ALNS_NATIVE | 18 | 9 | 6 | -0.008 |
| value_half | ORDER_SPLIT | 27 | 0 | 9 | +94.007 |
| value_half | ORDER_SPLIT_D | 27 | 0 | 9 | +9.972 |
| value_half | ALNS_NATIVE | 27 | 0 | 9 | +50.626 |
| value_double | ORDER_SPLIT | 27 | 0 | 9 | +170.771 |
| value_double | ORDER_SPLIT_D | 27 | 0 | 9 | +196.245 |
| value_double | ALNS_NATIVE | 27 | 0 | 9 | +315.856 |
| refrigeration_double | ORDER_SPLIT | 27 | 0 | 9 | +2.945 |
| refrigeration_double | ORDER_SPLIT_D | 27 | 0 | 9 | +15.576 |
| refrigeration_double | ALNS_NATIVE | 27 | 0 | 9 | -5.362 |
| distance_double | ORDER_SPLIT | 27 | 0 | 9 | +92.313 |
| distance_double | ORDER_SPLIT_D | 27 | 0 | 9 | +42.132 |
| distance_double | ALNS_NATIVE | 27 | 0 | 9 | +70.096 |
| ambient_303 | ORDER_SPLIT | 27 | 0 | 9 | +11.685 |
| ambient_303 | ORDER_SPLIT_D | 27 | 0 | 9 | +35.781 |
| ambient_303 | ALNS_NATIVE | 27 | 0 | 9 | +5.481 |

条件收益在各案例可行旧路线种子内取均值，再按案例、来源等权；各方法分母可能不同。旧路线不可行时只计恢复可行，不填入收益。重规划为从共同初解独立求解，未以上一情景路线热启动。

## 证据范围

这是固定九案例的模型参数敏感性。情景沿用已登记的动力学、品质阈值、货值、运输成本、制冷系数与环境温度，未据结果选择参数。九个情景及三种比较均保留，区间为探索性描述，未作多重比较校正。温度与费用变化不等同于实际企业参数标定。逐案例、费用分解、全部比较区间和复评分母见 CSV。
