# MVMoE / RRNCO 标准 VRPTW·CVRP 推理集成报告

日期：2026-11-26（远端时间 2026-11-25/26 期间完成）
任务：为 P5 标准任务统一外部工作器接入两个作者多任务构造式模型（MVMoE、RRNCO）的推理，
产出标准接口 runner 模块（`solve(inst, objective, seed)`）并在远端单核验证。

## 1. 状态总表

| 方法 | 任务 | 实例 | 状态 | 验证（我方评价器复算） | 单核耗时 |
|---|---|---|---|---|---|
| MVMoE | vrptw | C101 | **OK** | ok=True, **K=22**, **D=1273.0238**, wait=4608.3 | 10–14 s |
| MVMoE | cvrp | X-n101-k25 | **OK** | ok=True, K=27, **D=29361.0**（BKS 27591，+6.42%） | 8–13 s |
| RRNCO | vrptw | C101 | **OK** | ok=True, **K=11**, **D=879.1848**, wait=434.1 | 491–528 s |
| RRNCO | cvrp | X-n101-k25 | **UNSUPPORTED** | 作者资产 checkpoints/ 仅 rcvrptw/epoch_199.ckpt（无 rcvrp/ 权重）→ solve 抛 NotImplementedError | — |

说明：
- CVRP 评价 `evaluate_cvrp(..., rounded=True)`（逐边取整）；VRPTW 评价 `evaluate_vrptw`（字典序 (K,D)，双精度）。
- MVMoE/VRPTW 的 K=22 高于预期带（10–13）：已做 scaler 消融（412/100/1000），作者口径 412 为最佳
  （100→infeasible K=33，1000→K=24），确认非口径错误，系零样本多任务模型在紧时窗 C1 类的真实能力；
  结果可行（ok=True）、D 量级合理。CVRP 与 RRNCO/VRPTW 均落在预期带内（28k–33k；K≈10–13、D≈830–1000）。
- 确定性：两方法同 seed 双跑，指标逐位一致（见 §5）。

## 2. 模块路径

- 远端（交付）：
  - `/home/hzeng/project/MASKCO-Main/_maskco_final_paper_p5/external01/methods/mvmoe.py`
  - `/home/hzeng/project/MASKCO-Main/_maskco_final_paper_p5/external01/methods/rrnco.py`
  - 可复跑验证脚本：同目录 `verify_mvmoe.py`、`verify_rrnco.py`
- 本地（交付）：
  - `D:\PyCharm_\MASKCO-Main\research\paper_preparation_20261023\bottleneck_plan\final_paper_experiments\P5_standard_vrp\methods\mvmoe.py`
  - `D:\PyCharm_\MASKCO-Main\research\paper_preparation_20261023\bottleneck_plan\final_paper_experiments\P5_standard_vrp\methods\rrnco.py`

接口统一为 `solve(inst, objective, seed)`，`objective ∈ {'cvrp','vrptw'}`，
返回 `tuple(tuple(int,...),...)`：客户 id 1..n 完整覆盖路线（每段自仓库出发，容量/时窗在作者解码掩码内保证）。

## 3. 关键口径

### 3.1 MVMoE（Zhou et al., ICML 2024；权重 mvmoe_4e_n100/epoch-5000.pt，problem=Train_ALL，CVRP+VRPTW 双任务）

- 模型：MOE（非 Light）——按检查点状态键核对：decoder.multi_head_combine 为 MoE 专家层、Enc0..Enc5 层
  feedForward 为 MoE 层；num_experts=4、topk=2、routing_level=node、routing_method=input_choice、
  expert_loc=Enc0..Enc5+Dec、norm=instance、norm_loc=norm_last；strict=True 加载（口径自校验）。
- CVRP 输入（复刻作者 Tester._solve_cvrplib）：坐标/loc_scaler（loc_scaler=1000，X-n101-k25 坐标≤1000）；
  需求/capacity。节点顺序 0=仓库、1..n=客户（与 standard_vrp 内部编号一致）。
- VRPTW 输入（复刻作者 Tester._solve_cvrptwlib）：scaler=max(坐标最大值, 仓库截止时间/3)（C101→412）；
  坐标、服务时长、时窗全部 /scaler；仓库时窗 [0, depot_due/scaler]=[0,3]（env.depot_end 在 load_problems 前设置）；
  speed=1。
- 解码：eval_type='argmax'（作者默认贪心）+ aug_factor=8 实例增广 + pomo_size=n（POMO 全起点），
  8×n=800 条轨迹取负距离奖励最大者（作者 tester 同款选择）。
- 确定性：eval 模式 MoE 噪声门控关闭、argmax 无随机性；seed 仍固定 torch.manual_seed。
- 运行环境：`/home/hzeng/envs/MASKCO_env/bin/python`（torch 2.6.0+cpu），`taskset -c 30`，`torch.set_num_threads(1)`。

