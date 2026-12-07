# 第137轮执行与接续

对第131轮登记的42个开发父解，在0.12秒与0.8秒各比较未缓存和复用两臂。对每个父解交替时钟顺序，每种时钟内的臂顺序也按父解交替。两臂独立支付首层、第二层、一次直接候选严格Split及原模型验收和剩余时间双路线搜索。第一层或第二层完成时已到期则保留父解，严格验收超过绝对截止也不入选。事后独立审计与对第131轮参考巨巡回的核对在实时时钟外进行。

以第二层构图和原模型验收均及时完成为“图及时”，同时保留单独的构图及时数及严格改善入选数。门槛使用两个500客来源的全部预登记父解，0.12秒两来源及时率均不下降，至少一来源增加及时候选或提高母实例平均终值，且0.8秒两来源母实例平均终值均未下降。切换点与归档终态另表记录。

在逻辑CPU7交接后核对实时负载与现有进程。启动时使用新目录和新日志文件名。已启动时观察同一运行的逐父回执和退出码。

```powershell
$round = 'research/maskco_v2_20261203/round137'
$env:OPENBLAS_NUM_THREADS = '1'
$env:OMP_NUM_THREADS = '1'
$env:MKL_NUM_THREADS = '1'
python -B -X utf8 "$round/paid_graph_reuse.py" --cpu 7 --smoke --output "$round/smoke01" *> "$round/smoke01.log"
Set-Content -LiteralPath "$round/smoke01.exit.txt" -Value $LASTEXITCODE
python -B -X utf8 "$round/paid_graph_reuse.py" --cpu 7 --output "$round/actual01" *> "$round/actual01.log"
Set-Content -LiteralPath "$round/actual01.exit.txt" -Value $LASTEXITCODE
```

功能试验预期三父、12端点，正式验证预期42父、168端点。完成状态读取 `plan.json`、`summary.json`、逐父JSON和外层退出码。
