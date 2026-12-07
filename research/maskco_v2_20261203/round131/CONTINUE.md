# 第131轮执行与接续

本轮恢复第125轮登记的42个开发父解。第2层未合并块保留首层变体顺序和参考值，两臂都采用这一规范顺序。未缓存臂从头运行第118轮精确预筛构图，复用臂保留原前缀、后缀、等待上界和正向变体边记录，仅给新合并块相关的有向边精确重新定价。第125轮原始旋转顺序的终点用于描述对照。

实时检查已有进程与逻辑CPU负载，使用逻辑CPU7。以下需要各自使用新目录和新日志文件名。已经启动时，跟踪同一输出目录里的 `plan.json`、逐父回执和外层退出码。

```powershell
$round = 'research/maskco_v2_20261203/round131'
$env:OPENBLAS_NUM_THREADS = '1'
$env:OMP_NUM_THREADS = '1'
$env:MKL_NUM_THREADS = '1'
python -B -X utf8 "$round/reuse_hierarchy.py" --cpu 7 --smoke --output "$round/smoke01" *> "$round/smoke01.log"
Set-Content -LiteralPath "$round/smoke01.exit.txt" -Value $LASTEXITCODE
python -B -X utf8 "$round/reuse_hierarchy.py" --cpu 7 --output "$round/actual01" *> "$round/actual01.log"
Set-Content -LiteralPath "$round/actual01.exit.txt" -Value $LASTEXITCODE
```

每个父解交替进行三次二层构图，以父解三次中位耗时计算配对降幅。每臂最终以原模型独立严格重算一次。`summary.json` 记载按来源与父解来源整理的耗时、逐边等价、旧终点对应关系和预先定义的门槛结果。