### 3.2 RRNCO（Son et al., ICLR 2026；权重 rcvrptw/epoch_199.ckpt，RCVRPTW 模型 4.29M 参数）

- 运行环境：`/home/hzeng/envs/cc_compare/bin/python`（rl4co 0.6.0 + torchrl 0.13.3 + tensordict 0.13.0 +
  lightning 2.6.5 + torch 2.11.0，**为远端既有环境，未安装/未改动任何包**）。MASKCO_env 无
  rl4co/torchrl/tensordict/lightning，而 RRNCO 深度依赖 rl4co 生态（RL4COEnvBase/REINFORCE/AutoregressivePolicy），
  故选 cc_compare；检查点 `RRNet.load_from_checkpoint(..., strict=False, load_baseline=False)` 加载成功。
- 输入 TensorDict（按作者 rrnco/envs/rmtvrp 训练管线映射标准 VRPTW）：
  - locs：仓库+客户整体逐轴 min-max → [0,1]（作者真实数据管道同款；dihedral8 的 1-x/1-y 翻折只定义在 [0,1]）；
  - distance_matrix：原始欧氏距离（环境内 min-max 归一化，奖励按 min/max 反归一化为真实距离）；
  - duration_matrix = 距离/DUR_SCALE ∈ [0,1]；时窗与服务时长与 duration 同单位（/DUR_SCALE）；
    DUR_SCALE = max(最大点距, depot_due/4.6)（C101→268.7）→ 时窗≤4.6（训练 max_time）、duration≤1，双口径落训练域；
  - demand_linehaul = 需求/容量；vehicle_capacity=1；capacity_original=Q；demand_backhaul=0；
    backhaul_class=1；open_route=False；distance_limit=inf；speed=1。
- 解码：decode_type=greedy（作者唯一档）+ dihedral8 增广（只增广 locs，作者 test.py 默认）+ num_starts=100；
  8×100=800 条轨迹按真实距离（env.get_reward 反归一化）取最优（作者 tester 同款）。
- 确定性：greedy 无采样；DistanceExpert 的 prob 采样由固定 seed 决定；random/numpy/torch 三源固定。
- 同名冲突处理：适配器模块名 `rrnco.py` 与作者包名 `rrnco` 冲突，`_import_author()` 导入作者包时
  临时弹出 `sys.modules['rrnco']`（本适配器）→ 导入作者包 → 恢复，不改作者代码。
- CVRP：作者 checkpoints/ 无 rcvrp/ 权重 → `solve(..., 'cvrp', ...)` 直接抛 `NotImplementedError`（UNSUPPORTED）。

## 4. 验证方法

- 实例：C101（VRPTW，Solomon 原始格式）、X-n101-k25（CVRP）。
- 每次 solve 后由 standard_vrp 独立评价器复算：`evaluate_vrptw`/`evaluate_cvrp(rounded=True)`，
  可行性（容量/时窗/完整覆盖）由我方重算确认，不以作者奖励为准。
- 单核：`taskset -c 30`（MVMoE）、`taskset -c 31`（RRNCO）；进程内 `torch.set_num_threads(1)`。
- 已知基准对照：X-n101-k25 BKS=27591（逐边取整）→ MVMoE 29361（+6.42%）；C101 最优 K=10、D=828.9369
  → RRNCO K=11、D=879.18（+6.06%）。

## 5. 确定性复核

同 seed（2024）双跑结果逐位一致（routes 相同、指标全等）：

| 方法/任务 | 第 1 次 | 第 2 次 | 一致 |
|---|---|---|---|
| MVMoE/cvrp X-n101-k25 | K=27, D=29361.0, loads 相同 | K=27, D=29361.0 | ✅ |
| MVMoE/vrptw C101 | K=22, D=1273.023777351879, wait=4608.317352 | K=22, D=1273.023777351879, wait=4608.317352 | ✅ |
| RRNCO/vrptw C101 | K=11, D=879.1848248849608, wait=434.113152 | K=11, D=879.1848248849608, wait=434.113152 | ✅ |
| RRNCO/cvrp | UNSUPPORTED | UNSUPPORTED | ✅ |

耗时（单核，两次）：MVMoE/vrptw 13.6s/10.2s、MVMoE/cvrp 8.3s/12.5s、RRNCO/vrptw 490.9s/527.9s。


## 6. 合规声明

- 作者仓库（`_maskco_recent5_20261120/assets/{MVMoE,RRNCO}/`）全程只读，未修改任何作者文件；
  适配完全在独立模块内完成（sys.path 引用作者代码/权重）。
- 仅使用空闲核 30/31（taskset 单核绑定），未触碰 0–25 号被占用核。
- 未启动任何批次任务、训练或调参作业；全部为一次性验证脚本直跑（共 4 个单核进程级任务）。
- 无新增远端安装；cc_compare 为既有环境，未做任何修改。
