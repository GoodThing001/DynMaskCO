# 200 与 500 客户的分阶段开发比较

检验强 ALNS 先得到的解能否在剩余墙钟内经稀疏邻域与精确经济 Split 进一步改善，并用相同的稀疏邻域核对学习排序的额外贡献。样本为 P10 已使用的 XTW 三个母实例 `xtw_n716_p100`、`xtw_n819_p100`、`xtw_n979_p100` 的 200 与 500 客户首重复投影。六个区组各采用原 P10 文件的有序初始路线、独立复算的初值和种子 72319。两个规模共享三个母实例。

| 方法 | ALNS 阶段上限 | 后续阶段 |
| --- | ---: | --- |
| `alns60` | 60 秒 | — |
| `sparse_distance_random` | 45 秒 | 稀疏距离/随机顺序，精确 Split |
| `sparse_hybrid` | 45 秒 | 相同稀疏邻域，由两份冻结模型与距离/随机控制联合排序，精确 Split |

三个方法共用已通过数值检查的 `ALNS_JIT_V2_SIZED` 插入内核与 N 感知适配，冷却系数 0.995、每轮移除 10 个客户。精修沿用 round04 的已审计状态策略与 round09 的每客户 16 个混合目标。两份模型为 `round02/neural_pairwise01/local/fold0_learned.npz` 和 `fold1_learned.npz`。每区组的执行顺序由原 P10 区组编号和种子共同确定。CPU5/7 各三个区组，同一区组在同一逻辑核串行。

JIT 编译和模型加载在模型就绪钟前完成，单列实际耗时。首次带时钟初解复算、ALNS、交接终点核验、稀疏候选预计算、模型前向、精确打分及其独立可行性核验均在全局截止时间内。候选审计结束超出截止的结果不接纳。先独立复算 ALNS 交接解，再在同一绝对截止时间前运行精修。完成后用新构造的严格任务复算交接和终点，记录接受轨迹、精修开销和每区组共同起点。对比终值使用逐区组配对差与按 N 的三母实例均值，分母保留三母实例。

功能检查取 `xtw_n716_p100` 的 500 客户投影，CPU7，ALNS 上限 1 秒与 2 秒总钟；纯 ALNS 使用 2 秒。该结果用于核对实际接口、初始化和时钟。

```powershell
python -B -X utf8 research/maskco_v2_20261203/round14/staged_size.py --smoke --output research/maskco_v2_20261203/round14/staged_size_smoke01
python -B -X utf8 research/maskco_v2_20261203/round14/staged_size.py --output research/maskco_v2_20261203/round14/staged_size_online01
```
