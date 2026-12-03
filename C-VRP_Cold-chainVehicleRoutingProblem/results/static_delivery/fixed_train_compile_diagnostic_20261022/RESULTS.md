# 固定适配训练编译诊断v1结果

状态：**COMPILE_COMPLETED_CACHE_HIT_NO_UPDATE**；主退出码0。只执行lower和compile，优化器更新0、训练检查点0、路由求解0。repeat01保持关闭，预算不退款、不重置。

|阶段|4CPU冷进程（秒）|单CPU新进程（秒）|
|---|---:|---:|
|数据准备|0.712|0.728|
|模型及优化器初始化|31.882|24.884|
|lower|24.440|25.726|
|compile / 缓存读取|535.075|39.378|
|完整子进程|596.831|95.130|

主脚本实测墙钟约695秒（UTC文件精确到秒），控制器内部墙钟692.992秒。

首次资源快照至启动登记121.389秒，单独计为准入等待及复查时间，不计入695秒主诊断；本地实现、上传、预检和下载分析位于主保护计时之外，分别保留命令及预检记录。

## 缓存与零更新证据

目标jit_update实际缓存命中：True；两进程lower图文本一致：True。目标命中日志及JAX缓存事件保存在各completion.json；缓存目录本身不作为判据。两次实际batch逐数组比较，模型及优化器编译前后逐数组不变。显式无数据测试5项通过。

## 资源与内存

Intel Xeon Platinum 8455C / RTX5090，驱动590.48.01。GPU0 UUID `GPU-923b857e-1d9c-df7c-6ce1-1f4518cbcf84`，共享运行；冷编译亲和性[9, 24, 42, 65]，缓存进程亲和性[9]；OMP/BLAS线程1，XLA可在获准CPU集合内使用多个线程。

本任务进程树采样RSS峰值1947.23 MiB，自有PID显存峰值1048.0 MiB。按阶段采样峰值见report_summary.json。RSS求和可能重复统计共享页，采样不能给出精确峰值。

共享整卡利用率均值76.04%，范围0—100%；可用显存范围5021—6076 MiB。整卡功率包含其他任务，不计作本任务能耗。

cold编译器静态内存估计（字节）：`{"alias_size_in_bytes": 0, "argument_size_in_bytes": 229622180, "generated_code_size_in_bytes": 1297920, "host_alias_size_in_bytes": 0, "host_argument_size_in_bytes": 0, "host_generated_code_size_in_bytes": 0, "host_output_size_in_bytes": 0, "host_temp_size_in_bytes": 0, "output_size_in_bytes": 229539348, "temp_size_in_bytes": 39947784}`。依赖：`{"jax": "0.6.2", "jaxlib": "0.6.2", "flax": "0.10.4", "optax": "0.2.4", "numpy": "2.2.6", "psutil": "7.2.1"}`。

warm编译器静态内存估计（字节）：`{"alias_size_in_bytes": 0, "argument_size_in_bytes": 229622180, "generated_code_size_in_bytes": 1297920, "host_alias_size_in_bytes": 0, "host_argument_size_in_bytes": 0, "host_generated_code_size_in_bytes": 0, "host_output_size_in_bytes": 0, "host_temp_size_in_bytes": 0, "output_size_in_bytes": 229539348, "temp_size_in_bytes": 39947784}`。依赖：`{"jax": "0.6.2", "jaxlib": "0.6.2", "flax": "0.10.4", "optax": "0.2.4", "numpy": "2.2.6", "psutil": "7.2.1"}`。

静态估计和本次编译进程采样均不是训练实测峰值；本次未执行更新。硬件、共享负载、入场快照和完整日志均保留。

## 后续计时与资源修订建议

建议后续另行登记“4CPU编译准备→单CPU固定图缓存加载→训练更新”的阶段资源与计时：编译准备不挤占1440步更新计时，仍应披露两者及总墙钟；每项各有保护上限。只对当前固定图、环境和缓存键的单CPU读取已获得证据，变形图或不同种子是否复用不能据此默认。训练实测速度、峰值显存及1440步可完成性仍未测量，不以本次结果直接指定新的训练上限。

## 范围与复查

下载35件输出逐件SHA一致；根日志、原退出码、分阶段JSON、batch、lower图和独立缓存命中证据均在remote/diag01。持久缓存保留远端，未下载缓存二进制。

持久缓存远端共38个文件、1074297字节，未下载；诊断残留进程[]。审阅包与上传包逐件内容一致；原预算登记SHA与诊断前锁定值一致。

只使用rc108登记首批和种子2000；共享GPU及不同CPU数量共同影响耗时，不能证明单CPU是repeat01超时的唯一原因。只验证编译可行性，不验证优化更新、性能、泛化或12模型/705求解完成性。既有STOP、正式测试、监控、提交和推送均关闭。

已执行复查命令（项目根目录）：

```powershell
python -B C-VRP_Cold-chainVehicleRoutingProblem/tools/train_compile_diagnostic_study.py pull
python -B C-VRP_Cold-chainVehicleRoutingProblem/tools/analyze_train_compile_diagnostic.py
```

接口依据：[JAX AOT](https://docs.jax.dev/en/latest/aot.html)、[持久缓存](https://docs.jax.dev/en/latest/persistent_compilation_cache.html)、[部署版0.6.2源码](https://github.com/jax-ml/jax/blob/jax-v0.6.2/jax/_src/compiler.py)。
