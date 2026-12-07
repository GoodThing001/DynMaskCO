# 固定迭代反馈分叉审阅

当前 `mechanism/fork_engine.py`、`probe_worker.py`、`stage_plan.py` 和 `report.py` 在所登记的 128 步共同前缀、一次 FULL 调用、三个 64 步分叉范围内语义一致，未发现阻挡执行的可达问题。

## 快照与恢复

`snapshot` 一次 deepcopy `(best,current)`，保留两者原有别名关系；RNG 状态、selector 和 accept 分别深复制。`restore` 对冻结快照再次深复制，先清路线缓存，再恢复同一 engine 的 RNG；每个分支都有自己的 selector 权重、退火对象和 State。恢复后的完整 describe 与冻结 describe 比较，覆盖路线、净效益、别名、RNG、轮盘参数和退火参数。

官方算子闭包继续绑定同一个 task，分支期间重新 instrument 后，其 route/evaluate 通过该 task 的当前属性访问；没有把前一票据的计账包装器固化到算子中。任务只读几何和模型保持共同状态，路线缓存按每分支统一清空。

反馈函数不原地改写冻结 State，不抽随机数、不调用接受准则、不更新轮盘。分支顺序用单独 Python Random 根据块身份固定生成，不消费 ALNS 搜索 RNG。

## 固定迭代与截断

`capture` 在官方 `ALNS.iterate` 入口截取原适配器创建的 engine、State、selector 和 accept，尚未执行正式迭代。`advance` 使用官方循环相同的选择、destroy、repair、`_eval_cand` 和 selector.update 顺序，完成后才写该步 trace。共同前缀调用 128 步，分支调用 64 步、编号偏移 128。

`deadline_checks` 在原 repair 的 `check_time` 前检查整个块的期限，超限抛 `TimeoutError`。原 restore 仅捕获 `BudgetExpired`，因此该期限不会被吞掉后以 fallback 冒充完成 repair。capture 为原内部截止保留 86400 秒；实际保护仍是整个块 96 秒及外层 protection。任何分叉未完整完成会导致阶段不完整，不能贡献有效配对结果。

## 共同候选和原生审计

共同前缀在 NativeAudit 包装下运行。NativeAudit 只以自身原生事件的净效益作为新增独立审计门槛；经济调用期间恢复原 instrumented evaluate，经济档案不写入 NativeAudit。

前缀结束即冻结完整 ALNS 状态，额外独立审计 frozen current 并记入 COMMON 历史。随后只调用一次 FULL，窗口最多 1 秒。其最后一个按时独立审计改善作为唯一共享 candidate；无改善则为 None。三个分叉复用同一 candidate，不重复调用经济搜索或重新生成候选。

每个分叉从共同 prefix native best 开始独立 NativeAudit，注入经济状态不会直接提高原生审计门槛。最终输出为该分支原生已审计档案与共享经济 candidate 中的最好状态，允许 ARCHIVE_ONLY 输出优于其内部 ALNS best 的经济成果。

## 后审计与计账

COMMON 历史包含原生改善、frozen current 及经济改善；分支历史包含共同 native best、本分叉原生改善和共享 candidate。既有 `required_states` 按完整 routes 去重，并要求同路线分值一致；不要求这些审计状态按净效益单调排列。因此 frozen current 及共享 candidate 的存放方式与现有后审计接口兼容。

| 票据 | 完整状态上界 | 注册 post 状态上限 | 在线独立请求上限 | post 严格/独立请求上限 |
|---|---:|---:|---:|---:|
| COMMON | 129 原生 + 1 current + 14 经济 = 144 | 150 | 16000 | 各15000 |
| 每个分支 | 1 共同起点 + 64 新原生 + 1 candidate = 66 | 70 | 7000 | 各7000 |

上界以每完整状态最多 100 条路线计，所列独立与 post 池可覆盖。共享候选在分支后审计中再次复算会借记各自 post 票据，其生成费用只落在 COMMON。每块 1 COMMON 与 3 分支，共 88 search、88 post、11 数据准入，期望 187 票据；report 对实际集合及数量均检查。

原 audit_cell 返回对象中的旧 `credited_seconds=60` 不被此 worker 消费。当前 terminal/report 明确标记 `FIXED_ITERATIONS` 和整体块 96 秒期限，不把该返回值写成固定 60 秒性能结果。

## 结论范围

该设计可比较同一共同前缀与同一经济候选下，在注册的 64 步延续尺度内反馈方式的结果。它不直接估计 29 秒在线状态的反馈收益，也不构成同时间性能比较。在线 B 阶段仍负责验证完整 60 秒策略效果。

本次仅做静态读取和接口审阅，未修改 mechanism 文件、未重复人工验收、未运行真实数据或连接服务器。实现代理已报告其 17 项人工验收 PASS；执行准入仍由父控制器统一处理。
