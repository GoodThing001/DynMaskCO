# A执行完整性与费用核查

**NOT_COMPLETE；机制优劣与相对ALNS收益均未估计。** 首块n101／17000在第三分叉的repair插入枚举中达到96秒块限；随后外层保护也触发。工作器退出1，回收PASS且已确认退出。

实际完成一次128迭代公共前缀及一次FULL候选计算，ARCHIVE_ONLY和BEST_ONLY各完成64迭代；RESET_BOTH未形成完整终点。完整配对块0/22，事后独立审计0/88；不能依据两个完成分叉作机制选版。

| 票据 | 已完成迭代 | 前缀结束秒 | 分叉耗时秒 | 终点写出前累计秒 |
|---|---:|---:|---:|---:|
| ARCHIVE_ONLY | 64 | — | 18.527 | 60.587 |
| BEST_ONLY | 64 | — | 18.532 | 79.225 |
| COMMON | 128 | 40.830 | — | 41.805 |

## 执行预算判断

96秒共用块限不足以完成本次128＋3×64迭代。较晚执行的分叉只获得前序工作剩余时间，因此本次截断也不能解释为RESET_BOTH固有更慢。相同三臂的顺序随机化不能挽救缺失配对。现有准入快照不含完整CPU负载轨迹，不能将耗时差归因于共享负载。
反馈研究方向仍待检验。后续执行设计应给共同前缀与各分叉独立且足够的保护余量，并在总预算中计入完整320迭代的实际成本；保持候选、迭代数与比较门槛固定。本轮按登记的零重试规则结束，B/C均NOT_RUN。

## 已发生费用

回收原始收据15条：11条数据准入、4条已启动搜索；其中3条搜索COMPLETE、1条FAILED。逐项累计与工作器终止quota一致，部分费用对账PASS。这不等于完整实验账本或结果审计通过。
```json
{
  "prep_strict": 1100,
  "core_strict": 1722827,
  "post_closing_strict": 0,
  "independent": 2453,
  "forward_attempts": 0
}
```

阶段summary的missing_receipts来自尚未生成的完整completion.accounting视图，不能将其中列出的全部项目解释为原始收据丢失；本文件直接核查已回收receipts.jsonl。
含研究、准备、实际尝试与本次收尾，至2026-11-16T05:27:08.227400+00:00累计1469.227/18000秒。
已发生在线独立评价保留原身份；没有新增路线评价、候选或数值重跑。

证据：`mechanism/probe/recovered/outputs/failure.json`、`receipts.jsonl`、`cells/*/terminal.json.gz`、`mechanism/probe/RECOVERY.json`、`failure_review.json`。
