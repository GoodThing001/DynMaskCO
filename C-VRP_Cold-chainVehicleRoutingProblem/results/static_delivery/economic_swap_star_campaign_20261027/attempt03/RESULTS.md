# 经济SWAP*预热定点修复及限定续接

**COMPLETE / STOP_ECONOMIC_SWAP_STAR_TWO_VERSION_RULE**。有效槽位180/180，V1、K=8保持原锁定。

|阶段|有效槽位|G−B/U|G−D/U|G−Q/U|G−ALNS/U|D−B/U|Q−B/U|
|---|---:|---:|---:|---:|---:|---:|---:|
|V1_development|60/60|7.137340|6.674525|5.232746|27.261444|0.462815|1.904594|
|V2_development|60/60|5.598439|5.220417|3.234558|23.757588|0.378023|2.363882|
|V1_final|60/60|4.281724|0.914077|4.779977|11.774108|3.367647|-0.498253|

开发G−B固定选版依据为V1 +7.137340U、V2 +5.598439U；本次直接继承V1/K8，没有重新选版或调参。attempt01与attempt02继续保持NOT_COMPLETE，原失败轨迹、阶段成本和原件不改写。

## 最终五臂业务结果

|臂|净效益/U|品质损失/U|距离费用/U|制冷费用/U|车辆数|
|---|---:|---:|---:|---:|---:|
|B|240936.724680|13219.819082|9185.615287|1824.507618|39.583333|
|G|240941.006404|13218.788679|9183.469355|1823.402229|39.583333|
|D|240940.092327|13231.418669|9172.768053|1822.387617|39.500000|
|Q|240936.226427|13232.299558|9174.671267|1823.469414|39.500000|
|ALNS|240929.232296|13161.563451|9249.741367|1826.129552|39.333333|

冻结距离费率为1U/km。每实例先平均三个搜索种子，再四实例等权。

|实例|G−B/U|品质收益/U|距离收益/U|制冷收益/U|车辆G−B|G−D/U|G−Q/U|G−ALNS/U|
|---|---:|---:|---:|---:|---:|---:|---:|---:|
|r101|12.983159|-4.966553|14.497640|3.452072|0.000000|11.319861|22.639723|17.099582|
|r201|4.143739|9.088166|-5.913912|0.969485|0.000000|0.000000|4.143739|-24.408219|
|rc101|0.000000|0.000000|0.000000|0.000000|0.000000|-7.663553|-7.663553|-18.619904|
|rc201|0.000000|0.000000|0.000000|0.000000|0.000000|0.000000|0.000000|73.024973|

业务门槛：G−B均值+4.281724U（需≥25U），改善2/4（需≥3/4），最差+0.000000U（需≥−25U）。
热图门槛记录：G−D +0.914077U、G−Q +4.779977U，均需≥5U。业务与热图规则分开判定，未改推D/Q。

## 审计与请求

- V1_development：PASS_REQUIRED_STATES，1311个状态、51434条路线，最大绝对差2.91e-11。
- V2_development：PASS_REQUIRED_STATES，1361个状态、53398条路线，最大绝对差2.91e-11。
- V1_final：PASS_REQUIRED_STATES，1260个状态、49544条路线，最大绝对差2.91e-11。

两版开发审计直接继承；最终60项的有效incumbent及终点按原要求进行独立后处理。未把全部客户对称为独立审计对象。

```json
{
  "historical": {
    "core_strict": 385618805,
    "post_closing_strict": 111804,
    "independent": 488399,
    "total": 386219008,
    "forward_attempts": 300000
  },
  "attempt03_delta": {
    "core_strict": 6789087,
    "post_closing_strict": 49733,
    "independent": 59104,
    "total": 6897924,
    "forward_attempts": 5365
  },
  "cumulative": {
    "core_strict": 392407892,
    "post_closing_strict": 161537,
    "independent": 547503,
    "total": 393116932,
    "forward_attempts": 305365
  },
  "pool_reconciliation": {
    "status": "PASS_EXACT_CUMULATIVE_POOLS",
    "inherited": {
      "status": "PASS_EXACT_ALL_STARTED_COSTS",
      "receipts": 176,
      "failed_receipts": 1,
      "setup": {
        "core_strict": 6307,
        "post_closing_strict": 0,
        "independent": 334,
        "forward_attempts": 4
      },
      "post_audit_routes": 104832,
      "reconstructed": {
        "core_strict": 385618805,
        "post_closing_strict": 111804,
        "independent": 488399,
        "forward_attempts": 300000
      }
    },
    "warmup_delta": {
      "core_strict": 40,
      "post_closing_strict": 0,
      "independent": 0,
      "forward_attempts": 1
    },
    "new_cells": [
      {
        "id": "V1_final_rc201_4802_G",
        "core_strict": 1082096,
        "post_closing_strict": 38,
        "independent": 1890,
        "forward_attempts": 1340
      },
      {
        "id": "V1_final_rc201_4802_D",
        "core_strict": 1088199,
        "post_closing_strict": 38,
        "independent": 2004,
        "forward_attempts": 1347
      },
      {
        "id": "V1_final_rc201_4802_Q",
        "core_strict": 1119144,
        "post_closing_strict": 38,
        "independent": 2004,
        "forward_attempts": 1389
      },
      {
        "id": "V1_final_rc201_4802_ALNS",
        "core_strict": 2468698,
        "post_closing_strict": 37,
        "independent": 1658,
        "forward_attempts": 0
      },
      {
        "id": "V1_final_rc201_4802_B",
        "core_strict": 1030910,
        "post_closing_strict": 38,
        "independent": 2004,
        "forward_attempts": 1288
      }
    ],
    "final_post_routes": 49544,
    "new_reconstructed": {
      "core_strict": 6789087,
      "post_closing_strict": 49733,
      "independent": 59104,
      "forward_attempts": 5365
    }
  },
  "historical_first_failure": "300k MASKCO forward cap",
  "active_attempt_first_failure": null
}
```

