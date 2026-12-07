# 大规模精修的共同交接比较

以 round14 两阶段距离/随机臂在 45 秒阶段截止前选中的最后一条严格可行解作为唯一交接解。六个区组覆盖已使用的 XTW-716、XTW-819、XTW-979 母实例与 200、500 客户投影。三种后段策略共用同一个交接解、原始客户编号、种子 72319、原区组逻辑核和剩余时长。CPU5/7 分别串行运行三组，区组内顺序由种子 72339 加登记序号生成。

| 策略 | 每批精确候选优先级 |
| --- | --- |
| `distance_random` | 8 个距离优先，余位随机 |
| `old_neural` | 8 个距离优先，余位由两份既有权重的神经集合排序 |
| `local_bound` | 8 个距离优先，余位由受影响路线块的合法经济分割下界排序 |

三者使用 round09 的同一稀疏目标生成器，每客户最多 16 个静态目标，包含 8 个空间、4 个时窗起点、4 个随机目标。所有方案使用相同经济 Split、去重与独立严格审计。经济下界用于排序，实际接纳由全局精确 Split 的 U 决定。

从原候选区组记录读取 `phase_one.global_elapsed_s`，计作冻结前缀的实际计算时间。每次精修承担该同一前缀用时，剩余实际墙钟为 60 秒减去该值。JIT 预热与模型载入单列，首次候选表生成、交接解的严格复核、预测或下界计算、候选精确 Split 与候选审计均计入剩余时长。截止后完成审核的候选不接纳。每区组三种策略的净效益差按母实例、按规模报告，并记录有效候选数、特征/预测/下界成本及相对共同交接值的精修收益。

功能检查使用 CPU7 的 500 客户 XTW-716 区组，每个策略获 2 秒实际精修。正式开发比较完成后，以原档案及新构造的任务独立复算各共同交接解、全部接纳事件和终点。六个区组共用三个已使用的母实例，每个母实例仅一个随机种子。

```powershell
python -B -X utf8 research/maskco_v2_20261203/round17/common_size.py --smoke --output research/maskco_v2_20261203/round17/common_size_smoke01
python -B -X utf8 research/maskco_v2_20261203/round17/common_size.py --output research/maskco_v2_20261203/round17/common_size_online01
python -B -X utf8 research/maskco_v2_20261203/round17/audit_common_size.py --input research/maskco_v2_20261203/round17/common_size_online01 --output research/maskco_v2_20261203/round17/common_size_audit01.json
```
