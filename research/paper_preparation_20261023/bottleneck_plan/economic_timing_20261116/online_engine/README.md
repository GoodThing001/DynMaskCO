# ALNS 经济调用时机引擎

本目录提供 `ejection_worker.py` 部署入口和 `timing_engine.py` 连续搜索引擎。`configure_runtime(plan)` 接入既有 `pilot_worker.main` 的单元票据、失败回收、独立后审计和计账闭合；组件由同目录 `selected.json` 的 `component` 字段固定为 `CORE` 或 `FULL`。本目录只完成实现与人工验收。

| 臂 | 经济调用绝对窗口 | ALNS 终点 |
|---|---|---|
| ALNS | 无 | 60 秒 |
| LATE | [58,59]、[59,60] 秒 | 60 秒 |
| INTERLEAVED | [29,30]、[58,59] 秒 | 60 秒 |

时间原点在单元任务构造前，与原 ALNS 对照的严格计时入口一致。初始化、ALNS、经济搜索和接受前独立审计均落在同一 60 秒期限内。终端关闭审计沿用原关闭阶段票据，不产生新的有效搜索结果。

## 连续状态与时间合同

原 ALNS 适配器只在完整 destroy/repair 迭代之间提供安全状态。经济调用在窗口内首个安全边界执行，结束期限固定为原窗口末端；未完成的 ALNS repair 不为中间窗口强行截断。每次记录计划起止、实际边界、触发延迟、实际起止、跳过原因、组件调用和直接收益。跨过完整窗口记为 `MISSED_WINDOW`，保留该单元结果。提前完成后立刻返回 ALNS。

一次单元只创建一套 ALNS 随机数发生器、轮盘权重和模拟退火对象。原冻结 `profit_search.alns_search` 创建算子及其闭包；插入层沿用官方 `iterate` 的选择、destroy、repair、接受、权重更新顺序，不重新启动搜索。经济调用不消耗 ALNS 随机数、不降温、不给轮盘算子额外奖励。

经济调用从最近的独立已审计全局最好解开始。有严格改进时，以已审计净效益计算原仿射目标值，并把 ALNS 的 best/current 同步到新完整状态；没有改进时保留原 current，包括模拟退火曾接受的较差状态。task 和路线缓存始终属于同一单元；组件自身原有的缓存清理行为保留。

两臂估计的是**净调度策略效应**：时机改变后的路线状态、ALNS 后续轨迹、缓存及可用窗口长度都属于该策略。两臂名义上均有两个至多 1 秒窗口，但实际组件耗时、可用请求与是否错过窗口不保证相等。A 阶段静态起点分段回放不替代这项在线比较。

## 组件及计账

经济组件直接复用同批 `screen/timing_pipeline.py` 及其冻结依赖。`CORE` 为 native 有界标号列生成与子集划分、整路线重插入；`FULL` 追加长路线交换和 SWAP。两次调用持有同一个 pipeline state：native 累计 500,000 前缀和 400,000 严格请求，long、RR、SWAP 各累计 180,000 软请求；单次搜索对象和局部接受轮次按组件接口重建。

`SessionQuota` 将 ALNS 严格请求单独限制为 15,000,000。全部严格请求仍由既有父票据统一借记；调用后恢复临时组件 strict cap，避免它限制后续 ALNS。`session_requests` 分别报告 ALNS、经济组件和关闭阶段严格请求。独立审计、cache hit/miss 和实际计算次数仍走原 `ofs_accounting.instrument`。

pipeline 已独立审计的改善直接进入全局 Clock 事件，保留其真实完成时间。调用期间暂时使用原已计账 evaluate，避免 classical 自动 offer 重复审计或越过该调用窗口录入中间候选。未审计、晚于窗口、逆时序或非严格改善的组件事件令单元失败。组件明确报告的迟到拒绝单独累计。

候选每单元 core 16,600,000、independent 20,000、post 300 完整状态覆盖 ALNS 原池和两调用组件池；ALNS 对照继续原 15,000,000、10,000、260 状态。父计划仍负责整阶段预算、全局时间和数据准入。这里不更改预算或阶段门槛。

## 部署接口

父在线目录应包含本目录两个运行文件、既有 `pilot_worker.py`/严格计账与审计依赖、A 锁定的 `selected.json`，以及 `screen` 最终组件包。入口沿用 `ROUTE_WORKER_SECONDS`、`ROUTE_POST_SECONDS` 环境参数。单元臂为 `ALNS`、`LATE`、`INTERLEAVED`。

`ALNS` 臂仍由原 `pilot_worker.run` 的 `launch_alns` 子进程执行；增强臂调用 `solve_timing`。主进程和 `--alns` 子进程均在分支执行前经过 `configure_runtime(plan)` 安装 `xtw_adapter`，派生实例准入和求解共用该映射。原 ALNS 算法、原第三方文件、旧实验文件均不改写。

## 人工验收

运行：

```powershell
python -B -X utf8 research/paper_preparation_20261023/bottleneck_plan/economic_timing_20261116/online_engine/check_local.py
```

`local_acceptance.json` 为 PASS。七组检查使用人工标量状态，不加载实例、不调用实际路线评价器、不连接服务器：

- 官方 ALNS 与插入空调度钩子的 100 步目标序列、RNG 终态、退火温度、轮盘权重完全一致。
- 固定窗口不顺延；延迟、错过窗口和两调用共享 state 正确记录。
- 严格改善同步 best/current；无改善保留 current；组件异常恢复 evaluate、模式和 cap。
- 迟到或未审计的组件事件不能进入有效历史。
- 实际 `timed.classical_search` 包装层与官方 ALNS 循环在人工状态上完成同一连续 session，提前完成时间归还 ALNS，关闭审计只触发一次。
- 经济请求不会重置或占用 ALNS 的独立 15M 额度；父票据仍承载两者。
- 配置入口安装派生实例适配器；主进程与 ALNS 子进程分支均位于配置之后。

这些检查验证调度与接口合同；在线性能及共享请求池的实际使用由阶段执行记录报告。
