# ALNS 经济状态反馈引擎

运行文件为 `feedback.py`、`timing_engine.py` 和 `ejection_worker.py`。组件统一复用已冻结 FULL 管线；原第三方 ALNS、严格评价器和旧实验目录保持原字节。

## 在线接口

`ejection_worker.configure_runtime(plan)` 安装派生实例适配器并接入原 `pilot_worker.main`。单元臂为 `ALNS`、`RESET_BOTH`、`SELECTED`。`selected.json` 格式为：

```json
{"component":"FULL","feedback":"ARCHIVE_ONLY"}
```

`feedback` 由 A 阶段锁定为 `ARCHIVE_ONLY` 或 `BEST_ONLY`。`SELECTED` 使用该模式，`RESET_BOTH` 固定同步 best/current，ALNS 对照继续原子进程。两个增强臂的窗口均为 `[29,30]`、`[58,59]`，同一绝对 60 秒截止。在首个安全迭代边界触发，窗口不顺延；错过保留为策略结果。

`bind_session` 的 `feedback_mode` 独立于实验 arm。单一 ALNS 引擎、算子闭包、RNG、退火和轮盘对象持续运行。两次调用共用原累计组件 state 与父请求票据，ALNS 严格请求仍单列 15M 上限。

## 通用反馈函数

```python
best, current, receipt = apply_feedback(best, current, event, nominal, mode)
```

`event` 为已独立审计完整状态，包含 `routes` 和 `score.net_benefit_U`、`score.independently_audited`；也可为 `None`。函数不调用评价器、不读取或改变 RNG、温度和轮盘权重，不原地改写传入 State。

| 模式 | 新改善比内部 best 严格更好时 |
|---|---|
| ARCHIVE_ONLY | best/current 都不修改 |
| BEST_ONLY | 只替换 best |
| RESET_BOTH | best/current 指向同一新状态 |

receipt 记录反馈前后内部 best/current 的净效益、候选净效益、是否替换指针。不存在严格改善时保留状态。新状态采用原 State 类型，直接使用已审计净效益构造原仿射最小化目标，避免重复评价。

BEST_ONLY 会改变官方 BEST 判定及后续算子奖励；当前 SA 概率只依赖 current/candidate，因此不直接依赖 best。RESET_BOTH 还改变下一轮 destroy 起点和接受基准。

## 双历史与输出

搜索过程中，原 `clock.events` 只存 ALNS 原生自动审计改善。经济事件保存在 Schedule 的 `economic_events`；它们不提高原 evaluate 包装器的独立审计门槛。例如经济档案为 U20、ALNS 原生最好为 U10 时，ALNS 新候选 U15 仍触发原生独立审计。

每次经济调用统一从原生历史与经济档案的最高净效益状态出发，精确同值时使用较晚完成的事件；允许经济档案在两次调用间串接。调用 receipt 标记源为 `ALNS_NATIVE` 或 `ECONOMIC`。组件已独立审计的改善不在调用时重复审计。

原 classical evaluate 包装器退出后，`Clock.finish` 保存双历史，并按完成时间合并为全局严格改善序列，再进入原关闭审计。最终输出与 anytime 采用该合并序列，因而 ARCHIVE_ONLY 能输出优于 ALNS 内部 best 的经济成果。终点另存 `alns_native_history`、`economic_events`、`feedback_mode`、`economic_calls`、`economic_usage`、`session_requests`。

## 缓存与解释

每次实际经济调用结束后，所有反馈臂统一清空同一路线缓存，包括无改善调用。该操作在实际调用结束计时内；未触发调用的错过窗口不清缓存。组件内部原有的缓存清理继续保留。

在线比较是受控调度变体中的反馈策略效应。三种反馈共享审计历史分离、调用起点和缓存规则；其实际可用时间与后续 ALNS 轨迹仍受状态影响。新 RESET_BOTH 不作为旧批 RESET 的逐字节复现。

A 固定迭代分叉可直接复用 `feedback.py`；A 的 RNG、best/current、温度和轮盘快照及统一分叉前清缓存由 A 控制器负责。

## 人工验收

```powershell
python -B -X utf8 research/paper_preparation_20261023/bottleneck_plan/economic_feedback_20261116/engine/check_local.py
```

`local_acceptance.json` 七组 PASS，使用人工标量状态，零实例加载、零真实路线评价、零服务器连接：

- 三种模式的指针替换、无改善行为与原始 best/current 别名保留。
- BEST_ONLY 将人工候选的奖励从 BEST 改为 BETTER，而该步 SA 温度和 RNG 抽取一致。
- 双历史合并、统一档案起点，以及迟到/未审计输出拒绝。
- 实际 frozen `timed.classical_search` 包装层与官方循环上的三模式连续 session：U20 档案下 U15 原生改善仍审计；ARCHIVE_ONLY 内部 U15、最终输出 U21；第二次调用共同从经济档案出发；每模式两次缓存清空、一个连续 RNG、一次关闭审计。
- 调用异常恢复 evaluate、quota 模式与 cap；错过窗口不执行组件或清缓存。
- 插入空调度钩子的 100 步目标序列、RNG 终态、温度和轮盘权重与官方循环一致。
- 配置入口安装派生实例适配器并正确绑定 FULL、锁定反馈与父运行时。

预算、矩阵、阶段启动与业务门槛由父控制器统一管理；本目录不启动实验。
