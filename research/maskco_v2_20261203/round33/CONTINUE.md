# 原生插位残差留日试验

对应 Arbor n40。固定十个开发配送日、240 个原生插位上下文，检查点为原生 f0_r0。采集用距离热图重放原生贪心与 regret 修复。隔离的 C++ 诊断记录全部容量允许的槽位，Windows 原始配送日严格评价器逐槽复算后锁定标签。冻结热图在标签锁定后生成。

采集协议见 `collect_protocol.md`，冻结热图协议见 `heat_PROTOCOL.md`，留日训练和重放协议见 `fit_PROTOCOL.md`。输入以 `pool_id` 连接，每条候选以原生路线编号和零基插入位置识别。严格不可行候选保留在候选池中，收益标签为空。距离保护、单客成车与原生回退在每种评分策略中相同。

```powershell
python -B -X utf8 research/maskco_v2_20261203/round33/slot_corpus.py research/maskco_v2_20261203/round33/collect_data01 research/maskco_v2_20261203/round33/labels01
python -B -X utf8 research/maskco_v2_20261203/round33/slot_corpus.py research/maskco_v2_20261203/round33/labels01 research/maskco_v2_20261203/round33/corpus01 --heat research/maskco_v2_20261203/round33/heat_bank01/heatmaps.npz
```

首条命令校对原生和原始实例路线价值、可行性及标签。第二条命令将锁定标签与冻结热图连接，生成留日训练输入。每次执行使用新输出目录。开发结果以完整离线重放为准，完整重建和60秒实验依据预定门槛决定。

2026-12-05 北京时间 09:03，原生 C++ 复现已使用工作站 WinLibs GCC 11.5.0 完成。80 次重建、240 个上下文、25,582 槽位全部回收并通过原始实例复算。Windows 原生编译产物与诊断副本位于 `collect_data01/native_build/`。服务端 SSH 未完成握手，本轮采集与热图均在本机执行。冻结热图和训练串联到现有会话 55925，先检查 `heat_bank01/metadata.json`、`corpus01/summary.json` 和 `lodo01/results.json` 决定从哪个阶段恢复。

```powershell
python -B -X utf8 research/maskco_v2_20261203/round33/heat_local.py --cpu 5 --output research/maskco_v2_20261203/round33/heat_bank01
python -B -X utf8 research/maskco_v2_20261203/round33/fit_slots.py --source research/maskco_v2_20261203/round33/corpus01 --output research/maskco_v2_20261203/round33/lodo01
```
