# 发布补充说明（2026-12-11）

本次把 2026-12-08 首次整仓发布之后新增/从未进入 GitHub 的本地内容一并推送（共 3 个提交，A/B/C 三块）。
筛选口径：`tools/_publish_extra_list.txt` 逐文件生成，排除项如下。

## 未推送内容与原因

### 1. 超过 GitHub 单文件硬限制（>95 MiB，共 15 件，11.6 GiB）

- `research/maskco_v2_20261203/reproduction_20261211/release/DynMaskCO-CC_linux_deps.tar.gz` — 9666.5 MiB
- `research/maskco_v2_20261203/search_alignment_20261210/run01/n2821_74822.json.gz` — 217.1 MiB
- `research/maskco_v2_20261203/round142/deployment01/bundle.tar.gz` — 203.7 MiB
- `research/maskco_v2_20261203/reproduction_20261211/release/DynMaskCO-CC_source_data.tar.gz` — 195.7 MiB
- `research/maskco_v2_20261203/search_alignment_20261210/run01/n2821_74821.json.gz` — 194.7 MiB
- `C-VRP_Cold-chainVehicleRoutingProblem/comparisons/static_coldchain/archives/CaR-56b25c50209b.zip` — 183.2 MiB
- `research/maskco_v2_20261203/round33/collect_tools/zig/ziglang/zig.exe` — 160.3 MiB
- `research/maskco_v2_20261203/round142/deployment01/bundle/research/maskco_v2_20261203/round142/v1/f0_r0/optimizer.npz` — 146.0 MiB
- `archive/project_baseline_20261203/checkpoints/f0_r2/optimizer.npz` — 146.0 MiB
- `archive/project_baseline_20261203/checkpoints/f0_r1/optimizer.npz` — 146.0 MiB
- `archive/project_baseline_20261203/checkpoints/f0_r0/optimizer.npz` — 146.0 MiB
- `research/maskco_v2_20261203/search_alignment_20261210/run01/n8766_74821.json.gz` — 131.9 MiB
- `C-VRP_Cold-chainVehicleRoutingProblem/research/p2_c_hgeom_01_20261020/synthetic_artifacts/regression_r1/mapped/synthetic_mapping.bin` — 128.0 MiB
- `research/maskco_v2_20261203/search_alignment_20261210/run01/n8766_74822.json.gz` — 127.5 MiB
- `research/maskco_v2_20261203/round33/collect_tools/winlibs/gcc-11.5.0.7z` — 100.0 MiB

### 2. 模型权重/检查点（*.npz,*.ckpt,*.pt,*.pth,*.onnx,*.pkl，共 1531 件，1.7 GiB）
权重不进入代码库：已备份在 5090 `_weights_20261208/`（334 文件，含 locked `f0_r0/f0_r1/f0_r2` 的 weights.npz+optimizer.npz 与全部对比方法检查点），
清单见 `tools/_weights_upload_manifest.json`。

### 3. 临时/凭据目录

- `.vscode/`（SFTP 凭据，永久排除）
- `tmp/raw_lf_restore/`（5,381 个 LF 修复临时副本，已删除，等价内容在对应正式路径）
- `.chart-data-*`（图表工具临时目录）
- `CON`（Windows 设备名占位，无法作为普通文件推送）

## 可恢复路径

- GitHub：本仓库三个补充提交 + 首次发布提交链（`ed13bb17` 起）。
- 5090：`_weights_20261208/`（权重）、`_bulky_20261208/`（>=5 MiB 大文件，含 9.4 GiB `DynMaskCO-CC_linux_deps.tar.gz` 同源发布包）。
- 本地：`archive/project_baseline_20261203/checkpoints/` 保留 f0_r0/f0_r1/f0_r2。

## 统计

- 新增推送：33,508 文件 / 5.48 GiB（A 16,363 / B 4,686 / C 12,459）
- 保留在 GitHub 但本地已精简：62,507 文件（`git status` 的 D 条目，来自 2026-12-08 本地精简，不代表仓库删除）
