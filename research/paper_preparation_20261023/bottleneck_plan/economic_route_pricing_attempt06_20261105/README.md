# 经济路线定价 attempt06

本包继承 attempt05 `delivery_close_attempt05.json` 扣账 8,540.1606532 秒。旧 attempt04/05 均保持 `NOT_COMPLETE`。固定380项矩阵、配方、60秒计时、五臂及 `decision.py` 未改变。

检查点信息由本地已有 `checkpoint_catalog.json` 中的 f0_r0 记录进入本批批准计划。远端 `qualify_remote.py` 和 `real_worker.py` 均调用本包 `checkpoint_source.resolve_checkpoint`，核对相同目录、元数据身份及实际加载所需的 `checkpoint.json`、`weights.npz`。实际权重加载只在唯一正式工作器的 `load_JIT` 阶段发生。

加载异常保存原错误、当时计数及待监督退出状态；监督器和调度器保存实际工作器退出码。未满380项时费用重建可以报告 `PARTIAL_RECONCILED`，整体仍为 `NOT_COMPLETE`。attempt05旧原件的已知计数和未能恢复的字段见 `attempt05_cost_addendum.json`。

本轮仅运行 `test_attempt06.py` 人工文件定点回归。`activity.json` 记录本轮工程实耗，数值唯一入口为本包 `dispatch.py`；资格与累计预算均由该入口保护。
