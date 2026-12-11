
## 最终核验（2026-12-11 20:36）

| 项 | 值 |
|----|----|
| 发布前 HEAD 树 | 185,774 文件（`7deb84fd`） |
| 补充 0 | `PUBLISH_EXTRA_20261211.md` + `.gitattributes`（`caf9d3ba`） |
| 补充 A | 16,363 文件 / 4,209.6 MiB（`2d71a720`） |
| 补充 B | staged 4,179 / 721.4 MiB（`e11cdf1d`；清单 4,686，507 条位于嵌套 worktree，被 git 拒绝暂存） |
| 补充 C | 12,459 文件 / 553.2 MiB（`fed44f57`） |
| **发布后 HEAD 树** | **218,776 文件**（较基线 +33,002） |
| 本地仍独有 | 2,068 文件 = 权重/缓存 npz 1,382 + json 346 + gz 139 + pt 99 + pkl 46 + 其他；其中 >95 MiB 归档 15 件（11.9 GiB）、权重 1,527 件（1.12 GiB，服务器 `_weights_20261208/`）、嵌入 worktree 490 件、`CON` 设备名占位 |

排除口径同 `tools/publish_extra_20261211.sh` 的 `excluded` 统计：`oversize>95MiB 15`、`weights 1527`、`vscode 9`、`junk 267`。

> 工作树说明：本地工作树中另有 62,507 条已发布路径不存在（此前提炼时删除的本地重副本：`bottleneck_plan` 28,012、`C-VRP_.../archive/cc_compare_reorganization_20261021` 24,869、`results/static_delivery` 6,820、`CC_Compare/results/ten_methods_20261021` 2,207 等），它们在 GitHub 上完整保留；**不得**对其执行 `git commit -a` / `git add -A`，否则会从仓库删除这些历史文件。
