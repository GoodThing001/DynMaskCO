# 三来源开发实例的 60 秒配对比较

27 个百客实例来自已用于原 order-bank 评估的固定名单。输入采用原档案投影与原始客户编号，沿用 `main_Product1`、最低品质 0.8 和名义价值。所有客户必须服务，容量、回仓和时窗仍由规范严格评价器约束。 [白名单](../data/exposed_external.py) · [既有归档复核](../round07/external_archive01/summary.json)

| 来源 | 实例数 | 母几何数 |
| --- | ---: | ---: |
| 丹麦 PDPCDPG-D100 | 5 | 5 |
| XTW-p100 | 10 | 10 |
| GH-p100 | 12 | 5 |

旧 224 参数模型使用原 R/RC 两种几何及十个荷比开发日的真实训练标签。根据模型清单与实际训练上下文重核几何身份，并对源输入投影后的点坐标逐项比较。27 个评估实例中，登记的母几何身份或原值投影点集均没有训练重合。该名单已用于既有计算开发证据。 [模型登记](../candidate01/full_development01/manifest.json) · [几何核对](geometry_scope01.json)

| 方法 | ALNS 上限 | 60 秒预算内的精修 |
| --- | ---: | --- |
| `alns60` | 60 秒 | — |
| `old_neural` | 45 秒 | 每批距离优先 8 个，旧神经排序补足 16 个 |
| `guard_neural` | 45 秒 | 同一距离份额，有改善证书用下界排序，否则用旧神经排序 |
| `guard_random` | 45 秒 | 同一距离份额，有改善证书用下界排序，否则随机 |
| `bound_only` | 45 秒 | 同一距离份额，余位始终用局部经济下界排序 |

每个区组以同一原始有序最近邻解启动，逐项对比既有准入账本，并独立复算初值。五臂复用固定 ALNS JIT 插入内核、原作者搜索循环、0.995 冷却系数和 10 客户移除量。两神经臂使用同一 `candidate01/full_development01/model.npz`。所有实例使用种子 72342，一例一逻辑核，CPU5 和 CPU7 交替，区组内顺序由原档案编号和种子生成。模型、JIT 预热和一次性输入构造计入单列准备时间。带钟初解核验、ALNS、交接复核、候选生成、证书计算、前向与完整精确 Split 候选独立评价均在全局钟内。超出相应截止时间才完成核验的候选不接纳。

135 个端点按实例计算预定配对差，并报告交接值差、精修增益差和实际交接路线相同的比例。两种认证策略分别与纯 ALNS 和始终下界排序比较，同时比较神经与随机回退；旧神经也与纯 ALNS 及始终下界排序比较。先在同一实例内平均种子，再在母几何内平均实例，在来源内平均母几何，再对三个来源等权平均。GH 同母几何变体共享一个组。各精修臂独立执行物理时长 ALNS 前缀，因此配对终值差包含交接差。

功能预检使用 `dk_data100_a`、CPU5 和 2 秒总钟，精修臂的 ALNS 上限为 1 秒。五臂的 132 条轨迹与终点记录通过独立复算，最大净效益差为 0 U。 [五臂功能预检](external_smoke_audit02.json)

```powershell
python -B -X utf8 research/maskco_v2_20261203/round19/external_staged.py --smoke --output research/maskco_v2_20261203/round19/external_smoke02
python -B -X utf8 research/maskco_v2_20261203/round19/audit_external_staged.py --smoke --input research/maskco_v2_20261203/round19/external_smoke02 --output research/maskco_v2_20261203/round19/external_smoke_audit02.json
python -B -X utf8 research/maskco_v2_20261203/round19/external_staged.py --batch --output research/maskco_v2_20261203/round19/external_staged_online01
python -B -X utf8 research/maskco_v2_20261203/round19/audit_external_staged.py --input research/maskco_v2_20261203/round19/external_staged_online01 --output research/maskco_v2_20261203/round19/external_staged_audit01.json
```
