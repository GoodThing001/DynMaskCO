# 实际切换位置的三路线排序空间

24个完整60秒切换父解，覆盖XTW三母、GH五母及各三个搜索种子。共3,072个前沿候选和24个父解通过原模型独立严格复算。相对完整128池的事后最优，前1、前4、前16平均均差0.919U。XTW全部同值，GH五母平均差1.471U，来自一母，未达训练门槛。固定CPU1墙钟16.084秒，预热3.088秒。候选、严格标签及分组见 `labels01`。

```powershell
python -B -X utf8 research/maskco_v2_20261203/round92/late_cycle_labels.py --output research/maskco_v2_20261203/round92/labels02
```
