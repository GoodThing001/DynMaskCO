# 完整开发集紧凑候选

`full_development01/model.npz` 为当前原始224参数经济偏好配方在全部十个开发日与旧R/RC局部动作资料上的拟合。训练仍为固定种子12204、300次Adam、学习率0.01、L2=0.001，两个来源等权。全部可形成严格偏好对的3,408个动作用于训练，模型保存重载后的全部训练预测一致。

这是可复现的开发候选工件。第六、八、十五轮配对实验各自使用原逐日留出模型，不能把它们的指标作为本工件的独立测试结果。该候选尚未锁定确认协议，十八个确认日保持关闭。实际配置、训练来源、优化轨迹和推理参数见 `full_development01/manifest.json`。

```powershell
python -B -X utf8 research/maskco_v2_20261203/candidate01/train.py --output research/maskco_v2_20261203/candidate01/NEW_DIRECTORY
```
