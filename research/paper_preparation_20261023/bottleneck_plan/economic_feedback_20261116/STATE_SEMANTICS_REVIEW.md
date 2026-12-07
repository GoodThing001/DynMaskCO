# 经济改善反馈的状态语义

三种反馈方式可以在同一 ALNS 会话内实现。对照必须分开记录 ALNS 原生审计历史、经济改善档案和 ALNS 内部 best/current；仅取消 `best = current = improved` 不足以形成清晰的 ARCHIVE_ONLY 语义。

## 当前路径

`economic_timing_20261116/online/timing_engine.py` 的 `Schedule.boundary` 从 `clock.events[-1]` 取得起点，把经济改善直接追加到该列表，再同时替换 best/current。`iterate_scheduled` 在完整迭代边界调用该函数，随后沿用官方选择、destroy、repair、接受和奖励更新。

`scripts/static_profit/timed_search.py:132` 的自动 evaluate 包装器先调用原严格评价，再以 `clock.events[-1]` 的净效益为门槛，决定是否调用 `clock.offer` 进行独立审计。经济调用时已暂时绕开此包装器，组件改善由自身独立审计；恢复 ALNS 后，门槛仍包含此前经济改善。

`profit_search.py:237` 的 State 缓存仿射最小化目标 `nominal - net_benefit`。调用官方 ALNS 后，适配器用 `Result.best_state` 做内部末尾评价；外层 `timed_search.classical_search` 的正式返回则来自 `clock.finish`，其输出选取 `clock.events[-1]`。因此内部 best 与最终输出档案可以不同，但必须明确记录。

`native_tail.py:94` 对传入的 `cached` 执行 `cache_clear()`；组件与后续 ALNS 共用 task 和已计账缓存。即使不回写 best/current，经济调用仍会清理和填充 ALNS 后续使用的缓存。

## 三种反馈含义

| 模式 | 经济改善保存到输出档案 | ALNS best | ALNS current |
|---|---|---|---|
| ARCHIVE_ONLY | 是 | 不修改 | 不修改 |
| BEST_ONLY | 是 | 替换为更好的已审计经济状态 | 不修改 |
| RESET_BOTH | 是 | 替换为更好的已审计经济状态 | 同步到新 best |

无严格改善时，三种模式均不修改内部状态。反馈不额外调用接受准则、不抽取随机数、不降温、不更新算子奖励。

BEST_ONLY 具有实质算法作用。当前 `SimulatedAnnealing.__call__` 只使用 current、candidate 和 temperature，因此 best 的变化不直接改变同一步的接受概率。官方 `ALNS._determine_outcome` 随后独立检查 candidate 是否优于 best；best 门槛提高后，同一候选可能从 BEST 变为 BETTER 或 ACCEPT。`RouletteWheel.update` 的奖励为 `[25,5,1,0]`，因此奖励和之后的算子选择会变化。不能把 BEST_ONLY 描述为“仅记录最好解”。

RESET_BOTH 还改变下一轮 destroy 的输入及模拟退火的比较基准。ARCHIVE_ONLY 则保留内部 best/current、接受与奖励状态，但经济工作耗时、共享缓存和全局请求消耗仍属于该策略的执行成本。

## 两个隐性连接

**自动审计门槛。** 若经济输出仍写入原 `clock.events`，即使 ARCHIVE_ONLY 不回写内部状态，ALNS 找到的“优于自身最好解、但未超过经济档案”的候选也不会触发原自动独立审计。严格目标值本身未变，官方接受与奖励没有直接读 clock，但独立请求量与墙钟会改变。此连接应从输出档案中拆出。

**第二次调用起点。** 若仍使用全局最好输出，ARCHIVE_ONLY 的第二次经济调用可能从第一次经济改善继续优化。这不是对 ALNS 的状态反馈，却是经济调用之间的档案反馈。建议三种模式统一采用“调用时最新已审计全局档案”作为起点，并把这种串接写入协议；它保留现有经济管线的含义。若研究问题要求每次只改善 ALNS 原生最好解，应统一改为 ALNS 原生审计起点，不能只对 ARCHIVE_ONLY 改。

## 最小正确改动

1. 在新目录为 Schedule 增加固定 `feedback_mode`，保留单一 ALNS 引擎、RNG、退火和轮盘对象。继续采用已登记窗口与累计组件额度。
2. 保留 `clock.events` 为 ALNS 原生自动审计历史；经济事件写入独立 `economic_events`。经济调用的原 evaluate 暂时替换逻辑不变。自动审计门槛因此不会仅因输出档案变好而升高。
3. 在安全边界，从 ALNS 原生历史与经济档案中取净效益最高的按时已审计事件，作为三种模式共同的经济起点。记录 source origin、source time、source U、反馈前后 internal best/current U。
4. 组件产生已审计严格改善后，仅按上表回写内部状态。用该改善的已审计净效益建立 State，避免额外严格评价；State 的 routes/pending/fallback/value 字段沿用原适配器。
5. 搜索结束、原 classical evaluate 包装器退出后，在 `Clock.finish` 进入关闭审计前按完成时间合并两种历史，保留严格改善的全局输出序列。保存独立 `alns_native_history` 和 `economic_events`，再交给原 finish 做最终输出与独立关闭审计。不能只返回库 Result.best_state，否则 ARCHIVE_ONLY 会丢掉经济成果。
6. 三种模式保留同一共享缓存政策及原组件 `cache_clear()` 行为，并报告 cache hit/miss、实际计算及独立审计次数。这样可研究“相同经济调用框架下的状态反馈方式”，不宣称 ARCHIVE_ONLY 与纯 ALNS 的逐步轨迹一致。若另需排除缓存影响，必须让所有模式统一使用隔离组件缓存并保持原计账；这属于另一项机制改动，不是本次最小实现。

新三臂应使用共同的新历史分离规则。该规则消除了输出档案对自动审计门槛的隐性影响，不能把新 RESET_BOTH 与旧批结果当成逐字节同一实现。

## 无数据验收

- 用人工标量 State 验证三模式注入：ARCHIVE_ONLY 两指针不变；BEST_ONLY 只替换 best；RESET_BOTH 同步两指针；无改善都不替换。初始 best/current 别名不会造成原对象被原地改写。
- 同一人工候选在 BEST_ONLY 前后保持同一 SA 概率及随机数抽取次数，但可从 BEST 奖励 25 变为 BETTER 奖励 5；验证这正是规定语义。
- 经济档案 U=20、ALNS 原生最好 U=10 时，再评价 ALNS 候选 U=15：仍发生原生独立 offer；全局输出维持 U=20。此用例直接检测隐性审计门槛。
- 第一次经济改善 U=20，后续 ALNS 原生最好 U=15，第二次调用三模式均按固定 source 政策从 U=20 出发；再让 ALNS 原生达到 U=25，第二次来源应为 U=25。
- ARCHIVE_ONLY 内部 Result.best_state 仍为 U=15，最终 Clock.finish 输出 U=20；anytime 历史按时间正确合并，迟到或未审计经济事件不进入输出，关闭审计只执行一次。
- 固定人工迭代次数、关闭经济反馈但保留空调用，验证 RNG、退火温度、轮盘权重与官方循环一致。实际经济调用的共享缓存清理明确可观测，不能在此项检查中偷偷屏蔽。
- 验证模式不改变两次共享组件计数；异常后 evaluate、quota mode/cap 恢复；第一调用提前完成后 ALNS 继续，错过窗口保持已登记处理。

本审阅仅检查代码与状态关系，未执行路线评价、候选搜索或服务器操作。
