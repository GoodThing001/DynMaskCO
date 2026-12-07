# 第二次经济调用预算分配结果

状态 **COMPLETE**；判定 **STOP_SCREEN**。
登记至关账4462.160/18100秒。

## A筛查

COMPLETE；STOP_SCREEN；完成66/66。

| 比较 | 几何等权均差U | 改善几何 | 最差U | 描述95%区间U |
|---|---:|---:|---:|---|
| SINGLE−SPLIT | -5.923487 | 3/11 | -64.911964 | [-27.542091, +17.182523] |
| EARLY_SECOND−SPLIT | +2.720403 | 4/11 | -75.966734 | [-28.583158, +37.367103] |
| EARLY_SECOND−SINGLE | +8.643889 | 6/11 | -59.404445 | [-15.325144, +36.035033] |

逐种子几何宏均差：
- 18200：SINGLE -21.691537 U；EARLY_SECOND -0.704044 U；EARLY_MINUS_SINGLE +20.987494 U
- 18201：SINGLE +9.844564 U；EARLY_SECOND +6.144849 U；EARLY_MINUS_SINGLE -3.699715 U

门槛：
```json
{
  "SINGLE": {
    "mean_ge5": false,
    "improved_ge6": false,
    "each_seed_positive": false,
    "worst_ge_minus25": false,
    "positive_geometries_ge4": true
  },
  "EARLY_SECOND": {
    "mean_ge5": false,
    "improved_ge6": false,
    "each_seed_positive": false,
    "worst_ge_minus25": false,
    "positive_geometries_ge4": true
  },
  "EARLY_EXTRA": {
    "mean_ge5": true,
    "improved_ge6": true,
    "each_seed_positive": false
  }
}
```

## B开发

NOT_RUN

## C确认

NOT_RUN

## 费用与解释

完整阶段请求累计：
```json
{
  "prep_strict": 1100,
  "core_strict": 112131568,
  "post_closing_strict": 68607,
  "independent": 143435,
  "forward_attempts": 0
}
```

请求含缓存访问；未运行阶段不填零收益。0训练、0权重加载、0前向。两阶段开发证据与保留几何确认分别报告，先几何内平均种子再几何等权；A不包含同期ALNS，不据A宣称超过ALNS。METHOD_FINAL与论文就绪均为false。

## 完成核查与机制解释

A的66个搜索收据、66个后审计收据、11个装载收据共143件，计账PASS且无缺件。远端退出0并完成回收，本地控制器已退出。独立后审计覆盖4078个状态，最大绝对误差5.82e-11 U。

| 策略与调用 | 完成调用数 | 正收益调用数 | 平均即时收益U |
|---|---:|---:|---:|
| EARLY_SECOND第1次 | 22 | 19 | 111.200175 |
| EARLY_SECOND第2次 | 22 | 11 | 14.293050 |
| SINGLE第1次 | 22 | 19 | 111.623802 |
| SPLIT第1次 | 22 | 17 | 109.924992 |
| SPLIT第2次 | 22 | 9 | 13.101157 |

110次登记调用均COMPLETE，没有错过时窗或提前结束导致的缺失调用。提前第二次调用的即时收益14.293050 U，SPLIT末段第二次为13.101157 U；这些数值属于各策略自身轨迹，不是同一起点的动作比较。终点比较仍未通过原门槛，不能由即时收益替代终点稳定收益。

n115相对SPLIT：SINGLE −42.648069 U、EARLY_SECOND −8.744883 U；n125分别为−16.445871和−75.850316 U。提前调用没有稳定解决这两个几何的问题。EARLY_SECOND在n125平均缩短485.668673 km，但品质损失价值增加591.398470 U，净效益仍下降75.850316 U；终点差异提示需分析经济代价及后续搜索轨迹，不能只看距离或车辆数。

本轮支持按STOP_SCREEN停止固定时窗调整：不选定新策略，不启动B/C。相对同期ALNS与LATE的结果均NOT_RUN。下一步可先利用现有轨迹区分调用即时收益、品质/路程代价与调用后新增收益，再判断是否需要修改经济邻域或搜索延续机制；本轮未授权追加数值试验。

总实际登记墙钟4462.160秒（1小时14分22秒）；A阶段4031.344秒，搜索单元实际3971.981秒，后审计42.996秒。累计112344710次计费请求（含缓存访问），0训练、0权重加载、0前向。剩余13637.840秒随本轮收口，不自动转用。
