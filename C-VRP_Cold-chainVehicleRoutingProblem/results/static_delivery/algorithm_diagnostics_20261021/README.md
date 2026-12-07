# 第0折算法诊断与实验基础完善

当前结果：[诊断与续训说明](../../../docs/static_delivery_research_20261021/算法诊断与续训结果_v1.md)、[训练README](../../../scripts/static_profit/README.md)。dev11和dev12均退出0；数据、物理参数、严格独立评价器及原几何划分未改变。

- `historical_validation_budget_v2.json`：62次历史访问的逐配置证据。v1数值10/10.0重复计数的原稿保留，v2规范化身份；没有删除不同配置。
- `validation_configuration_registry_v1.json`：诊断6设置/方法的前置登记；控制均计入原基础/D方法名。
- `validation_configuration_registry_v2.json`：续训两设置启动后账本，基础12/12、D10/12；其他三折未用。
- `diagnostic_audit.json`、`diagnostic_decision.json`：384固定、48墙钟、1757神经incumbent独立核验与门槛决定。D没有通过续训门槛。
- `continuation_admission.json`、`continuation_audit.json`：事前准入、两个2880步分支、8墙钟/64固定/428神经incumbent与真实净效益选点。
- `selected_recipe.json`：当前开发参照1440步/mask20及原服务器检查点/权重SHA；NPZ仍在服务器，未冒称本地完整备份。
- `contribution_summary.csv`、`fixed_per_case_contrasts.csv`、`checkpoint_per_case.csv`：完整控制表、逐实例正负差值和检查点比较。
- `tests_final.log/json`、`readonly_sources_before/after.json`、`final_delivery.json`：20项测试、780份只读Python SHA及72项科研冻结核验凭证。
- `strict_cli_train01`、`strict_cli_independent_verification.json`：仅训练r101的严格CLI/单CPU证明，不是新增验证成绩。

原始结果及执行源码保留在`../algorithm_dev_20261021/remote/dev11`和`dev12`，本目录只保存核验与汇总，不覆盖原dev04/dev09/dev10。完整开发基线v2位于`../algorithm_baselines/v2_diagnostic_fold0`，仍不代表正式方法冻结。

从仓库根复查：

```powershell
python -B C-VRP_Cold-chainVehicleRoutingProblem/tools/audit_validation_budget.py
python -B C-VRP_Cold-chainVehicleRoutingProblem/tools/verify_static_profit_diagnostics.py --label dev11
python -B C-VRP_Cold-chainVehicleRoutingProblem/tools/verify_static_profit_continuation.py --label dev12
python -B C-VRP_Cold-chainVehicleRoutingProblem/tools/seal_algorithm_diagnostics.py --verify
```
