# 封存 ORDER_SPLIT 接续经济精修原型

沿用封存 `ORDER_SPLIT / f0_r0 / seed 2000 / 1440 更新`、CPU JAX 原模型和 native C++ 求解器。新包复用 round15 的十个原始开发日便携输入和严格任务工厂。六份冻结源码与本机封存及已核对的 Linux 版本一致。旧输入、旧结果和旧求解模块原地保留。 [便携包](bundle03/bundle.json) · [原同钟记录](../round15/RESULTS.md)

| 方法 | 原生方法 | 原生时限 | 后段 |
| --- | --- | ---: | --- |
| `v1_native60` | `ORDER_SPLIT` | 60 秒 | — |
| `v1_native45_bound` | `ORDER_SPLIT` | 45 秒 | 距离和局部经济下界，各占精确候选批次一半 |
| `v1_native_D60` | `ORDER_SPLIT_D` | 60 秒 | — |
| `v1_native_D45_bound` | `ORDER_SPLIT_D` | 45 秒 | 与神经原生首段共用同一精修策略 |

原生 `pool_search.solve` 保留原入参、掩码 40、1.6 秒轮窗口、0.30 秒 Split 窗口、试选逻辑及独立复算。原生退火温度随传入预算衰减，45 秒首段沿用原函数的 45 秒温度进程。后段在同一经济目标下沿用 round04 的候选去重和精确 Split 核，局部下界只影响每批 16 个精确候选的排序。终值由规范严格评价器复算。

首段和精修共用原生 `pool_search.solve` 在任务构造前传给 `SearchClock` 的真实 `perf_counter` 起点。进程内观察原时钟构造，检查原起点与原生截止时间的契约，保留原生在自身预算内已审计的最优交接解。原生求解实际返回、末端独立核验以及精修重新构造任务的开销均消耗总预算，精修使用同一个绝对 60 秒截止时间。精修进入时先严格复核交接解，候选超出截止才审计结束时保留上一接受解。模型载入、JAX/C++ 原生准备和局部下界 JIT 预热在共同计时前完成，单列准备时间。各臂都使用同一有序初解、搜索种子及物理核上的逻辑 CPU。

## 已完成的离线检查

在 `vrppdl_be_fr_2_f_p100`、种子 72319 已存档的原生 v1 终点上，便携任务和本机原始任务独立复算均为 132,348.370186 U，原序精确 Split 亦为同值。9,323 个可提议描述符中，实际首批 16 个全局精确 Split 候选的局部下界均不超过精确值，两个严格评价入口对候选的最大净效益差为 0 U，首批最高候选为 132,348.269226 U。 [离线审计](portable_parent_check01.json)

## Linux 入口

现有 Linux 项目运行环境可直接调用隔离包中的单区组工作器。首次 Linux 功能检查使用 4 秒总钟与 2 秒首段，验证原时钟契约及四臂端点。原型当前证据为离线便携任务和经济精修检查，实机计时尚待功能验证。 [工作器](v1_then_economics.py)

```bash
PROJECT=/home/hzeng/project/MASKCO-Main
VENDOR="$PROJECT/_maskco_v2_20261204/v1_matched01/vendor"
env PYTHONPATH="$VENDOR" JAX_PLATFORMS=cpu CUDA_VISIBLE_DEVICES= \
  OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 \
  /home/hzeng/envs/MASKCO_env/bin/python -B "$BUNDLE/v1_then_economics.py" \
  --project "$PROJECT" --case vrppdl_be_fr_2_f_p100 --seed 72319 \
  --cpu "$CPU" --smoke --output "$NEW_OUTPUT"
```
