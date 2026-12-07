# 冻结权重的两个追加搜索种子

第三十九轮以搜索种子72319取得经济反事实标签，第四十轮完成整日留出。完整竞争残差Top-1比原生regret平均+0.124U，1日改善、8日持平、1日下降，Top-2为+0.081U。进一步晋级前，用既有原生比较的额外搜索种子72318和72320，重新采集同十开发日的部分路线。冻结第四十轮对应整日留出权重，不进行再训练。

采集用纯ALNS父解及距离修复，80资格池、80个regret重建、240个部分状态。采集和审计完成后在本机CPU上生成80张原模型热图。主分析包括160个尚有至少两位待插客户的状态，共1,200条强制首插的真实重建与Split分支。相同规则及严格经济目标以种子和配送日逐项报告。这批检验同配送日额外搜索轨迹的稳定性。

```powershell
$v2 = 'research/maskco_v2_20261203'
$cohort = "$v2/round41"
python -B -X utf8 "$v2/round38/regret_diagnostic.py" "$cohort/diagnostic01" --cohort "$cohort"
python -B -X utf8 "$v2/round39/rollout_labels.py" "$cohort/labels01" --cpu 7 --cohort "$cohort" --diagnostic "$cohort/diagnostic01/contexts.json"
```

顺序为采集审计、热图、诊断、真实重建标注、冻结重放。阶段完成以实际目录内summary或complete为准。存在活动进程时跟进现有任务，输出每阶段使用新独立目录。
