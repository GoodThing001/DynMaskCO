# FRAGMENT_RELOC_20261112 — 有界片段跨路线经济重分配

状态 `PENDING_APPROVAL`。本目录是新一轮研究专项的准备与申请包。旧 DEPOT_COVER_20261111 已 STOP，不重启、不补跑、不转用旧余额。获批前不连接实验服务器、不加载权重、不评价真实路线、不生成真实问题候选、不训练、不启动性能实验。

## 文件

| 文件 | 说明 |
|---|---|
| [证据诊断.md](证据诊断.md) | 只读归档证据诊断、单一主线选择、三个有先后条件的候选假设、失效条件 |
| [机制与文献定位.md](机制与文献定位.md) | 数学定义、与已有方法的确切差异、关键文献、证据边界 |
| [执行计划与总预算申请.md](执行计划与总预算申请.md) | 五臂矩阵、种子、门槛、墙钟、请求池、唯一入口与工具参数 |
| [budget_request.json](budget_request.json) | 机器预算（总保护 85,560 秒、互斥请求池）|
| [EXEC_TOOL_REQUEST.json](EXEC_TOOL_REQUEST.json) | 唯一入口工具参数（默认禁用）|
| [fragment_reloc.py](fragment_reloc.py) | 核心参考实现（只读，无真实路线/权重/服务器）|
| [make_matrix.py](make_matrix.py) | 只读生成并校验预注册矩阵 CSV（matrix_dev01/dev02/confirm.csv）|
| [verify_budget.py](verify_budget.py) | 预算与矩阵自洽审计（wall_s、worker、请求池、矩阵行数）|
| [stage_report.py](stage_report.py) | 锁定的业务门槛与分支决策（decide）|
| [check_local.py](check_local.py) | 无数据接口验收，12 项用例，本地已通过 |
| [dispatch.py](dispatch.py) | 默认禁用的唯一入口（无批准词时拒绝一切动作）|
| [preparation_close.json](preparation_close.json) | 首轮准备保守借记 900 秒，只计一次 |

## 继承的闭合状态

- DEPOT_COVER_20261111 dev01：355/355、COMPLETE / STOP_FIXED_RECIPE；新增联合覆盖与单接收接受动作均为 0。
- 总研究目标未达成；旧批准词 `APPROVE_DEPOT_COVER_20261111` 与旧账面余额不构成新授权。
- 冻结业务口径、历史负结果、新几何隔离与全部 STOP 保持。

## 待用户审批

一个具体的新总预算申请（见[执行计划与总预算申请.md](执行计划与总预算申请.md)）。获批后在新预算与候选范围内连续推进，不逐轮等待转发。
