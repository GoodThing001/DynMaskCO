# 三路线轮换的全时验证

四秒功能区组 `smoke01` 已完成，两个端点和268次独立复算通过。完整18端点作业 `actual01` 已完成，固定计算核5与7，全部子进程退出0。原计划、区组日志、独立审计及最终回执保留于原输出目录。完整矩阵的原执行：

```powershell
python -B -X utf8 research/maskco_v2_20261203/round68/actual_cycles.py --output research/maskco_v2_20261203/round68/actual01
```

原作业在结束时对保存状态复算9,340次，`actual01/summary.json` 是完整汇总。按母平均后三种子对照，另外追踪纯ALNS交接、单客交接和三路线本身的差额。完整结果见 `RESULTS.md`。
