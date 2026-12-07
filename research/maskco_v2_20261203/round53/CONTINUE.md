# 实际完整预算规模开发试验

四个短功能区组已完成，smoke01退出0、12端点、2056次保存状态及终值审计通过。第五十二轮完成且CPU5/7可用后，已启动完整 `actual01`。全部ALNS前段实际重跑，原共同初解在各区组内复用。

短功能执行命令：

```powershell
python -B -X utf8 research/maskco_v2_20261203/round53/actual_online.py --smoke --cpu 7 --output research/maskco_v2_20261203/round53/smoke01
```

完整六区组18端点的原执行命令：

```powershell
python -B -X utf8 research/maskco_v2_20261203/round53/actual_online.py --output research/maskco_v2_20261203/round53/actual01
```

批处理结束后读取结果进行独立原始实例审计并保存summary。完整回执是 `actual01/complete.json`，计划与已启动PID位于 `actual01/plan.json`。各区组有log、exit、plan及三臂JSON。通过同一输出目录及已保存进程状态跟进。
