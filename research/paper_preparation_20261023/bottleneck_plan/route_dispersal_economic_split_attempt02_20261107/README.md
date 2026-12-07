# 整车客户分流 attempt02

本批继承 attempt01 首项 C 的原搜索结果，只补做一次独立后处理审计。旧失败 M 保留原件和费用；本批从原初始条件执行 M 一次，再按锁定顺序执行剩余 302 项。304 个有效槽位对应累计最多 305 次搜索启动。

阶段 A 直接继承 `route_dispersal_economic_split_20261107/stage_a/summary.json`。研究配方、矩阵、检查点和判定规则保持原定义。数值入口仅为 `runtime/canonical_split_execute.py run`；远端唯一工作器为 `runtime/canonical_split_entry.py`。

本批计数使用剩余额度。历史费用在 `plan_DISABLED.json` 的 `history` 中逐记录列明，并在报告时与原件重新核对。独立复算总保护为 16,000,000 次，旧阶段 A 与失败 M 均占用该总池。历史活动 1,529.7660575 秒只扣一次，新的活动从 `preparation_accounting.json` 的本地单调时钟起点连续计入。

本地人工验收范围：八次触发边界、C 继承审计、剩余额度及父子预算、304 槽位与 305 启动映射、自有工作器异常退出后的单次回收。远端资源、原数据和检查点仍需数值启动前资格核对。
