# XTW-n101 单新几何迁移案例

**NOT_COMPLETE。50项全部未启动，未作收益判定。**

TAIL_LABELLED及冻结经济参数保持。需求按20000/634、时间和坐标按1440/3498映射，精确欧氏距离；数据角色为新的external_transfer_case。本案仅一个新空间，原研究的开发候选身份和全部历史STOP保持。

## 锁定比较

C60、PAIR、TRIPLE、TAIL_LABELLED、ALNS，各自独立60秒；搜索种子8900—8909，共50项。区组臂序预先平衡。均值、稳定性、消融与ALNS门槛在首次路线评价前写入[协议](PROTOCOL.md)和[锁定记录](protocol_lock.json)。本地数据映射、实际许可接口、矩阵与请求池人工验收通过，未进行实际数据路线评价或模型加载。

## 服务器准入

5090的GPU0、GPU1分别空闲8600、15117 MiB，满足5120 MiB显存要求；项目所在文件系统空闲1,604,837,376字节（1.494621 GiB），低于锁定4 GiB要求。保留其他作业，没有清理服务器文件或降低门槛。[首次资源原件](execution_events.jsonl)

按授权选择3080，其指定现有解释器返回`os=nt`。本执行链需要Linux信号、taskset、原生共享库及同一CUDA-JAX后端，选定Windows运行环境未准入；其他WSL/替代环境未检查，不声称整台3080不存在兼容环境。[选机记录](server_selection.json) · [终止原异常](dispatch_failure.json)

本次停止位于部署前。远端目录、ACTIVE scope和自有工作器均未创建；没有上传、权重加载、JIT、数据可行性评价、前向或搜索启动。派生任务可行性及全部配对指标为UNKNOWN，不能据此判断TAIL_LABELLED收益。没有数值重试、修复重启或补跑。

## 回收与费用

没有远端原件，回收为NOT_APPLICABLE，不登记虚构的回收PASS。工程日志、工具级require_escalated请求、两个服务器的观测、原异常、人工验收及50项未启动状态均保留本地。[回收状态](RECOVERY_STATUS.json) · [50项状态](matrix_status.csv) · [工具请求](EXEC_TOOL_REQUEST.json)

真实数值调用均为0：准备严格、核心严格、收尾严格、独立复算、前向尝试和原生前缀均未进入。实际发生的本地准备、人工验收、两次SSH连接与报告墙钟另计，不把未运行搜索写成总活动零成本。历史来源调研1483秒只借记一次，原完整实耗UNKNOWN保持。本案总保护12600秒，最终累计扣账和剩余见[关账](activity_close.json)。

本授权已按失败停止规则关闭，不因尚有剩余预算启动下一次。TAIL_LABELLED锁定、METHOD_FINAL、12终点和16/5/4/4保持；正式测试、训练、周期监控、提交和推送均关闭。
