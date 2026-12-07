# 缓存扰动诊断结果

COMPLETE / STOP_CACHE_DIAGNOSTIC；完整票据84/84，完整配对块12/12。

| 对比 | 几何等权差U | 改善几何 | 最差U |
|---|---:|---:|---:|
| TIME | +0.000000 | 0/6 | +0.000000 |
| CLEAR | +0.000000 | 0/6 | +0.000000 |
| INJECT_COLD | +99.000000 | 6/6 | +99.000000 |
| INJECT_WARM | +99.000000 | 6/6 | +99.000000 |
| KEEP | +0.000000 | 0/6 | +0.000000 |

逐种子与门槛：
```json
{
  "22401": 0.0,
  "22400": 0.0
}
{
  "mean_ge5": false,
  "improved_ge4": false,
  "each_seed_positive": false,
  "worst_ge_minus25": true,
  "injected_blocks_ge4": true
}
```

已回收请求合计7843次（含缓存访问）；不完整作业的缺失费用保持UNKNOWN。
```json
{
  "prep_strict": 600,
  "core_strict": 6379,
  "post_closing_strict": 120,
  "independent": 744,
  "forward_attempts": 0
}
```

固定共同前缀与同一候选的机制诊断；不等同完整60秒算法性能比较。无训练、权重加载、前向或正式测试。旧STOP和失败记录保持，未启动后续性能阶段。
