# 第三十六轮接续

状态 COMPLETE/PASS。单次240批采集退出0，随后独立审计退出0；480个current/best状态和240个父解重算通过。无活动作业，无待重试批次。CPU7计时已释放。

主入口 `RESULTS.md`，全部数值在 `batches01/summary.json`，逐批数据在 `batches01/batches.jsonl`。直接读取现有输出；不重新运行采集或向现有输出写入第二份summary。

本轮表明经济优先级相对原热图的差距在固定128次重建后仍存在，后期父解差距尤其明显。后续判断由主研究树结合第三十五轮在线结果与第三十七轮热点优化决定；本轮不启动新矩阵、不打开保留配送日。

原执行命令为 `python -B -X utf8 research/maskco_v2_20261203/round36/compare_batches.py run --cpu 7`，审计命令为同脚本 `audit --cpu 7`，均已完成。
