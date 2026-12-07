# 数据资格与独立几何

**DATA_ADMISSION_NOT_MET。新准入几何0；没有新train/development/confirmation清单。** 0表示没有被本包准入的来源，不是对未知候选中独立几何数量的估计。

## 已有数据的实际可见性

沿用[原几何清单](D:/PyCharm_/MASKCO-Main/C-VRP_Cold-chainVehicleRoutingProblem/results/static_delivery/publication_protocol_v1_preflight_20261021/dataset_manifest.json)与[原分折](D:/PyCharm_/MASKCO-Main/C-VRP_Cold-chainVehicleRoutingProblem/results/static_delivery/publication_protocol_v1_preflight_20261021/geometry_folds.json)，没有重算坐标身份或全仓哈希。

|几何|作者文件数/纳入数|已有几何ID|12终点中使用该几何训练的折|开发可见性|
|---|---:|---|---|---|
|C1|9/5|77291a9feec063054ac528a9cadfd35a95b3f0b56ae4945853c7969e46dc6b8f|1、2|repeat03存有c105—c109开发评分|
|C2|8/4|a11fa7645e0af49715654c1997a52653c838e9f2febafffacd4e6124a22c0f8b|2、3|repeat03及六对照run10开发面板|
|R|23/23|a7bbeeb04d345d13ad57759daab80b6bc067c6c7a3e5093bfcccc9c0b1fd4346|0、3|repeat03；r101/r201多批train面板|
|RC|16/15|a939a385528ec731cbd83803ec5eb3943ca6122a3bb0b40e8cfdc16acba6058b|0、1|repeat03；rc101/rc201多批train面板|

每折同几何的所有窗口必须保持同角色。R1/R2合为R，RC1/RC2合为RC，不能按文件名前缀虚增空间样本数。9份排除文件为c101—c104、c201—c204和rc205，保留冻结单客可行性排除身份；本轮不复算或修复。

[曝光表](D:/PyCharm_/MASKCO-Main/research/paper_preparation_20261023/bottleneck_plan/data_teacher_protocol_prepared_20261031/geometry_exposure.csv)中，author_VRPTWQ的56行使用原几何ID；original_Solomon的56行使用“作者缩放前父几何的等价族”关系，**不把作者变换后坐标摘要冒称原Solomon精确坐标摘要**。原Solomon每文件的历史数值查询明细未在本包逐一重建，标UNKNOWN；这不影响它不能成为新几何的结论。

实际训练曝光来自[12份终点训练来源表](D:/PyCharm_/MASKCO-Main/research/paper_preparation_20261023/bottleneck_plan/data_teacher_protocol_prepared_20261031/checkpoint_training_sources.csv)：逐份读取checkpoint.json的training_tasks、seed及steps，不读取weights/optimizer二进制。fold0/1/2/3分别38/20/9/27实例、228/120/54/162条六条件教师，每折3个1440终点。实际开发查询依据[repeat03逐实例记录](D:/PyCharm_/MASKCO-Main/C-VRP_Cold-chainVehicleRoutingProblem/results/static_delivery/fixed_adapt_repeat03_20261022/per_instance_summary.csv)的47个实例和[原完整报告](D:/PyCharm_/MASKCO-Main/C-VRP_Cold-chainVehicleRoutingProblem/results/static_delivery/fixed_adapt_repeat03_20261022/RESULTS.md)。这是一份足以判定可见性的证据下界，不冒称穷尽全部历史查询。

历史折的test标签与实际访问分开：原正式outer-test一直关闭，不能因某几何曾在另一合法折train或validation出现，就授权把原outer-test转入本专项训练。

## 来源资格核对

只读已有源说明、已保存字段审查和2026-10-31公开元数据；未下载、解包或生成客户实例，未裁剪大实例。规模/独立几何/单位无法从说明确定的部分保留未知。公共可访问不等于有明确再分发许可。

