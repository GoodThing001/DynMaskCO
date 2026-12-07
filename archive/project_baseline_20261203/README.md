# MASKCO 优化前项目基线（副本已清理）

封存编号 `project_baseline_20261203`。取样时间：北京时间 2026-12-03 14:33，Git 分支 `codex/o0cc-cal-phys`，提交 `4c560e98bdf79c3f2e0baa7bdea6a6fffee87398`。

## 2026-12-08 状态

按用户决定，整仓副本已删除，本目录仅保留基线身份与本机 v1 检查点：

| 位置 | 状态 | 说明 |
|---|---|---|
| `tree/` | **已删除**（19.81 GiB，172,754 文件） | 与提交 `4c560e98` 对应的整仓文件副本；等价内容已在 GitHub 仓库 `GoodThing001/DynMaskCO` 对应提交中 |
| `current-branch.bundle` | **已删除**（378,391,409 字节） | 当前分支离线 Git 历史 |
| `checkpoints/` | 保留（9 件，536,720,259 字节） | `f0_r0` 主检查点与 `f0_r1`、`f0_r2` 诊断检查点，各含 `weights.npz`、`optimizer.npz`、`checkpoint.json` |
| `checkpoint-receipt.json` | 保留 | 检查点字节数与 SHA-256 记录；`f0_r0` = seed 2000、1440 步 |
| `HEAD.txt`、`branch.txt`、`git-status.txt`、`copy.log`、`verify.log` | 保留 | 优化前版本身份与复制核验记录 |

复现基线代码与数据：从 GitHub 取该提交的树，或在服务器 `/home/hzeng/project/MASKCO-Main/_weights_20261208/` 取权重与检查点副本。
分类检索与恢复入口见仓库根目录 `RECOVERY_INDEX_20261208.txt`。
