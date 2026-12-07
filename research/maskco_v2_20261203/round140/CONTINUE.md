# 第140轮执行与接续

第140轮在原500客五个GH母、三个XTW母上比较连续ALNS、10秒原解重启和10秒加入严格二层图后重启。三臂采用种子72707，末段共同沿用目前最强二层构图。原预算、共享前段、分支及门槛见 `PROTOCOL.md`。

以下命令在协调器确认所需计算核释放、实时资源通过后执行。短程功能测试覆盖一个GH母和一个XTW母，4秒三臂。正式矩阵24端点。正式核分配以运行时协调为准。

```powershell
python -B -X utf8 research/maskco_v2_20261203/round140/actual_early.py --cpus 3 --smoke --output research/maskco_v2_20261203/round140/smoke01
python -B -X utf8 research/maskco_v2_20261203/round140/actual_early.py --cpus 1 3 5 --output research/maskco_v2_20261203/round140/actual01
```

`smoke01` 于逻辑CPU3完成，控制进程退出，工作道退出0。两个来源的三臂均完成实际4秒，846次原任务独立复算最大目标差为0。GH和XTW的早期图均在1秒后启动，在1.110和1.171秒入选，然后从相同严格路线初始化重启（1.117和1.180秒）。六端点均只有一个初始化事件，末段六个图候选全部及时。最迟入选3.989秒，10次晚尾段精评均排除。短程全批44.736秒，预热11.165秒。

正式矩阵尚未启动。资源释放后使用上述第二条命令和空的 `actual01` 路径。各矩阵的原计划含进程与资源，逐核日志和退出码、每母回执与完整严格轨迹各自留存。总复算完成后读取 `summary.json` 及 `complete.json`。
