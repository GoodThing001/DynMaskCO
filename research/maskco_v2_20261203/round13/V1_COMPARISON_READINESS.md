# 封存 ORDER_SPLIT 的同钟比较就绪性

## 权重与求解入口

主检查点已在本机封存目录 `archive/project_baseline_20261203/checkpoints/f0_r0`。`checkpoint.json` 的实际内容为 `maskco_base / maskco_256 / seed 2000 / 1440`，输入契约为 `static-profit-maskco-features-v0-16channels-partial-only`。目录内有 76,569,754 字节权重、153,139,740 字节优化器状态、136,443 字节元数据。归档回执的原有三项散列与 `supplementary_20261127/p8_fixed_state.json` 的 f0_r0 身份一致。`locked.panel.load_models` 使用完整检查点目录，`profit_neural.load_checkpoint` 会读训练状态。用同一原目录即可复现加载路径。

同期批次的冻结实现位于封存树下 `research/paper_preparation_20261023/bottleneck_plan/supplementary_20261127/factorial_confirm01/`，包括 `pool_search.py`、`masked_repair.cpp`、`block_split.py`、`split_order.cpp`、`calibration.py`、`calibrated.json`。原入口为 `pool_search.solve(library, core, locked, predictor, case, role, seed, "ORDER_SPLIT", 60)`。原样保留掩码 40、`alpha=0.25`、1.6 秒轮窗口、0.30 秒 Split 窗口、每三轮 Split、每四轮从历史最好解恢复、距离/原始/校准试选及贪心/regret。`RepairProvider` 用 JAX/Flax NNX 构造热图。已核对的 NumPy 运算用于输入和热图后处理。

`factorial_confirm.py` 的模型加载和首次编译预热在求解钟外。它绑定 Linux 单物理核并指定 JAX CPU，设置 `jax_default_matmul_precision=highest`。`pool_search.solve` 在任务构造、初解评价、候选设置、热图和搜索前启动计时，在原 `SearchClock` 内接纳候选，随后用新任务独立复算终点。记录 `selected_s <= 60`，以及原生修复与 Split 工作量和前向统计。同钟比较应把两臂均按这一模型就绪契约计时。额外的一次性进程、模型与原生内核加载时间单列。

## 当前机器及可用运行路径

Windows 默认 `D:/AA_Py/A_Anaconda/python.exe` 已实际导入 JAX/JAXLIB 0.5.0、Flax 0.10.4、Optax 0.2.5；JAX 报一个 CPU 设备。冻结 NNX 运行时所需的 Flax 存在。`wsl.exe -l -q` 报无已安装 Linux 发行版，已登记本机没有可用 C++ 编译器。原 `library()` 使用 g++ `-O3 -std=c++17 -fPIC -shared` 和 Linux `.so`，原调用方使用 `os.sched_getaffinity`。本机仅具备 Python 侧依赖。现有 JIT ALNS 和经济 Split 是 v2 实验组件。已检查的 v1 路径依赖冻结的 JAX 热图和冻结 C++ 搜索实现。

部署脚本根据 `host_access.PROJECT` 计算历史 Linux 路径 `/home/hzeng/project/MASKCO-Main/_maskco_supplementary_20261127/factorial_confirm01/`；项目根下的依赖为 `_maskco_unified_external_20261120/prospective01`。项目连接入口为 `supplementary_20261127/probe_remote.py` 的 `connect`，最终通过 `maskco_masked_reconstruction_20261118/run01/host_access.py` 与既有工作区 SFTP 配置连接。历史 Python `/home/hzeng/envs/MASKCO_env/bin/python`。当前 Linux 资源样本、依赖和检查点目录核对见 [服务器只读检查](remote_readiness01.json)。检查实际冻结依赖树与原生库的可用性后即可准备隔离运行目录。

## v2 开发日绑定

`data/admission_dev.py::FreightDevTask` 已提供十个登记开发日的百客原始节点映射、严格 `PublicationModel`、`route`、`evaluate(audit=True)` 和最近邻初解。物理口径 `main_Product1 / minimum_quality=0.8 / value_multiplier=1` 与 v1 同期百客比较一致。新增运行模块只需把 `core.ProfitTask(case, fold=0, role="development")` 临时绑定到该白名单工厂，保留冻结模型加载的原 train warm-case 工厂，并在同一新进程内注册开发 case 的 scope。先在 Scope 中用实物实例验证真实特征、路由评估和原生路段打分。双方构造后的 `initial_routes` 应与 `data/admission_dev01.json` 的有序路线逐项相同，独立复算 `initial_U` 的容差为 `1e-6 U`。若 Linux v2 侧初解读自登记结果，v1 分支仍要在钟内用同一任务工厂核对该有序路线。

Linux 就绪后，先在新实验目录做一个已登记开发日的短钟功能判定，冻结模块只读挂载。原工作器的环境和绑核用法如下，`v1_v2_matched.py` 是待实现的 v2 白名单适配入口。正式批次需要同宿主机同物理核上运行两个方法，按区组交错顺序执行并共享种子与起点。

```bash
env JAX_PLATFORMS=cpu CUDA_VISIBLE_DEVICES= OMP_NUM_THREADS=1 \
  OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 \
  taskset -c "$PAIR_CORE" /home/hzeng/envs/MASKCO_env/bin/python -B \
  v1_v2_matched.py --case vrppdl_be_fr_2_f_p100 --seed 72319 \
  --seconds 60 --output "$NEW_BLOCK_OUTPUT"
```

前置差件为可用的 Linux 原生/JAX 冻结依赖树以及一份新开发日 scope/任务适配器。历史 `factorial_confirm.py` 会按旧 `panel.json` 读取并在旧目录写结果，适合作为原参数和模块装载的证据。原代码、检查点和历史端点保留原文件。本地 v2 限时端点可描述开发进展，同宿主机的配对批次才可用于方法差值。
