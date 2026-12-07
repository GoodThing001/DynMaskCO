== A. C1 基线行 ==
C1 基线（身份合格 gate `a1_c1rr2_reveal_40`）：**p_c=0 = 1703.7**，**主档 = 631.4**。

== B. 主表行（按 p_c=0 降序；直接粘贴到 README §2 表体）==
| 1 | rule: value/energy λ=2 | 1403.3 | 180.6 |
| 2 | rule: myopic | 1305.2 | 30.5 |
| 3 | OR-Tools-RH accept | 1300.7 | 20.9 |
| 4 | SGBS accept | 1266.5 | -52.8 |
| 5 | RouteFinder accept | 1266.2 | -26.1 |
| 6 | MVMoE accept | 1257.7 | -38.6 |
| 7 | POMO accept | 1238.8 | -68.1 |
| 8 | AttentionModel accept | 1236.2 | -72.9 |
| 9 | RRNCO-Ordering accept | 1235.4 | -73.2 |
| 10 | CO-enriched-ML accept（纯学习排序） | 1234.5 | -74.3 |
| 11 | CO-enriched-ML accept（+官方 PC-HGS） | 1230.5 | -80.5 |
| 12 | Sym-NCO accept | 1229.3 | -76.1 |
| 13 | Omni-VRP accept | 1226.9 | -85.7 |
| 14 | MAPT accept | 1215.4 | -102.2 |
| 15 | Learn-Improvement-Heuristics accept | 1215.0 | -335.1 |
| 16 | DeepACO accept | 1213.6 | -100.0 |
| 17 | CaDA accept | 1157.0 | -190.3 |
| 18 | PyVRP-RH accept | 909.2 | -569.8 |
| 19 | rule: value/energy λ=3（0 接单，判负留档） | 0.0 | -1943.1 |

== C. 派生量（脚本算，写进 §2 读点）==
学习型外部方法条数：14 ；经典求解器：2 ；规则臂：3
§2 读点里「N 个外部方法」= 学习型 14 + 经典 2 = **16**（排除 3 个规则臂）
最好**学习型**外部（p_c=0）：sgbs = 1266.5
最好外部（含经典求解器，p_c=0）：ortools = 1300.7
最好规则（p_c=0）：valuee20 = 1403.3
Ours（MaskCO A3 pretrained，p_c=0）= 1577.9
  Ours − 最好**学习型**外部 = +311.4   ← §2 读点用的就是这个口径
  Ours − 最好外部（含 classic）= +277.3
  Ours − 最好规则 = +174.6
  Ours − **该 gate 内** cond_hist = -116.7 [-138.6, -96.0]   ← §2 读点 2 的口径
  Ours − **C1 基线**（a1_c1rr2_reveal_40，另一种口径，勿与上一条混用）= -125.8

== D. 必须人工判断/核对的项 ==
1) §2 读点里的「N 个外部方法」= 16（学习型 14 + 经典 2；**排除 3 个规则臂**）
2) 「最好的学习型外部方法」= sgbs（1266.5）—— 探针值不能当结论，必须用本表正式臂
   注意：若把经典求解器也算进去，「最好外部」会变成 ortools（1300.7）—— README 用的是**学习型**口径，勿混。
3) Ours 行来源 gate 见 dataset.main_model 的 config.model_bin；若主模型侧出现新臂，先看总表 §0 顶部告警表
4) CO-enriched / MAPT 进表后，上面 B 表会多出行、C 的条数会变 —— 重跑本脚本即可
