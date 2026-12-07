# 第113轮实测接续

第113轮使用种子72320复验十个已准入物流开发日的200客投影。每个配送日使用同核同初解重跑原经济双路线臂和仅在双路线提前耗尽且剩余至少0.15秒时加入一次方向与匹配联合精修的候选臂。

4秒功能对照在 `smoke01` 完成，独立复算256次，最大目标差为0。原已知方向块父解的额外功能检查位于 `graph_smoke01.json`，复现严格增益11.478881 U，且检测到接受后继续搜索。

正式运行登记于 `actual01/plan.json`，固定逻辑核为3和5。20个端点、独立复算及两条计算道已全部完成并退出0，结果见 `RESULTS.md`、`actual01/summary.json` 和 `actual01/complete.json`。完整执行命令如下。

```powershell
python -B -X utf8 research/maskco_v2_20261203/round113/actual_graph.py --output research/maskco_v2_20261203/round113/actual01
```
