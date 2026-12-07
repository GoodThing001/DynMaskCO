# 5090项目磁盘清理记录

状态：COMPLETE。时间：2026-11-11T01:49:09.861653+00:00。

删除29个已核验的远端重复目标，释放分配空间2,880,806,912字节（2.683 GiB）。文件系统可用空间由1,602,203,648字节（1.492 GiB）增加到4,483,010,560字节（4.175 GiB）。

远端项目：`/home/hzeng/project/MASKCO-Main`。连接沿用原服务器配置，执行使用工具级require_escalated。凭据未输出。

## 删除内容

21个历史实验outputs目录，以及8个回收归档evidence.zip。归档按解压成员逐一核对本地保存件；输出按完整文件清单和SHA256核对。本地原件不变。删除前再次核对目标内容与作业占用，删除后逐项确认目标不存在。44,708项文件及归档成员引用通过内容核对；其中归档与输出有重复成员，不能视为同等数量的唯一文件。

|远端绝对路径|释放分配空间 MiB|本地保存根目录|
|---|---:|---|
|`/home/hzeng/project/MASKCO-Main/_fa01r/outputs`|650.574|`D:\PyCharm_\MASKCO-Main\_fa01`|
|`/home/hzeng/project/MASKCO-Main/_fa01r/recovery01/evidence.zip`|26.805|`D:\PyCharm_\MASKCO-Main\_fa01`|
|`/home/hzeng/project/MASKCO-Main/_es01r/outputs`|179.016|`D:\PyCharm_\MASKCO-Main\_es01\recovered`|
|`/home/hzeng/project/MASKCO-Main/_es01r/recovery01/evidence.zip`|118.492|`D:\PyCharm_\MASKCO-Main\_es01\recovered`|
|`/home/hzeng/project/MASKCO-Main/_ces01r/outputs`|474.703|`D:\PyCharm_\MASKCO-Main\_ces01\recovered`|
|`/home/hzeng/project/MASKCO-Main/_ces01r/recovery01/evidence.zip`|178.988|`D:\PyCharm_\MASKCO-Main\_ces01\recovered`|
|`/home/hzeng/project/MASKCO-Main/_ess01r/outputs`|158.219|`D:\PyCharm_\MASKCO-Main\_ess01\recovered`|
|`/home/hzeng/project/MASKCO-Main/_ess01r/recovery01/evidence.zip`|70.016|`D:\PyCharm_\MASKCO-Main\_ess01\recovered`|
|`/home/hzeng/project/MASKCO-Main/_rbs01r/outputs`|91.254|`D:\PyCharm_\MASKCO-Main\_rbs01\recovered`|
|`/home/hzeng/project/MASKCO-Main/_rbs01r/recovery/evidence.zip`|35.555|`D:\PyCharm_\MASKCO-Main\_rbs01\recovered`|
|`/home/hzeng/project/MASKCO-Main/_rbs02r/outputs`|77.125|`D:\PyCharm_\MASKCO-Main\_rbs02\recovered`|
|`/home/hzeng/project/MASKCO-Main/_rbs02r/recovery/evidence.zip`|58.969|`D:\PyCharm_\MASKCO-Main\_rbs02\recovered`|
|`/home/hzeng/project/MASKCO-Main/_rds01r/outputs`|1.074|`D:\PyCharm_\MASKCO-Main\_rds01\recovered`|
|`/home/hzeng/project/MASKCO-Main/_rds01r/recovery01/evidence.zip`|0.824|`D:\PyCharm_\MASKCO-Main\_rds01\recovered`|
|`/home/hzeng/project/MASKCO-Main/_rds02r/outputs`|134.945|`D:\PyCharm_\MASKCO-Main\_rds02\recovered`|
|`/home/hzeng/project/MASKCO-Main/_rds02r/recovery02/evidence.zip`|55.273|`D:\PyCharm_\MASKCO-Main\_rds02\recovered`|
|`/home/hzeng/project/MASKCO-Main/_fcr01r/outputs`|0.082|`D:\PyCharm_\MASKCO-Main\research\paper_preparation_20261023\bottleneck_plan\fixed_count_regroup_20261110\round01_5090\recovered`|
|`/home/hzeng/project/MASKCO-Main/_fcr02r/outputs`|0.172|`D:\PyCharm_\MASKCO-Main\research\paper_preparation_20261023\bottleneck_plan\fixed_count_regroup_20261110\round02_5090\recovered`|
|`/home/hzeng/project/MASKCO-Main/_fcr03r/outputs`|0.152|`D:\PyCharm_\MASKCO-Main\research\paper_preparation_20261023\bottleneck_plan\fixed_count_regroup_20261110\round03_5090\recovered`|
|`/home/hzeng/project/MASKCO-Main/_fcr04r/outputs`|0.352|`D:\PyCharm_\MASKCO-Main\research\paper_preparation_20261023\bottleneck_plan\fixed_count_regroup_20261110\round04_5090\recovered`|
|`/home/hzeng/project/MASKCO-Main/_fcr05r/outputs`|19.375|`D:\PyCharm_\MASKCO-Main\research\paper_preparation_20261023\bottleneck_plan\fixed_count_regroup_20261110\round05_online\recovered`|
|`/home/hzeng/project/MASKCO-Main/_fcr06r/outputs`|189.859|`D:\PyCharm_\MASKCO-Main\research\paper_preparation_20261023\bottleneck_plan\fixed_count_regroup_20261110\round06_full\recovered`|
|`/home/hzeng/project/MASKCO-Main/_fcr07r/outputs`|0.605|`D:\PyCharm_\MASKCO-Main\research\paper_preparation_20261023\bottleneck_plan\fixed_count_regroup_20261110\round07_mix\recovered`|
|`/home/hzeng/project/MASKCO-Main/_fcr09r/outputs`|0.609|`D:\PyCharm_\MASKCO-Main\research\paper_preparation_20261023\bottleneck_plan\fixed_count_regroup_20261110\round09_conflict\recovered`|
|`/home/hzeng/project/MASKCO-Main/_fcr10r/outputs`|29.668|`D:\PyCharm_\MASKCO-Main\research\paper_preparation_20261023\bottleneck_plan\fixed_count_regroup_20261110\round10_overlap_online\recovered`|
|`/home/hzeng/project/MASKCO-Main/_fcr11r/outputs`|15.574|`D:\PyCharm_\MASKCO-Main\research\paper_preparation_20261023\bottleneck_plan\fixed_count_regroup_20261110\round11_feedback\recovered`|
|`/home/hzeng/project/MASKCO-Main/_fcr12r/outputs`|0.383|`D:\PyCharm_\MASKCO-Main\research\paper_preparation_20261023\bottleneck_plan\fixed_count_regroup_20261110\round12_native\recovered`|
|`/home/hzeng/project/MASKCO-Main/_fcr13r/outputs`|178.152|`D:\PyCharm_\MASKCO-Main\research\paper_preparation_20261023\bottleneck_plan\fixed_count_regroup_20261110\round13_native_online\recovered`|
|`/home/hzeng/project/MASKCO-Main/_fcr14r/outputs`|0.535|`D:\PyCharm_\MASKCO-Main\research\paper_preparation_20261023\bottleneck_plan\fixed_count_regroup_20261110\round14_mechanism\recovered`|

