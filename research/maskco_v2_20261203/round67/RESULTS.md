# 三路线轮换通过500客四秒同期对照

同三个实际ALNS加单客交接父解，九个定时端点和237个独立复算均通过。三个方案的平均严格增益为持续双路线287.784U、分段重开双路线287.784U、分段转向三路线348.550U。三路线相对两强对照均为+60.767U，逐母差+174.543、0.000、+7.757U。全批逻辑CPU1墙钟38.463秒，预热4.366秒。样本集中于第53轮原交接，下一步在完整60秒与追加搜索种子下复验。

```powershell
python -B -X utf8 research/maskco_v2_20261203/round67/paired_cycles.py --actual research/maskco_v2_20261203/round53/actual01 --cpu 1 --output research/maskco_v2_20261203/round67/paired02
```
