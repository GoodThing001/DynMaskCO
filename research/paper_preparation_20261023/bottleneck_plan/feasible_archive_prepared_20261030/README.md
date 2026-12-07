# 完整可行解质量与多样性档案

**PREPARED_NOT_AUTHORIZED**。2026-10-30完成本地独立实现与无真实数据回归。唯一方案为容量4，B/Q/M/M-D/冻结ALNS五臂；60项矩阵、8次接入、明确整数预算和一次授权后的连续执行/回收入口均已准备。本轮未登记、预留或启用数值额度。

## 文件

|内容|入口|
|---|---|
|唯一算法、名次、随机流及原B退化规则|[算法规格.md](算法规格.md)|
|独立档案、实际worker、持久化、连续运输及算术报告|[src](src)|
|实际无数据接口测试与记录|[tests/test_feasible_archive.py](tests/test_feasible_archive.py)、[regression/test.log](regression/test.log)、[regression/summary.json](regression/summary.json)|
|具体冻结检查点、条件和所有单元配置|[execution_DRAFT.json](execution_DRAFT.json)|
|未启用矩阵和8次接入清单|[matrix_60_DRAFT.csv](matrix_60_DRAFT.csv)、[integration_8_DRAFT.json](integration_8_DRAFT.json)|
|未启用权限|[scope_DRAFT.json](scope_DRAFT.json)|
|预算上限、公式与逐文件见证|[预算申请_DRAFT.md](预算申请_DRAFT.md)、[budget_evidence.json](budget_evidence.json)|
|历史及本专项账|[历史成本与冻结边界.md](历史成本与冻结边界.md)、[project_history_references.json](project_history_references.json)、[campaign_ledger_TEMPLATE.json](campaign_ledger_TEMPLATE.json)、[preparation_accounting.json](preparation_accounting.json)|
|后续连续执行、退出、回收及恢复边界|[连续执行与回收合同.md](连续执行与回收合同.md)|
|可直接使用的一次性授权文本及完整命令|[后续一次性授权指令.txt](后续一次性授权指令.txt)|

## 锁定内容

四个fold0/train实例r101、r201、rc101、rc201；main_Product1、品质0.8、名义货值；搜索种子5100/5101/5102，组内五臂按区组序号循环移位，各60秒、外层75秒。Q/M/M-D源解流为搜索种子+100000，单成员不抽样；移除流保持原搜索种子。

检查点为repeat02的f0_r0、训练根2000、唯一1440终点，确切路径和既有身份见execution_DRAFT.json：metadata `ee7b83ba1deeb89bbb77b075d187a984c21b10d8a1e6e9c3bfde6effab0f726c`，weights `d844bbe34d8bba0f13c69dba0d0ccbcfc3cb50dbb3f33b641fe260d8ba6f17c7`。本轮没有读取权重数组或探测远端可用性；该确认属于未来获准后的实际预检和加载。

申请训练/拟合/新训练检查点0、接入8次、搜索60次/3600秒；总请求保护1,205,000,000，前向600,000，累计端到端14,400秒。所有请求池、各臂单元限制和阶段时间均已写为具体整数。准备已观测墙钟与初始计时不确定区间分列，按保守上界从累计实施及端到端中扣账，不退款；审批暂停单列。请求上限是保护，不保证完成。

## 工程验收与边界

无数据回归使用符号路线和假计数器，覆盖容量1最好解/候选/移除流等价、车辆置换与方向、最好解保护、名次和平分、共同审计政策、迟到拒绝、实际分池及子进程剩余额度、非零退出阻断、首次创建/进度更新/追加、已完成槽位拒绝重跑、实际w/manifest collector、LF job、真实JSON结构、算术报告及授权前拒绝。原算法全套测试和旧接入均未重跑。

未来资源身份在唯一准入后记录，当前runtime为null。远端部署、依赖/入口非数值预检、四上下文8次真实等价、60项比较及独立审计都包含在同一后续申请中；当前未执行，不是已通过的数值验证。

终端序列attempt06保持数值STOP及整体NOT_COMPLETE；本轮没有回收其远端原件。前瞻失败分账和旧r201逐重建缺口继续未知。METHOD_FINAL、12终点、16/5/4/4、旧STOP及六个冻结对比不变，正式测试、outer-test、CPU资格、108项关闭，监控PAUSED，无提交推送。

**本轮真实实例数值读取、权重加载、前向、训练、拟合、完整重建、路线评价、搜索、性能测试、远端连接均为0。** 工程实施和无数据测试时间见preparation_accounting.json。