## 保留内容

- `_ofs01r`：包含锁定方法继续依赖的冻结运行源码，完整保留。
- `_ts06r`：已知本地仅保留部分失败材料，未确认全部原件回收，完整保留。
- `C-VRP_Cold-chainVehicleRoutingProblem`：约163.6 GiB，其中ckpts约111.9 GiB、ckpts/p0_fix约88.1 GiB；未证明全部检查点存在完整可用备份，保留。
- `MASKCO_code`、`CC_Compare`、`research`、`tools`、配置、隐藏工具目录、凭据与根文档均保留。
- 已清理短目录的源码、运行日志、退出记录和回收元数据保留。只删除表中具体目标，没有删除这些短目录的根目录。

## 作业及证据

清理前未发现当前用户引用项目路径的计算作业，未发现tmux会话。没有停止其他用户或当前用户的SSH/SFTP会话；该检查不表示整台服务器没有其他用户任务。

- `inventory.json`：磁盘、目录占用与作业检查。
- `drilldown.json`：主要目录占用明细。
- `remote_duplicate_inventory.json`：删除前远端文件及归档成员证据。
- `deletion_manifest.json`：每个删除目标与本地保留位置。
- `deletion_receipt.json`：删除结果、目标不存在确认、前后可用空间。

历史实验状态及费用账本未改写；未启动、恢复或补跑任何实验。4.18 GiB仅为清理后时点的可用空间，不代表实验资格通过。
