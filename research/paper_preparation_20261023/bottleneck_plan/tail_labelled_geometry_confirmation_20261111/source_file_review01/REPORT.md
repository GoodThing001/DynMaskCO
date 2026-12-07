# XTW 与 SVRPBench 原件核查

2026-11-11。`TAIL_LABELLED` 保持原实现锁定。**原冻结数据准入仍为 `DATA_ADMISSION_NOT_MET`；实验 `NOT_STARTED`。** 本轮取得官方原件并读取字段和坐标，只进行了来源、单位及空间身份分析。

[核查结果 JSON](original_file_findings.json) · [80条100客户记录](svrp_100_geometry_records.csv) · [最小协议修订建议](PROTOCOL_REVISION_PROPOSAL.md) · [累计活动账](activity_close.json)

## XTW 原文件及生成定义

已取得官方15页生成说明、`XTW-n101` 原文件、全集清单与研究使用条款。[生成说明原件](originals/xtw_generation.pdf) · [原始实例](originals/XTW-n101.vrp) · [获取记录](acquisition.json)

`XTW-n101` 的101个节点包含1仓库和100客户，容量634、总需求5147、仓库窗口[0,3498]，客户服务时长18—170个源时间单位。生成说明表7给出父实例 `X-n101-k25`；坐标和需求继承父实例，容量重新按窗口与服务配置生成。坐标、时间和需求属于数值基准定义，没有kg/km/min的实测标定。作者明确保持原坐标尺度，旅行距离与时间采用逐边取整的 `EUC_2D`。这些定义不能直接写成20吨、1440分钟和冻结的精确欧氏距离。[官方说明第3节及表7](https://galgos.inf.puc-rio.br/cvrplib/uploads/files/vrptw_challenge/instances.pdf)

本地按完整说明列举100个XTW实例规模：恰为100客户的只有1个；100—199客户范围有22个候选。后者只是公开清单中的规模计数，本轮未下载其余21个原实例，未给它们登记独立性或可行性PASS。扩大搜索种子或给n101构造更多时间窗，仍只有一个源空间几何。

官方条款允许研究使用，数据再分发可能另受说明约束；本轮不把“没有CC标签”当作没有研究许可。[使用条款](https://galgos.inf.puc-rio.br/cvrplib/en/register/terms)

## SVRPBench 实际发布内容

论文明确指向作者机构 `MBZUAI/svrp-bench`。该库公开、无需登录，MIT，固定版本为 `4a79ade38f663edaefa62e34e7c2ea330a2e15da`。本轮下载其495447字节Parquet并读取全部560行；没有把另一受限库的访问门槛推广成整个SVRPBench无法获取。[论文原件](originals/svrp_paper.pdf) · [固定版本元数据](originals/svrp_hf_metadata.json) · [公开原文件](originals/svrp_original.parquet) · [官方目录](https://huggingface.co/datasets/MBZUAI/svrp-bench/tree/main/data)

这个Parquet实际只有8列：`subset_name`、`file_name`、`instance_id`、`locations`、`demands`、`num_vehicles`、`vehicle_capacities`、`appear_times`。全部560行都没有 `time_windows`、`time_matrix` 或服务时长字段。含有20条声明为100客户TW的记录，并不意味着原窗口和旅行时间在这个发布文件内。这里是具体版本的发布缺口，不断言作者所有数据都没有这些字段。

作者另一原库 `Yahias21/vrp_benchmark` 固定元数据版本为 `f6f3af4c42feb648d325dfd07418f85c3b83c6a3`，公开目录列出 `real_twcvrp/twvrp_100_single_depot.npz`，访问状态为 `gated=auto`。未接受共享账户信息的访问条件，NPZ内容仍为UNKNOWN。[该库元数据](originals/svrp_hf_yahia_metadata.json) · [作者原库](https://huggingface.co/datasets/Yahias21/vrp_benchmark)

公开生成源码另提供了可核对的定义，而非只有数据卡：

- `common.py` 从0—100的整数范围抽需求；源码没有把它们定义为kg。20吨不能由这个区间自动推出。
- `city.py` 在1000×1000的数值平面上建立聚类并采样坐标，距离被截为整数。没有km标定；它是受城市布局启发的合成坐标，不是这些城市的原地址记录。
- `time_windows_generator.py` 实际以一天1440分钟构造窗口，`travel_time_generator.py` 按距离/速度加随机交通延迟构造旅行时间。时间单位有分钟依据；空间和质量单位仍不能因此补齐。
- `real_twcvrp.py` 将窗口和旅行时间写入NPZ，但没有服务时长字段；同一地图复用5次。源码默认静态到达可为0，不能把交通抽样平均化后称为同一冻结静态实例。

[原生成链文件](originals/svrp_common.py) · [地图定义](originals/svrp_city.py) · [窗口定义](originals/svrp_time_windows_generator.py) · [TW文件保存路径](originals/svrp_real_twcvrp.py) · [MIT原件](originals/svrp_LICENSE)

另有直接影响客户身份的问题：10条单仓100客户TW记录中，5条在声明客户位置上含零需求，属于同一套坐标的5次记录；其第0条记录有3个零需求客户。作者通用运行器用 `demands==0` 识别仓库。因此不能只用这个条件解析客户，也不能删除这些客户再宣称仍是100客户原任务。本轮仅登记差异，不修作者代码或数据。

## 空间核对

以原冻结manifest给出的四族代表文件 `c101/c201/r101/rc101` 为参照，只读取客户坐标。采用精确有理数计算客户间平方距离的排序序列，再除以最大平方距离。该序列对平移、旋转、镜像、统一缩放和客户编号变化不变；序列不同可以排除这些几何复用。序列相同本身不足以证明几何完全相同。[实际核查程序](inspect_originals.py)

XTW-n101与四个旧族的序列均不同。SVRPBench中80条声明100客户的记录得到64套不同客户坐标，64组的归一化距离序列也不同，均不等同旧四族或XTW-n101。

真正相关的单仓TW子集是10行、**2套客户坐标，每套重复5次**。多仓TW的另10行也是2套坐标。60条其余100客户记录属于CVRP，缺失硬窗和服务字段，不能因它们提供60个不同空间就一并准入。

上述证明排除了所核对原件与旧四族的相似复制，未证明64组是来自64个相互独立的采样过程。没有模型或求解分数被查看；没有据收益选择子集。完整历史预训练曝光也未在本轮重建，不能把坐标不同写成所有训练来源均已隔离。

## 当前结论

XTW已有可用研究许可、完整VRPTW字段和一个符合客户数的新空间，但原物理解释及独立空间数量不满足原确认目标。SVRPBench取得了实际公开数据，但仍缺本任务需要的窗口、服务和物理定义；受限NPZ尚未取得。两者均不能直接通过冻结准入。

建议优先评估XTW派生数值任务的协议修订，保留100客户和20吨目标的数值定义，并公开承认新增映射。它最多先支持单新几何的迁移案例；不能冒称已经完成多几何确认。[建议及取舍](PROTOCOL_REVISION_PROPOSAL.md)

## 状态与资源

本轮没有生成变换后的实例、加载权重、执行前向、评价路线、连接5090/3080或启动实验。原TAIL_LABELLED开发候选与全部历史判定保持。

未来服务器优先5090；用户已允许其无法运行时改用3080。首次启动前锁定一台机器，全部配对臂使用该机相同CPU线程、后端和共享GPU条件，记录实际负载，保持60秒。不得用旧5090结果与新3080结果拼配对，也不因换机器增加单元或延长时间。两机当前资源资格都未核验。
