# P5 / P5-V2 实验冻结归档（2026-11-26）

> 归档目录：`D:\PyCharm_\MASKCO-Main\archive\p5_frozen_20261126\`（仓库外，不进 git）
> 归档包：`P5_P5V2_FROZEN_20261126.tar.gz`（11,680,906 字节 ≈ 11.68 MB）
> 归档包 SHA256：`94067dc538d2c70f2a5be0d1a36f4d40d81e4af207d5fa64b632654d68ecd0cb`
> 清单 SHA256：`060ecdfeabda0bf3fdde39da402d78c2d2c40ae14de1c64629e563a163e7b61e`
> 解包自校验：`VERIFY_RESULT.json` — 26,282 文件、0 缺失、0 不符

## 1. 冻结声明

- **P5（标准任务 V1）与 P5-V2（源码纠错、机制恢复、公平性审计、受控复验）实验终止迭代**：
  不再新增端点、不补跑、不调参、不换绑定、不删例、不重训。
- 冻结对象为下面两棵完整目录树（源码 / 协议 / 审计证据 / 端点 / 逐端点日志 / 表 / 图 / 清单）。
- 未改动且继续冻结：P0–P4 冷链实验与结果、锁版 ORDER_SPLIT 求解器（89 个文件 SHA 已核验一致）、
  `f0_r0` 检查点、P5-V1 的 `P5_预登记.md` 与全部 `results_*`、32 个 FLEET_PRICE 封存实例。

## 2. 清点（逐文件 SHA256 见 `MANIFEST.json` / `INDEX.csv`）

| 目录树 | 文件数 | 字节 | 说明 |
|---|---:|---:|---|
| `P5_standard_vrp` | 14,560 | 38.46 MB | V1 原始实验（P5-A CVRP、P5-B VRPTW、外部方法批次） |
| `P5_standard_vrp_v2` | 11,722 | 38.46 MB | V2 修复与复验（含全部端点、逐端点日志与冻结通知） |
| **合计** | **26,282** | **76.92 MB** | 压缩后 11.68 MB |

V2 树主要子目录：`formal_results`（3,276 端点 + 3,276 日志 + 镜像）、`development_results`
（240 端点 + 日志 + 两批作废面板）、`external_results`（168 端点）、`diagnostics`（48 单元）、
`data`（官方实例与 BKS）、`tables`、`figures`、`scripts`、`configs`、`standard_vrp`（含 31 项测试）、
`audit`、`manifests`、`development`。

## 3. 端点台账（全部零失败、逐端点独立复算通过）

| 面板 | 端点 | 运行窗口（UTC） | 独立复算不一致 |
|---|---:|---|---:|
| 开发面板（5 版本 × 24 实例 × 2 种子） | 240 | 11-26 04:57–05:52 | 0 |
| 正式 CVRP（100 例 × 3 种子 × 6 组合） | 1,800 | 11-26 04:56–07:48 | 0 |
| 正式 VRPTW（56 例 × 3 种子 × 6 组合） | 1,008 | 11-26 04:57–07:03 | 0 |
| STD_NORM（156 例 × 3 种子） | 468 | 11-26 04:57–06:57 | 0 |
| 外部 PyVRP VRPTW | 168 | 02:17–02:22（40）+ 02:36–02:49（128 补跑） | 0 |
| 固定候选诊断 | 48 | 11-26 06:24–06:33 | 不适用（诊断） |

- 有效端点合计 **3,684**。外部批次第 1 批 8 个单元被运维脚本误杀（非求解失败），
  已用同一冻结工作器补跑，最终 168/168 AUDITED。
- **作废面板保留为缺陷证据**：`development_results/dev01_prefix_D6`（D6 试选阶段偏离）、
  `dev01_pre_D8`（D8 校准热图从未生效）；两者不参与任何汇总。

## 4. 主要结论（数值与统计文件一一对应，详见 `FINAL_REPORT_V2.md`）

1. V1 标准任务实现存在 D1–D5 行为缺陷与 F1–F5 编码偏离；修复过程中另发现并修正 V2 自身
   D6（试选缺距离选项、丢弃部分重构、SA 偏离）、D7（共同初解漏客致不可行）、
   D8（校准热图因硬编码 Windows 路径 + 静默回退**从未生效**）。
2. 机制恢复是主要增益来源：STD_FIX 相对仅修缺陷 **−4.14%**（43/48 单元）；完整机制相对冻结 V1 −3.82%。
3. 神经引导在标准目标下仍为负贡献（这次建立在正确实现上）：CVRP +1.09%、VRPTW +0.98%（p<0.01）；
   固定候选诊断显示校准把立即代价惩罚从 +4.80% 降到 +2.93%，仍未超过距离排序。
4. 输入编码对齐（STD_NORM）无可测效果（CVRP p=0.20、VRPTW p=0.87）。
5. 跨车 Split 在 CVRP 稳定有效（−0.41%）；插位保护在 CVRP 中性、VRPTW 略有害（+0.31%）。
6. 与外部基线的差距如实登记：CVRP Gap 6.3%/9.3%/10.3%（三个规模段，最优组合 ORDER_SPLIT_D）；
   同协议 PyVRP VRPTW 同 K 子集距离差仅 +0.67，本适配不是竞争性求解器。

## 5. 校验链

| 项 | 值 |
|---|---|
| git HEAD / 分支 / 远端 | `350e18f0ad4ea0361bea7f4088d8989672334aaf`（归档时）/ `codex/o0cc-cal-phys` / 同 SHA |
| 两树工作区状态 | 除 `logs/`、`out/`（运行产物）外无未提交改动 |
| 逐文件清单 | `MANIFEST.json`（26,282 行，sha256 + 字节数）；`INDEX.csv` |
| 归档包 | `P5_P5V2_FROZEN_20261126.tar.gz`，11,680,906 字节，SHA256 `94067dc5…cd0cb` |
| 解包自校验 | `VERIFY_RESULT.json`：26,282 文件、0 缺失、0 不符 |
| 冻结源核验 | `audit/frozen_identity_check.json`：89/89 SHA 一致、0 缺失 |
| 部署包核验 | `manifests/package_receipt.json`：22/22 与本地审计代码一致 |
| 远端收尾 | 无残留 runner/worker；全部产物（含 3,740 个逐端点日志）已下载；远端 `/tmp` 为易失分区，不依赖 |

## 6. 复现

- 代码：仓库 `research/paper_preparation_20261023/bottleneck_plan/final_paper_experiments/{P5_standard_vrp,P5_standard_vrp_v2}`；
  归档时的 HEAD 为 `350e18f0`，随后仅追加冻结通知与文档记录（不改实验内容）。
- 解释器/数据：`/home/hzeng/envs/MASKCO_env/bin/python`；数据 `_maskco_final_paper_p5/{cvrplib,solomon}`（只读）。
- 入口与顺序见 `P5_standard_vrp_v2/README.md`；测试 `python -B -m pytest standard_vrp/tests -q`（31 项）。
- 校验归档：解包后按 `MANIFEST.json` 逐文件比对；脚本 `P5_standard_vrp_v2/scripts/archive_verify.py`。

## 7. 已知限制与未完成项（本轮不再推进）

1. **内核效率**：V2 为 Python 内核，吞吐比锁版 C++ 低约两个数量级（60 s 内 epochs≈35、
   iterations≈700–1100）；C++ 内核适配未做，绝对成绩低估锁版机制潜力（版本间相对结论不受影响）。
2. **NDS VRPTW 未接入**：实现与权重仅在归档 legacy 树且目标为冷链净效益，登记 UNSUPPORTED；
   外部基线为 168 端点而非计划中的 336。
3. **非前瞻性**：正式面板此前已被观察一次，V2 属纠正性复验。
4. **git 体积**：开发/诊断的原始端点未入 git（交付工具 60 MB 体积守卫），完整保留在本归档包内。

## 8. 后续约束

- 不得重跑、覆盖、改参或重训；如需再迭代，必须新建目录与新身份（如 `P5_standard_vrp_v3`），
  重新登记协议与冻结清单，不得复用本轮身份。
- 校验时先核对归档包 SHA256（上表），再按 `MANIFEST.json` 逐文件比对；两者任一不符即视为归档损坏。
