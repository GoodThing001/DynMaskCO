# WM独立工作解：本轮训练机制执行登记

用户已单独授权本轮训练机制诊断。原`MASKCO工作解策略草案_WM_v1.md`和机器草案、方法审查封存保持原字节，仍是历史DRAFT；本文件及新的执行配置负责本轮启用，不修改冻结科研协议。

执行配置：`configs/static_delivery/wm_mechanism_execution_v1.json`，SHA256 `c2fb2ae3ab7045ad7b835d96c7722094ab93c03c0fc9a2051f83d240549fb98f`。独立访问策略：`configs/static_delivery/wm_mechanism_access_v1.json`。完整顺序、四例两种子六臂双制度96单元、原门槛、检查点三件SHA和228条训练来源条件均已登记。唯一合法检查点仍为dev09升级教师下基础1440步mask20，不更新任何参数。

仅允许fold0/train原实例r101、r201、rc101、rc201；开发搜索种子1000、1001。权限为初始化、train实例预热、推理和搜索（包含精确修复与严格评价）；不存在train操作权限、validation或outer-test访问权限。权重/来源核验在读取权重前执行。初始化/预热/特征构造均受同一白名单约束。源码在扩展目录，原MASKCO与比较方法作者代码只读。

两种工作策略为best_only与unconditional_feasible，均独立保存只改善的最好解；后者允许预算内已完成独立审计的完整可行重建替换当前工作解。后续输入从当前工作解产生；移除10客户、top8遗憾修复、无额外全位置回退、compiled/highest/vectorized及硬约束不变。不是ALNS或SA，不加入D/F，不训练网络或运行GVNS。

训练/打乱/距离排序的六臂均计算完整神经前向与三套排序，指定排序仅决定插入候选。距离臂不能被解释为无网络部署耗时。确定性种子1000生成基准六臂排列，16块循环移位，每臂在每个位置出现2或3次；所有单元顺序已锁定，不按结果调整。

固定制度为32次完整修复，安全上限180秒；墙钟制度60秒并提取1/10/60秒独立审计完成的incumbent。仅将预算内完成独立审计的候选用于状态提交；总实测、原子操作越界、收尾最好解审计分别披露。请求、缓存miss、前向和完整修复次数按真实执行计数，候选不足不填充。每单元独立任务与缓存。

原门槛逐项保持：完整审计且无本轮范围违例；训练排序固定工作量WM−best均值≥0U；60秒均值>1U；至少3/4实例的两个种子平均差值为正；60秒训练策略增益减距离策略增益>1U。任一失败停止WM，不补救、不追加随机种子/实例/长度。即使通过，validation也未获授权。

36项数据无关白名单测试已通过：两个显式模块`test_static_profit_scope`、`test_wm_mechanism`；真实实例加载、真实权重读取、网络前向和真实搜索均0。涵盖劣化工作解与最好解分离、后续当前状态输入、别名污染、不可行/未审计/迟到拒绝，以及数据/权重读取前范围门禁。结果和源码SHA：`results/static_delivery/wm_mechanism_20261021/datafree_tests/result.json`。没有运行通用discover。

资源执行器仅在空闲5090、单逻辑CPU、内存/显存/磁盘门槛通过后启动一个独立tmux；总保护12600秒。资源快照在同一结果目录，保留每次时间戳原件。无周期监控或自动队列。已登记但未启动时不得称为正在运行；首次主实验失败后不自动重跑。

结果目录：`results/static_delivery/wm_mechanism_20261021`。单独远端目录和tmux均为`wm_mechanism_20261021/wm01`身份。下载后逐件SHA，再独立重算所有完整候选与incumbent、路线覆盖/容量/时间/品质/回仓/金额、工作解与最好解状态转移及时间门禁。最终结果在`RESULTS.md`，完整原始轨迹保留；追加封存到`algorithm_mechanism_archives/wm_train_v1`，不覆盖旧封存。

复查入口（结果完成并下载后；仅审计，不运行搜索）：

```powershell
python -B C-VRP_Cold-chainVehicleRoutingProblem/tools/verify_wm_mechanism.py
python -B C-VRP_Cold-chainVehicleRoutingProblem/tools/finalize_wm_mechanism.py --verify
```

基础fold0预算仍12/12，无新增validation配置，不以改名重置预算。m1仍STOP，v3仍为最新完整跨折开发基线。历史几何可见性及m1旧fixture越界记录不撤销。本轮最多支持四个已见训练实例、一个检查点、两个搜索种子的条件性机制观察，不能支持泛化或正式优胜结论。后续验证须另行解决谱系预算、协议授权、方法与检查点封存及历史可见性推断范围。正式101—110、outer-test均关闭，周期监控PAUSED，无提交/推送。
