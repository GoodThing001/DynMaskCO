# GVNS框架适配与训练资格：未完成、保留失败

**结论：尚不具备进入后续基线验证的条件。** 24个预登记单元中，首块3个进程在读取实例/构造ProfitTask之前因打包布局错误退出1，后续21个未启动；有效求解0，原始退出码1。未自动重试，未新增validation或训练，不填充任何利润/可行率/扫描/候选计数。

## 已实现与测试证据

新增自实现`gvns_framework.py`，只调用冻结净效益与硬约束；不修改原vns_search、第三方库或MASKCO配方。四邻域为完整relocate、swap、路线内有向段2-opt、跨路线有向尾段2-opt-star；规范化仅排序车辆列表、删除空车。当前、扰动、下降和最好解分别为不可变状态。VND取完整扫描的最好邻居，严格改善后重置N1；k_max4，RVNS初始化16提议、每步64次shake尝试、外层100000提议安全上限，均沿用旧规格，没有选参。

执行前41项显式数据无关测试通过，涵盖覆盖、空车、方向、去重、完整邻域/重启、shake失败与最好解、迟到审计和数据读取前范围拒绝；真实实例/初始化/路由搜索均0。测试并非形式化证明，后续边界检查发现一个遗漏：最后一个不改善的N4原子评价若越过60秒，v1会把完整局部最优的时间戳记在截止之后。该可控反例不提高最好净效益，但违反严谨的预算内局部最优表述，不能据41项测试宣称机制已完全合格。

补充4项数据无关交付测试明确复现旧边界缺陷，并验证单独`gvns_deadline_guard.py`的候选修复能把该扫描记为截断、保留旧最好解。此修复没有接入已登记执行器，也未在任何真实实例运行；不能把修复后的测试资格追溯给失败的v1。第一次补充测试因Windows沙箱临时目录权限失败1项，原日志与源SHA保留；改成全Mock路径元数据后4项通过，没有生成客户、坐标或物理参数。

## 运行失败及具体修复

本次CPU-only打包遗漏`MASKCO_code/`，而`project_paths.validate_layout`仍要求其models/training/helpers/modules/decoding目录。三种方法均在导入profit_core时失败，尚未进入solve、原实例加载或路由评价。错误来自本次打包，不是三种算法的性能退步。原始执行支持源码与payload ZIP、退出码、24行执行状态、3份worker日志和逐件SHA均保存。

当前远端打包工具已补充只读MASKCO Python树，并在实验启动前调用布局检查；原实际执行的工具字节单独保存在executed_support/，没有改写旧任务、原payload或预登记。没有使用修复工具重新启动gvns01。

## 本轮能回答什么

1. 原GVNS机制大部分有源码与数据无关证据，但已知截止声明缺陷以及真实实例核验缺失，整体机制资格尚未成立。当前VNS仍是原随机四邻域方法，不追溯称强GVNS。
2. 60秒内的实际下降过程、完整/截断VND扫描、候选数、缓存miss、shake失败、接受数、1/10/60秒incumbent全部缺失。不能把缺失填0，也不能声称完成某个下降阶段。
3. 没有与原VNS或ALNS的有效利润配对，因此竞争力未知。逐实例/种子预期对照保留在paired_differences.csv，数值为空并标识缺失。
4. 尚不能进入后续基线验证。至少须明确集成截止修复、保留新旧源码身份、另行授权和登记同参数的纠错训练资格矩阵，完成真实路线/时间/品质/金额重算。当前原登记规定primary_retries=0及失败后不自动重跑，不能事后把失败改成预检、修改停止规则或自行补做。

## 冻结、资源及预算

只授权fold0/train的r101、r201、rc101、rc201与搜索种子1000/1001，访问策略只含initialize/search、无教师/权重权限。24单元为三方法×四实例×两搜索种子，各60秒；同实例/种子块内三个独立单核进程，线程1、CPU轮换，最多3进程，无GPU，主保护900秒、单元保护90秒。资源准入快照与CPU91/88/87分配在remote/gvns01/started.json。

本轮是资格检查，新增validation配置0；未来GVNS仍继承vns父谱系，第0折4/12、剩8，不能改名重置。原账本与CC_Compare历史4项费用为相同身份的并集，不相加双计。基础MASKCO仍12/12。m1和WM均STOP；所有历史几何可见性和先前失败保留，72科研冻结、901只读源码及旧封存原字节核验通过。监控PAUSED，未用正式101—110或outer-test，无提交/推送。

本地资源技能脚本先遇GBK输出编码错误，UTF8后又遇Windows磁盘available_gb缺项；改用已保存的远端原生CPU/内存/磁盘探测。它们是资源工具失败，不计为路由结果，也没有降低资源门槛。

## 路径与复查

- 执行配置：configs/static_delivery/gvns_qualification_execution_v1.json及SHA。
- 原始日志：本目录remote/gvns01/outputs/qualification/cell_00.log至cell_02.log。
- 缺失清单：per_cell.csv（24行）、paired_differences.csv（16行）。
- 审计：audit.json；原始远端字节凭证：remote_evidence_receipt.json。
- 单独封存：algorithm_mechanism_archives/gvns_train_qualification_v1_incomplete，不是已完成强基线或性能封存。

```powershell
python -B C-VRP_Cold-chainVehicleRoutingProblem/tools/seal_gvns_qualification.py --verify
python -B C-VRP_Cold-chainVehicleRoutingProblem/tools/audit_and_seal_publication_protocol_v1.py
```

仅复查封存/字节，不加载实例求解、训练或重跑矩阵。因为没有产出任何路线，本轮独立路线重算是“不适用/没有路线”，不能宣称重算通过。
