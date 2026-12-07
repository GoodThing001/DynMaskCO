# 缓存扰动诊断结果

NOT_COMPLETE / NOT_COMPLETE；完整票据0/84，完整配对块0/12。

数值结论NOT_COMPLETE；部分分支不构成机制结果。

已回收请求合计1200次（含缓存访问）；不完整作业的缺失费用保持UNKNOWN。
```json
{
  "prep_strict": 600,
  "core_strict": 0,
  "post_closing_strict": 0,
  "independent": 600,
  "forward_attempts": 0
}
```

固定共同前缀与同一候选的机制诊断；不等同完整60秒算法性能比较。无训练、权重加载、前向或正式测试。旧STOP和失败记录保持，未启动后续性能阶段。

## 未完成原因
```
Traceback (most recent call last):
  File "/home/hzeng/project/MASKCO-Main/_cache_diagnostic_resume01_20261117/report.py", line 44, in close
    raise RuntimeError(failure['error'])
RuntimeError: Traceback (most recent call last):
  File "/home/hzeng/project/MASKCO-Main/_cache_diagnostic_resume01_20261117/diagnostic_worker.py", line 231, in run
    frozen=capture(task,block['search_seed'],block_start+44)
  File "/home/hzeng/project/MASKCO-Main/_cache_diagnostic_resume01_20261117/check_fullpath.py", line 129, in fail_capture
    def fail_capture(*args,**kwargs):raise ValueError('intentional NO_DATA capture failure')
ValueError: intentional NO_DATA capture failure


```