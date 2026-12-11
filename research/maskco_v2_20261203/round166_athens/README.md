# 雅典配送实验复现

从项目根目录运行。实验采用雅典原始九日订单和道路矩阵。Windows x64 已有本轮内核，原始结果可直接复算。[数据原包](../round165/data_scope/original/athens_15310106.zip) · [数据发布页](https://zenodo.org/records/15310106) · [实验设计与参数来源](PROTOCOL.md) · [结果](RESULTS.md)

```powershell
$r = 'research/maskco_v2_20261203/round166_athens'
python -B -X utf8 "$r/capacity_report.py"
python -B -X utf8 "$r/report.py"
python -B -X utf8 "$r/figure.py"
python -B -X utf8 "$r/temperature/analyze.py"
```

在新的实验副本内求解时，保留项目源码目录结构、原始数据包与冻结的模型配置。主批和 OR-Tools 批分别向本轮目录下的 `paired01`、`or01` 写入逐次结果。已有同名运行会跳过。复跑到另一个空目录可使用下列命令。

```powershell
python -B -X utf8 "$r/benchmark.py" --original-v2 --cpus 0 2 4 --output "$r/paired_repeat"
python -B -X utf8 "$r/or_comparison.py" --cpu 6 --ortools-site 'D:/AA_Py/A_Anaconda/envs/cc_ortools/Lib/site-packages' --output "$r/or_repeat"
```

`--original-v2` 复现第166轮的车数处理。省略该参数时，雅典主比较与通用道路求解入口均采用第167轮的超限恢复，雅典主比较默认写至第167轮的 `traffic_panel`。仅运行第 9 天独立验证或九日四车配对，可直接使用[四车实验入口](../round167_fleet_repair/run.py)与[结果和复现命令](../round167_fleet_repair/RESULTS.md)。

运行需要 Python、NumPy、pandas、openpyxl、psutil 和项目原有的 ALNS 环境。OR-Tools 固定为 9.11.4210，安装在当前解释器时可省略 `--ortools-site`。作图需要 matplotlib。逻辑核编号应在本机允许范围内，同一配送日与种子的两种方法在同一核依次求解。对应源码为[原始订单读取](data.py)、[道路和体积内核](kernel.py)、[主对照](benchmark.py)及[OR-Tools 对照](or_comparison.py)。[本轮硬件](resources.json)

装载消融单列 27 次运行。每个核负责的配送日与条件顺序见[补充登记](CAPACITY.md)，已完成的比较可从[逐日装载表](capacity_endpoints.csv)复核。将四组复跑到新目录可执行：

```powershell
foreach ($core in 6,0,2,4) {
    python -B -X utf8 "$r/capacity_ablation.py" --cpu $core --output "$r/capacity_repeat"
}
```

主批输出保存开局、接受时刻、原始客户顺序和模型净效益。独立复算程序从压缩包重读四类矩阵和订单，另算离仓时刻并逐站验证每个接受车队。计时从构造起点到 60 秒。区组在同一台机器并行，短时原表复算与系统后台活动共享机器。报告中的车队数为各次运行提交的逐次改进，同一配送日的多次改进不增加样本量。

研究费率为每公里 1 U、每车每分钟制冷 0.0972 U、满品质每公斤 5/3 U。主比较的单次出车固定费为零。各车单独计时、计价，再求车队和。[冻结经济参数](../../../C-VRP_Cold-chainVehicleRoutingProblem/configs/static_delivery/publication_model_v1.json)

更换平台或编译器后可重新构建本轮专用库。Windows 使用项目中的 Zig 或已安装的 g++，Linux 使用 g++。

```powershell
$env:ZIG_GLOBAL_CACHE_DIR = Join-Path $env:TEMP 'maskco-zig-cache'
python -B -X utf8 "$r/kernel.py"
```

法国草莓温度通道及现场说明保存在[原始资料](temperature/source/)。已有文件可离线分析，重新获取公开原件使用 `python -B -X utf8 "$r/temperature/fetch.py"`。[温度数据集](https://doi.org/10.57745/OSN23F) · [货芯与空气逐段比较](temperature/RESULTS.md)
