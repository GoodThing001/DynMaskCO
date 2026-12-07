# MASKCO 优化前项目基线

封存编号 `project_baseline_20261203`。北京时间 2026-12-03 14:33 开始取样。Git 分支为 `codex/o0cc-cal-phys`，提交为 `4c560e98bdf79c3f2e0baa7bdea6a6fffee87398`。封存起点的暂存区和已跟踪文件均无改动。文件副本还保存了本地未跟踪的有效研究脚本，以及 Git 忽略的模型、数据、结果和复现材料。

| 位置 | 内容 |
|---|---|
| `tree/` | 保持原目录结构的工作区文件快照，可直接读代码、数据、论文和结果 |
| `current-branch.bundle` | 当前分支的 Git 历史，可离线克隆 |
| `checkpoints/` | `f0_r0` 主检查点和 `f0_r1`、`f0_r2` 诊断检查点，各含权重、优化器状态与元数据 |
| `checkpoint-receipt.json` | 检查点字节数及与原冻结记录匹配的 SHA-256 |
| `HEAD.txt`、`branch.txt`、`git-status.txt` | 优化前的版本身份与工作区状态 |
| `copy.log`、`verify.log` | 工作区复制及核对结果 |

封存核验于北京时间 2026-12-03 14:39 完成。活动范围内复制 172,754 件文件，合计 21,511,997,093 字节。复查未发现文件缺失或大小、时间差异。Git 包离线克隆已返回上述提交。三个检查点共九件文件与原冻结记录的 SHA-256 一致。使用快照内资料在 Python 3.12.7、NumPy 1.26.4 复算，核对通过 1,248 个原统一比较端点，以及来源排名、配对差异与示例路线。

工作区快照范围包括 `C-VRP_Cold-chainVehicleRoutingProblem` 的活动树、`CC_Compare`、`MASKCO_code`、`research`、`results`、`tools` 和根级项目文档。旧版嵌套工作树、个人配置、凭据、可再建缓存和临时目录留在原位置。历史包 `C-VRP_Cold-chainVehicleRoutingProblem/archive/` 与 `MASKCO_code/workspace_assets/downloads/` 的下载包也沿用原位置。根级 `archive/p5_frozen_20261126/` 在本次快照内。原始对照仓库的当前代码保留在 `tree/`，其嵌套 Git 元数据留原位。该基线用于本地恢复。

## 回退步骤

优化不符合预期时，把封存基线恢复到一个新的目录，再决定怎样处理手中的优化稿。下面在 Windows PowerShell 执行，目标路径可替换为其他空目录。

```powershell
$baseline = 'D:/PyCharm_/MASKCO-Main/archive/project_baseline_20261203'
$target = 'D:/PyCharm_/MASKCO-Main_restore_20261203'
if (Test-Path -LiteralPath $target) { throw '请选择一个尚未存在的恢复目录' }
$branch = (Get-Content -LiteralPath (Join-Path $baseline 'branch.txt') -Raw).Trim()
$expected = (Get-Content -LiteralPath (Join-Path $baseline 'HEAD.txt') -Raw).Trim()
git clone --branch $branch (Join-Path $baseline 'current-branch.bundle') $target
if ($LASTEXITCODE -ne 0) { throw 'Git 历史恢复失败' }
robocopy (Join-Path $baseline 'tree') $target /E /XJ /COPY:DAT /DCOPY:T /R:1 /W:1
if ($LASTEXITCODE -ge 8) { throw '工作区文件恢复失败' }
$actual = (git -C $target rev-parse HEAD).Trim()
if ($actual -ne $expected) { throw '恢复的 Git 提交不匹配' }
git -C $target status --short --branch
```

恢复后的 Git 工作区会重新显示当时就存在的未跟踪研究文件。模型文件始终可以从封存包的 `checkpoints/` 单独恢复。调用需要检查点目录的脚本时，可直接传入对应 `f0_r*` 目录，或把该目录复制到独立实验环境。早期服务器调度脚本仍记录原 Linux 目录，迁移到新环境时应在实验配置副本中指定实际路径。

## 阅读与复现入口

以下链接均指向封存版文件。

| 内容 | 入口 |
|---|---|
| 工程总览 | [工作区导航](tree/工作区导航.md)、[项目当前状态](tree/C-VRP_Cold-chainVehicleRoutingProblem/项目当前状态.md) |
| 论文现行版本与方法冻结 | [论文入口](tree/research/paper_preparation_20261023/manuscript_cie_20261130/README.md)、[冻结定义](tree/research/paper_preparation_20261023/manuscript_cie_20261130/METHOD_FREEZE.md) |
| 经济目标及基本命令 | [静态净效益脚本说明](tree/C-VRP_Cold-chainVehicleRoutingProblem/scripts/static_profit/README.md) |
| 冻结求解代码与证据 | [锁版说明](tree/research/paper_preparation_20261023/bottleneck_plan/maskco_perishable_external_20261119/reserved_validation/locked_method.json)、[同期四臂结果与同目录代码](tree/research/paper_preparation_20261023/bottleneck_plan/supplementary_20261127/factorial_confirm01/RESULTS.md) |
| 论文结果的样本、批次与数据位置 | [证据映射](tree/research/paper_preparation_20261023/manuscript_cie_20261130/reproducibility/EVIDENCE_MAP.md)、[补充实验汇总](tree/research/paper_preparation_20261023/bottleneck_plan/supplementary_20261127/FINAL_REPORT.md) |
| 经典任务与对照 | [P5-V2 标准 VRP 结果](tree/research/paper_preparation_20261023/bottleneck_plan/final_paper_experiments/P5_standard_vrp_v2/FINAL_REPORT_V2.md)、[对比方法入口](tree/CC_Compare/README.md) |
| 运行环境 | [CPU 依赖](tree/C-VRP_Cold-chainVehicleRoutingProblem/requirements.txt)、[GPU 重复评估环境与资源记录](tree/C-VRP_Cold-chainVehicleRoutingProblem/results/static_delivery/fixed_adapt_repeat03_20261022/RESULTS.md) |

主方法为 MaskCO–OrderSplit，使用 `ORDER_SPLIT / f0_r0 / seed 2000 / 1440 步`。主任务是百客静态冷链净效益最大化，使用原锁定的数据角色和严格评价器。论文统计可在有 NumPy 的本地环境执行下列复算，无需开启 GPU 或启动训练。

```powershell
Set-Location -LiteralPath (Join-Path $baseline 'tree')
python -B -X utf8 'research/paper_preparation_20261023/manuscript_cie_20261130/reproducibility/verify_data.py'
```

正式求解的复现由原实验协议约束，包括 Linux 原生扩展、CUDA/JAX 环境、单物理核和 60 秒墙钟预算。备份保存既有环境记录与原结果，时间敏感的求解比较须沿用对应批次协议。
