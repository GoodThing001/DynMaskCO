# 数据来源

| 数据集 | 直接原件来源 | 关联论文或发布 | 本项目实际选取 |
|---|---|---|---|
| VRPTWQ-Solomon（训练来源） | [Hülagü 作者仓库](https://github.com/SelinHulagu/vrptwq-solomon-instances)，`vrptwq_instances.zip` | Hülagü、Ciancio、Dabia、Dullaert，[Transportation Science 60(5):675–695，2026](https://pubsonline.informs.org/doi/10.1287/trsc.2025.0262)；底座为 Solomon，[Operations Research，1987](https://doi.org/10.1287/opre.35.2.254) | 作者原始 56 例 × 100 客；本任务可行 47 例 / 4 几何。当前固定 f0_r0 实际训练 38 例（R 23 + RC 15）/ 2 几何。 |
| PDPCDPG-D100（丹麦配送投影） | Nisyrios，[Mendeley Data V2，2026-07-14](https://data.mendeley.com/datasets/93w8ynrk59/2)，DOI 10.17632/93w8ynrk59.2 | 底座：Wen、Larsen、Clausen、Cordeau、Laporte，[JORS 60(12):1708–1718，2009](https://orbit.dtu.dk/en/publications/vehicle-routing-with-cross-docking-2/)；[DTU 数据归档 V1，2020](https://doi.org/10.11583/DTU.11786763.v1) | Data200_a–e 五个 200 请求母实例；每例取与前批不重复的 100 个配送请求，5 例 / 5 几何。 |
| XTW-p100 | [CVRPLIB 原件](https://galgos.inf.puc-rio.br/cvrplib/en/vrptw/instances)，2026-11-02 发布 | Uchoa、Malheiros、Queiroga、Martinelli、Subramanian，[XTW 技术说明，2026-10-31](https://galgos.inf.puc-rio.br/cvrplib/uploads/files/vrptw_challenge/instances.pdf)；X 底座为 Uchoa et al.，[EJOR 257(3):845–858，2017](https://doi.org/10.1016/j.ejor.2016.08.012) | n351–n429 固定连续十例；原仓库 + 前 100 客，10 例 / 10 几何。 |
| GH800-p100 | Gehring–Homberger 作者基准，[SINTEF TOP 800 客原件](https://www.sintef.no/projectweb/top/vrptw/800-customers/) | Homberger & Gehring，[INFOR 37(3):297–318，1999](https://doi.org/10.1080/03155986.1999.11732386)；[EJOR 162(1):220–238，2005](https://doi.org/10.1016/j.ejor.2004.01.027) | C1/C2/R1/R2/RC1/RC2 各前两例，原仓库 + 前 100 客；12 例 / 5 个投影几何。 |

主验证为 27 例 × 3 种子 × 13 法，共 1,053 终点。XTW 已完成的低重叠补充将 n359、n384、n420 换为 n439、n459、n480，复用其余七例，新增 117 终点。

作者数据版本与底座年代分别标注：XTW 是 2026 年发布，X 是 2017 年底座；丹麦直接原件是 Mendeley 2026 V2，Wen 2009 是业务数据与模型底座；GH 引用年份为 1999 / 2005。VRPTWQ DOI 中的 2025 不代表论文发表年份。

PDPCDPG V2 关联 Nisyrios & Gkiotsalitis 的 *The dynamic pickup and delivery problem for perishable goods with crossdock and time-windows using an event-based rolling-horizon approach*。数据发布页未提供可核实的期刊卷期，正文以 Mendeley Data V2 标注直接来源。

本项目采用统一冷链目标及单位映射。原件出处、映射与实际使用数量由作者来源、`来源输入对照.md`、`reserved_validation/RESULTS.md`、`heldout_sources.json` 和固定 f0_r0 `training_plan.json` 对照；详细字段见同目录 `dataset_sources.json`。