原失败G的1111837次在线严格请求已进入逻辑槽位累计，本次G只新增自己的实耗，旧失败不退款。all_started_costs_181.csv区分历史176次启动（含原失败）与本次5次；没有把历史失败当成完成槽位。缓存命中、miss、直接计算、独立复算与各阶段调用保存在原quota.operations和单元计数中。

## 联合动作、吞吐与端点

action_counts_and_times.csv按阶段/臂列出B预算内完整重建、未接受B、触发、排队支持集、容量排除、访问/不可行/完成客户对、位置请求、全解评价、联合接受、自由回插候选和接受，以及队列/排序/原B/联合动作/前向/评价/审计/输出耗时。计时存在嵌套，不能直接相加为墙钟。
all_units.csv保留实际迭代、各池实耗、B吞吐、history按B与SWAP_STAR分解的收益和队列末态；paired_results.csv按同实例/种子列出吞吐损失与费用分解；anytime_1_10_60.csv保留已审计端点。自由回插改变位置的接受另计，不把全部联合改善归于该自由度。

## 跨attempt身份与成本

175个成功槽位来自attempt01、CPU0/GPU1；本次5个成功槽位来自attempt03、CPU0/GPU0。每行保留GPU UUID、源记录路径和原计时。本次G从原初始化重跑完整60秒，未续接37.234秒失败轨迹。attempt02无搜索启动，但其656.715811秒活动时间、加载上界及GPU上界均扣账。未包装成一次连续运行。

本次端到端619.849秒；两次续接活动合计1276.565秒，限3600秒；全部历史累计活动13442.806秒，限28800秒。人工审批期间不运行作业的暂停单列，不排除实际作业时间。
本次加载/JIT 20.321653秒、资源等待0.146570秒、最终后处理10.709345秒；GPU驻留记录336.174614秒，含进程启停舍入的本次保守上界341.000秒、累计上界11006.227秒。
原阶段账不清零。本次全部活动时间分别作为实施和收尾/报告的保守上界：累计实施上界2411.153秒、收尾/回收/报告上界3181.866秒；这些重叠保护上界不相加为端到端。原attempt02缺失的加载实测仍按其9.546058秒上界保留。

## 原件与冻结

54件输出下载SHA通过、107件载荷身份一致，101件数值与依赖源码保持原载荷。原12项测试、8次B接入与上次恢复接口检查均继承，本次只新增实际预热调用路径的无数据回归。
实际入口为scripts/static_profit/economic_swap_star_resume_fixed.py；预热helper仅在调用期间切换core并在finally恢复原阶段。SWAP*、B、ALNS、评价器和接受规则未改。载荷payload.zip、命令job.sh、配置execution.json、锁定引用locked_selection.json和原件remote/全部保留。
本批仍为四个历史可见fold0/train实例的开发证据；搜索种子不是独立实例，不作正式显著性、泛化或统一比较优胜声明。G−B与G−ALNS分别报告。METHOD_FINAL、12份1440步终点、基础16/5/4/4、旧STOP及冻结对比方法保持；正式101—110、outer-test、CPU资格和108项统一比较关闭，监控PAUSED，无提交推送。整体MASKCO独立净效益改进研究目标保持。

## 最终交付登记

最终G−B四实例等权净效益为+4.281724U，费用分解为品质收益+1.030403U、距离收益+2.145932U、制冷收益+1.105389U；平均车辆数差为0。G−ALNS为+11.774108U，其中r101/rc201为正、r201/rc101为负，与G−B业务门槛分别报告。

最终G臂完成21,959次预算内B重建，触发联合动作597次，访问4,745对、严格完成3,153对；联合接受9次，其中自由回插改变位置的接受3次。联合动作总包络20.462781秒，其中排序15.836305秒；不把全部业务收益归给自由回插。

累计181次搜索启动保留180条成功记录和1条原失败记录；attempt02失败在搜索前，不增加搜索启动次数。本次G新增在线核心严格1,082,096次，与原失败1,111,837次合计该逻辑槽位2,193,933次。预热另消耗40次核心严格请求、1次前向，已包含在本次新增实账中。新旧累计三池及前向精确重建通过。

截至北京时间2026-10-28 10:04:18，attempt03端到端761.152秒，两次续接活动合计1417.868秒，所有历史活动累计13584.109秒；累计实施保护上界2552.456秒、收尾/回收/报告保护上界3323.169秒。两次人工审批暂停分别为42223.759209秒和841.284189秒，单列；没有排除实际作业时间。

本配方按STOP_ECONOMIC_SWAP_STAR_TWO_VERSION_RULE停止，不改K、触发频率、排序或种子，不改推D/Q。未生成通过门槛的新开发候选，METHOD_FINAL不替换；整体MASKCO独立净效益改进目标保持。
