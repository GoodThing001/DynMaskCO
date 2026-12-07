# 实际入口与回收契约

入口为 [entry.py](entry.py) 的 `main → execute → control.run_protocol`。本目录 `execution_DISABLED.json` 的 `enabled=false`，当前命令只退出2。将来获一次明确数值授权后，另建获批计划，提供 `scope_file`、资源资格命令、后端环境、准确费用借记和回收命令；原禁用文件及矩阵不改写。资源与依赖资格当前均为 `PENDING`。

冻结调用源的绝对路径由 `entry.FROZEN` 解析到 `D:/PyCharm_/MASKCO-Main/C-VRP_Cold-chainVehicleRoutingProblem/` 下的 `scripts/static_profit/timed_search.py`、`profit_core.py`、`economic_destroy_worker.py`、`action_calibration_search.py`、`comparisons/static_coldchain/adapters/publication_model_v1_strict.py` 和 `tools/preflight_publication_model_v1.py`。模型路径固定为 `/home/hzeng/project/MASKCO-Main/C-VRP_Cold-chainVehicleRoutingProblem/research/fixed_adapt_repeat_20261022/repeat02/outputs/panel/training/f0_r0/checkpoint`。新批远端拟位于 `/home/hzeng/project/MASKCO-Main/C-VRP_Cold-chainVehicleRoutingProblem/research/economic_route_pricing_20261104/once`，本地回收拟位于 `D:/PyCharm_/MASKCO-Main/C-VRP_Cold-chainVehicleRoutingProblem/results/static_delivery/economic_route_pricing_20261104/once`；均未创建或连接。

运行目录内固定 `progress.json`、`events.jsonl`、`cells/`、`audits/`、`cost/`、`recovery/progress.json`。进度为原子替换快照；单元、审计和费用另存，成功单元不重跑。恢复命令以数组传入 `recover_once`，工作目录为本批输出根，退出码原值写入 `recovery/progress.json` 并返回控制器；非零为 `NOT_COMPLETE`。本次没有提供或执行远端传输命令。

每项从0计时60秒；G/P/Z的B前缀45秒和扩展15秒共用该时钟。扩展绝对阶段为初始LP 1.5秒、第一轮定价2.5秒、更新LP 1.5秒、第二轮定价2.5秒、MIP 5秒、严格与独立审计2秒；晚到结果不得接受。全包保护32,400秒，准备保守借记2,386秒后剩余30,014秒；其中在线名义22,800秒，余7,214秒为资格、接入、加载、审计、费用闭合及回收阶段。每项调用数和全局累计调用数由同一个 `Budget` 实例限制，缓存命中请求与实际底层计算分开计数。

资格、接入、审计、费用闭合回调只能返回明确 `PASS`；单元必须给 `AUDITED_COMPLETE`。程序异常和资源触限抛出并留原消息；停止时费用快照单列。判定 `NOT_COMPLETE` 停止且不产生业务结论。完整矩阵的业务 `STOP_FIXED_RECIPE` 与工程 `NOT_COMPLETE` 分开。回收即使在工程失败后仍尝试一次，回收故障单列。

现有真实工作器及远端依赖尚未经过本配方的现场资格与45/15集成验证。未启用命令见 [连续执行命令_DISABLED.txt](连续执行命令_DISABLED.txt)。