|来源|规模、字段与单位|独立性及当前差异|许可/未知项|准入结论|
|---|---|---|---|---|
|[Hülagü作者VRPTWQ](https://github.com/SelinHulagu/vrptwq-solomon-instances)|56×100；ID/X/Y/DEMAND/TW_START/TW_END/SERVICE_TIME；km/kg/min；作者另定20,000kg、60km/h|即当前四几何；与原Solomon为作者定义缩放关系|原固定commit58eadb8fe16a354b29877f402d17350ce639795d；未见独立数据LICENSE；其品质模型也不等于本项目Arrhenius组合|字段口径已具备，独立性不具备|
|[SINTEF Solomon](https://www.sintef.no/projectweb/top/vrptw/solomon-benchmark/)|100客户原经典集；坐标/需求/时窗/服务为抽象基准数值|当前作者集的父来源；改回原尺度不增加几何|页面未提供本项目所需物理映射/数据许可结论；本地来源说明已有记录|重复几何且物理单位不准入|
|[SINTEF Gehring–Homberger](https://www.sintef.no/projectweb/top/vrptw/homberger-benchmark/)|200/400/600/800/1000客户VRPTW；并非100客户|可有扩展几何，但数量/与旧集精确关系未核验；裁剪至100禁止|无已核准km/kg/min及20吨冷链映射；页面未确认数据再分发许可|客户规模和协议不符|
|[作者MaskCO数据元数据](https://huggingface.co/datasets/Rick242420/MaskCO/tree/b2b6247/cvrp)|已有清单CVRP100训练1,536,000、测试1280；coords/demands/routes，可选capacity；单位方形/离散需求；没有客户时窗/服务/冷链字段|可能有不同坐标，独立几何实际数未知；本地只有旧test子集，不能转train或确认其未见|既有dataset card标MIT；训练大文件未下载；route标签是CVRP目标|不能补造时窗/物理参数；测试角色不迁移|
|[RRP作者仓库](https://bitbucket.org/sceschia/the-refrigerated-routing-problem/)|本地30 JSON与30参考解；D1/D2各15；单车33托盘，距离/温度/交通时段等|历史已使用；不是100客户20吨静态多车硬窗；没有原客户坐标及客户ready/due数组|仓库未明确独立许可；D1/D2相关性不能当独立新几何|旧任务不准入|
|[QDVRP2021](https://doi.org/10.1016/j.ijpe.2020.107849)|7客户、3产品；已存距离km、需求kg、速度km/h表|案例表不是100客户；没有本任务所需客户硬窗及坐标|数据公开表身份明确，单独数据再分发许可未在本包确定|不补造坐标/硬窗，不扩充100客户|
|[Figshare5593357](https://doi.org/10.6084/m9.figshare.5593357.v1)|既有元数据和旧字段审查：cross-docking XLSX、8sheet、iter1..20；时窗、运输时间、需求和产品寿命等|没有已核准100客户独立坐标及本冷链单位映射；删cross-dock会换问题|旧官方元数据CC BY4.0；本轮页面未能访问，采用既有元数据，不称本轮网页复核成功|未知项及任务差异阻断|
|[Mendeley3cnr2x5kc7 v2](https://data.mendeley.com/datasets/3cnr2x5kc7/2)|92个TXT的既有目录清单；多舱first-mile，需求/簇/容量/运输时间矩阵；旧字段审查未发现客户硬窗/温度字段|精确几何数未知；运输方向、分舱规则不同，不能删约束后冒称原数据|CC BY4.0；100客户、kg/km/min及20吨映射未证实|未满足字段与模型身份|
|[Mendeley3m48btybwd v1](https://data.mendeley.com/datasets/3m48btybwd/1)|Suguo40门店，41×41近似非对称距离；7期/3车/8000kg，生产库存补货|有可追溯案例，非100客户静态硬窗；不能把多期当新几何或静态订单|CC BY4.0；客户ready/due、温度未给齐|规模、字段与任务均不符|
|[Mendeleyyrdc5d6j93 v3](https://data.mendeley.com/datasets/yrdc5d6j93/3)|药品订单接受/调度；坐标、每客户订单数、订单温度/收入/到期/寿命/重量、节点配送时间|订单数不等于客户数；100订单不能登记100客户；精确独立几何数未知|CC BY4.0；网页7列与旧实际CSV6列的映射差异已存；缺本任务双边客户硬窗/单位闭合|不删拒单/温控约束以强行准入|
|[DynamicPDPCDPG](https://data.mendeley.com/datasets/93w8ynrk59/2)|本地保存v2来源元数据；Wen/DTU cross-docking基础上的动态取送、位置/TW/速度文件|动态取送和cross-dock不是当前静态纯配送；几何数/100客户条件未知|本地元数据CC BY4.0；本轮打开v1说明，只核任务类型，不以v1覆盖v2|不做静态化投影|
|[Zenodo21097190](https://zenodo.org/records/21097190)|多仓医疗；旧字段审查为69×69距离、节点/工作时窗等|非100客户单仓；医疗身份/几何来源未闭合，旧代码存在随机补缺后备但本轮不执行|既有API元数据CC BY4.0；网页未展示具体许可正文；单位/原始采集来源未知|不补缺，不准入|
|[PLOS0305982](https://doi.org/10.1371/journal.pone.0305982)|既有100客户表，ID/x/y/need/到达时间/交通指标|旧审查识别为SolomonR201加模拟交通；不是新几何；没有双边硬窗|原获取清单记文章CC BY；具体数据映射不沿用为新协议|重复几何且字段不齐|
|[CVRP作者/维护机构数据说明](https://www.coin-or.org/SYMPHONY/branchandcut/VRP/data/index.htm)|有100客户E-n101/M-n101等，但容量为原抽象单位；标准CVRP无本项目硬窗及冷链参数|可能存在不同几何；不能从不同文件名认定彼此独立，尚无合格映射|公开说明不自动授权物理参数补造；许可需逐源确认|不能直接准入|

旧候选字段核对可追溯到[候选元数据清单](D:/PyCharm_/MASKCO-Main/C-VRP_Cold-chainVehicleRoutingProblem/archive/transition_20261020/public_dataset_candidates/download_manifest.json)、各目录record_metadata.json、[既有数据研究](D:/PyCharm_/MASKCO-Main/C-VRP_Cold-chainVehicleRoutingProblem/docs/static_delivery_research_20261020/dataset_product_review/README.md)和[数据分类](D:/PyCharm_/MASKCO-Main/C-VRP_Cold-chainVehicleRoutingProblem/data/README.md)。旧迁移审查文档部分文本有编码损伤，单独未核实的字段不靠该损伤文本补全；原文件保留。

## 缺口及申请选择

当前缺少：可追溯的合格新原件、独立几何清单、完整单位与字段映射、许可范围、几何隔离角色、目标条件下可行性资格及训练侧教师提升证据。仅来源页面存在不满足数据准入；本轮未执行可行性核验。

保持当前问题定义时，下一步需作者/持有人提供已经存在、未经本项目合成或裁剪的100客户新几何原件和说明，另行批准获取/字段及必要可行性审计。若只能用Homberger、CVRP或其他业务数据，须先单独申请客户规模、单位映射或任务结构修订，形成新版本协议，再重新准备完整预算；不能把这些改变写入原冻结协议。不能给缺少时窗的数据人为添加窗口来满足本包。

本轮到此结束数据准备。不创建虚构实例、空矩阵或可运行训练包；不把旧四组的重新分折当作妥协方案。
