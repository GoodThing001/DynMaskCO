# 当前搜索解经济重优化执行

批准：APPROVE_CURRENT_STATE_ECONOMIC_20261117。总预算18,000秒，2026-11-17 05:20:09 UTC起计，绝对截止10:20:09 UTC（北京时间18:20:09）。

`authorization.json`为当前授权，`preflight.json`为正式启动准入。原研究方案及预算申请保留提交时状态。无数据验收记录与真实结果分开保存。

独立本地`dispatch.py`负责A 22块、132票据及条件B 99单元，各阶段至多提交一次。按`launcher.json`中的PID与创建时刻核验控制器身份。只观察同一控制器和远端作业，禁止再次执行`launch.ps1`或`dispatch.py`。观察中断不构成重提依据。

A远端：`/home/hzeng/project/MASKCO-Main/_current_state_A_20261117`，tmux `maskco_current_state_A_20261117`。

B远端：`/home/hzeng/project/MASKCO-Main/_current_state_B_20261117`，tmux `maskco_current_state_B_20261117`。仅A完整且全部门槛通过后提交。

真实阶段证据：各阶段`launch_intent.json`、`delivery_close.json`、`RECOVERY.json`、`summary.json`及`recovered/outputs/`。总收口：`campaign_close.json`、`RESULTS.md`。准备验收存于`qualification_attempt*.json`及`acceptance_evidence.json`，不计为科学结果。

报告须区分完整交付、业务门槛和科学结论。A报告G−R、L−G、L−R及局部注入覆盖；B报告L−ALNS、L−R及R−ALNS。按几何等权列均差、改善数、最差几何和逐种子结果，并列请求分类、CPU与墙钟。保留历史失败费用；未启动阶段NOT_RUN，缺证据UNKNOWN/NOT_COMPLETE。

从配对表补充B最差单块与几何整簇bootstrap描述区间；从A终态补充current/best差、局部注入后最终best贡献、迭代和CPU。仅分析已产生结果，不重跑数值。

C未授权，正式测试关闭，METHOD_FINAL=False。触发停止条件不追加候选、不改门槛、不重试数值。最终汇报一次后写`reported_once.json`，停止本次跟进。
