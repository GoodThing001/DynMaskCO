# dev01 回收、审计与分析清单

工作器退出后按此清单执行，确保不多算、不漏算、不把工程完成当研究成功。

## 1. 回收前

- 确认同一作业已退出：`observe-existing` 返回 `exit != null` 且 `tmux_alive == false`。
- 若仍运行或观察中断：只查同一作业，不停原作业、不重提。
- 记录 `elapsed_s`、`ledger.complete`、`run.exit`。

## 2. 回收

- `recover-existing --phase dev01`：封包、下载、SHA 核验、独立费用重建。
- 检查 `RECOVERY.json`：`status=PASS`、`worker_exit`、`members`、`verified_members`。
- 检查 `accounting_reconstruction.json`：`status=PASS`，记录数 = 1 加载 + 11 数据准入 + 355 search + 355 post = 722。
- 若审计或费用缺失：整体记 `NOT_COMPLETE`，保存首错与实际失败费用，不启动后续阶段。

## 3. 阶段判定（stage_report.close 产物）

读 `dev01/summary.json`：

- `status`：`COMPLETE` / `NOT_COMPLETE`
- `decision`：`LOCK_H1_FOR_CONFIRM` / `RUN_H2` / `STOP_FIXED_RECIPE` / `NOT_COMPLETE`
- `valid` 是否 = 355；`worker_exit` 是否 0；`accounting` 是否 PASS
- `checks`：alns / c60 / labelled / ablation / transport / old_geometries
- `accept_geometries`、`mechanism_accepts{retained_accepts, dual_accepts}`

## 4. 逐几何与机制表

读 `dev01/paired_by_geometry.csv`（几何等权）与 `paired_by_seed.csv` / `paired_by_case.csv`：

- 对 ALNS / C60 / LABELLED / ABLATION 的几何均差、改善几何数、最差几何、95% 描述区间。
- 对 LABELLED 的往返仓里程差、品质/距离/制冷分解。
- 读 `dev01/mechanism.csv`：逐几何 `donor_complete` / `donor_feasible_cover` / `donor_no_feasible_cover` / `residual_infeasible` / `fragment_time_cut` / `cell_domain_remaining_insufficient` / `fragment_size_*_checked` / `multi?`。
- 读 `summary["accept_geometries"]` 与 `mechanism_accepts`：确认 H1（retained_source 非 dual）接受是否真实存在；若 0 接受，跨臂正均值不得归因于新机制。

## 5. 分支（授权 §2）

- dev01 全部业务门槛通过且技术证据完整 → `LOCK_H1_FOR_CONFIRM`，进入一次 confirm。
- dev01 技术证据完整但任一业务门槛未过 → `RUN_H2`，按 `H2参数范围与选择依据.md` 用 dev01 完整证据锁定 H2 配置，重跑本地验收后启动 dev02。
- 工程失败/资源或请求触限/审计或费用缺失 → 停止数值链并回收，不转 H2。
- 预算不足容纳完整下一阶段 → 如实交付未达成与预算受限，不硬挤。

## 6. 报告

`dev01/RESULTS.md` 必含：

- 首行状态：数值 COMPLETE / NOT_COMPLETE + 业务判定 + 总目标未达成。
- 同批比较：先 ALNS/C60/LABELLED/ABLATION 60 秒端点，再品质/距离/制冷/车辆/往返仓与客户间里程分解。
- 机制：接受的片段长度/残余保留/改变接收数/增益；若 0 接受，明确说明跨臂差值不归因于新步骤。
- 审计、费用、回收、资源、请求池用量、实耗与累计账。
- 边界：新几何确认未运行则总目标中的稳定优势仍无证据；预训练重叠 UNKNOWN。
- 原 STOP、METHOD_FINAL、12 终点、基础 16/5/4/4 保持；正式测试/统一比较/周期监控/提交推送关闭。
