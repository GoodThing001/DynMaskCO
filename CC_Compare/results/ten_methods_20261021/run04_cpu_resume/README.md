# 第三阶段原检查点续训与退化修复

新增完整路线方案严格重放：98524 份。历史 CPU 103997 份、独立 GPU 68848 份，合计172845份；review02仅分层复核432份。以上均不是独立数据实例数。

正式测试关闭。原CPU适配、独立GPU、修复分支身份分开；50轮不等于收敛。

## AttentionModel

状态：COMPLETED_50_CONDITION_GATE_PASSED。父保存cursor 4250；旧日志 4274。最终保存cursor 11400；新日志 11400。
历史CPU秒数 14154.279；新增阶段秒数 12565.285034076078；累计CPU秒数 26719.564。
检查点：D:\PyCharm_\MASKCO-Main\CC_Compare\results\ten_methods_20261021\run04_cpu_resume\remote\cpu\outputs\AttentionModel\epoch50.pt；SHA 6985fdb3e07092cd32c056a3e2425700663d6527f9b3a266b81384db848791e7。
真实命令、依赖、原源码、每次恢复证明、固定六条件业务收益和失败详见stage3_summary.json及remote原件。

## POMO

状态：COMPLETED_50_CONDITION_GATE_PASSED。父保存cursor 6075；旧日志 6079。最终保存cursor 11400；新日志 11400。
历史CPU秒数 14158.780；新增阶段秒数 7850.41480375384；累计CPU秒数 22009.195。
检查点：D:\PyCharm_\MASKCO-Main\CC_Compare\results\ten_methods_20261021\run04_cpu_resume\remote\cpu\outputs\POMO\epoch50.pt；SHA 38964a63522dbaa8880ab9ff331a038718c31a4ab618d6053d5844ba74c8f389。
真实命令、依赖、原源码、每次恢复证明、固定六条件业务收益和失败详见stage3_summary.json及remote原件。

## DeepACO

状态：COMPLETED_50_CONDITION_GATE_PASSED。父保存cursor 6275；旧日志 6284。最终保存cursor 11400；新日志 11400。
历史CPU秒数 14157.536；新增阶段秒数 6182.727517446969；累计CPU秒数 20340.263。
检查点：D:\PyCharm_\MASKCO-Main\CC_Compare\results\ten_methods_20261021\run04_cpu_resume\remote\cpu\outputs\DeepACO\epoch50.pt；SHA 6579d94c0833b5919eb0b0e8061a4bff35df830b52a88e1b3f5ad8c511617750。
真实命令、依赖、原源码、每次恢复证明、固定六条件业务收益和失败详见stage3_summary.json及remote原件。

## CaR

状态：COMPLETED_50_CONDITION_GATE_PASSED。父保存cursor 6700；旧日志 6701。最终保存cursor 11400；新日志 11400。
历史CPU秒数 14152.737；新增阶段秒数 8497.993033675943；累计CPU秒数 22650.730。
检查点：D:\PyCharm_\MASKCO-Main\CC_Compare\results\ten_methods_20261021\run04_cpu_resume\remote\cpu\outputs\CaR\epoch50.pt；SHA 45535d797f8ab0999af35f668c46b749fc66646552f70b8830032ddd88039423。
真实命令、依赖、原源码、每次恢复证明、固定六条件业务收益和失败详见stage3_summary.json及remote原件。

## 适配偏离

AM仍为同策略greedy baseline，并非作者冻结rollout；CaR保留原rm_n_insert、第二动作stopped及自定义128候选profit教师。CaDA/RF修复分支不允许验证，不自动长训。

## 交付状态

Excel v4导出后仍须检查实际预览；视觉状态以visual_review.json为准。未提交或推送。
