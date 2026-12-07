# 固定迭代反馈机制实验

状态：准备完成；未提交数值作业。入口为 `dispatch.py`，读取上级 `authorization.json` 的本轮授权。该入口只单次执行 A，不提交 B/C。输出固定在 `probe/`，远端唯一目录 `_economic_feedback_resume02_mechanism_20261116`。

```powershell
Set-Location 'D:\PyCharm_\MASKCO-Main'
python -B -X utf8 'research/paper_preparation_20261023/bottleneck_plan/economic_feedback_resume02_20261116/mechanism/dispatch.py'
```

## 实验语义

11 个已见 XTW 几何、种子 17000/17001，形成 22 块。每块由冻结 `profit_search.alns_search` 建立原始 State、三个 destroy、两个 repair、RouletteWheel 和 SimulatedAnnealing。在官方 `ALNS.iterate` 进入循环前截取对象，随后使用原 `_eval_cand` 和算子执行 128 个完整迭代。

前缀结束后同时复制 best/current，保留两者的别名关系，复制 RNG 状态、温度与 roulette 权重。以同一已审计 best 执行一次 FULL，绝对调用窗口最多 1 秒：有界标号列生成与子集划分、长路线 2-opt*、扩展整路线重插入、经济 SWAP。经济候选只生成一次。无正收益候选的块同样执行并纳入分析。

ARCHIVE_ONLY、BEST_ONLY、RESET_BOTH 三个分叉分别从上述快照恢复，各执行 64 个完整原始 ALNS 迭代。每次分叉清空路线缓存；分叉顺序由独立固定随机源预先排列，不消耗搜索 RNG。反馈函数不评价路线、不操作 RNG、温度或权重。所有分叉的最终输出均可使用共同候选；仅内部状态注入规则不同。

原生 ALNS 独立审计事件与经济事件分开存储。原生审计阈值只由原生事件更新，经济事件不抬高它。COMMON 保存前缀、冻结 current 审计及完整经济事件；BRANCH 保存前缀 native best、后续 native 事件和共享候选。`history` 是待后审计状态集合，允许非单调，不作为在线 anytime frontier；`audit_cell` 按路线去重后逐状态独立复算。输出端点另由完整已审计事件中的最佳净效益决定。

## 截止和费用

前缀独立 70 秒，包含原始初始化、128 步、快照和冻结 current 独立审计；其后共同 FULL 调用仍最多 1 秒。每个分叉在自身开始时独立取得 35 秒执行 64 步，不继承前缀或上一分叉耗时。各阶段 repair 检查和 NativeAudit 使用同一阶段绝对截止；原 repair 闭包的大内部期限不限制后续分叉，局部检查抛出 TimeoutError，不被 BudgetExpired 回退吞掉。任一 128/64 步不足即 NOT_COMPLETE，停止后续块，零重试。

整块外层硬限 185 秒仅作总保护。70+1+3×35=176 秒，另有 9 秒用于阶段衔接和票据写入；每个阶段开始前必须容纳其完整预算，并至少留 1 秒外层清理空间。局部截止不与总保护重合。经济事件仍必须独立审计完成在其 1 秒边界内，迟到结果不进入候选。

本次独立运行全部 22 块，不拼接旧 attempt 的部分结果。旧失败、费用与回收材料保留原身份。

COMMON 22 票据只借记共同前缀和经济生成一次；BRANCH 66 票据分别借记后续搜索。候选在分叉中复用不再生成；每个输出票据的后审计各自记录实际复算费用。总计 88 搜索票据、88 后审计票据及 11 静态数据准入票据。

| 票据 | 严格搜索请求 | 在线独立请求 | 后审计严格请求 | 后审计独立请求 | 状态上限 |
|---|---:|---:|---:|---:|---:|
| COMMON | 6,000,000 | 16,000 | 15,000 | 15,000 | 150 |
| 每个 BRANCH | 3,000,000 | 7,000 | 7,000 | 7,000 | 70 |

每搜索票据另留 100 次 closing 严格请求。共享 LOAD 上限 20,000 严格、2,000 独立请求。合计请求池：prep 20,000、core 330,000,000、post/closing 800,800、independent 1,608,000；总上限 332,428,800，前向 0。这些是硬上限，实际费用按 producer 票据重建。

阶段最多 4,500 秒：资格 60、shell 4,330、回收 80、关账 30。worker 4,300 秒内，22×185=4,070 秒块保护，另预留后审计 100 秒、装载 60 秒、衔接和记账 70 秒。全局额外保留 500 秒收尾。编译原生模块后执行既有人工资格检查。单 CPU、无 GPU、无权重、无训练；不读取确认几何，不生成客户实例。

## 判定和输出

`probe/summary.json` 完整性需 22/22 块、66/66 分叉、完整后审计及费用 PASS。`comparisons` 提供 ARCHIVE_ONLY−RESET_BOTH、BEST_ONLY−RESET_BOTH 和 BEST_MINUS_ARCHIVE；先种子内配对、再几何内平均、最后 11 几何等权。每个种子的几何均差另列。

ARCHIVE_ONLY/BEST_ONLY 候选须相对 RESET_BOTH 同时达到均差 ≥5 U、改善 ≥6/11 几何、两个种子宏均差均 >0、最差几何 ≥−25 U，且共同经济正收益覆盖 ≥4/11 几何。合格者选均差较大者，完全相同选 ARCHIVE_ONLY；均不合格为 STOP_MECHANISM。只有 COMPLETE 与 RUN_DEVELOPMENT 才向总控制器交付选定模式。

本阶段是 128→192 固定迭代的机制辨识，不是 60 秒性能比较。BEST_ONLY−ARCHIVE_ONLY 包含 best 阈值及奖励变化的后续效应；RESET_BOTH−BEST_ONLY 包含 current 回写引发的接受、奖励和路径变化。未把直接经济 gain 当作纯因果分解。

21 项无数据验收见 `local_acceptance.json`：冻结库实际 128 步轨迹、RNG/温度/权重、三分叉恢复、缓存、状态别名、反馈语义、迟到审计、固定步数超时、选版门槛和预算闭合均通过。人工验收不替代服务器原生编译、真实审计与阶段回收。
